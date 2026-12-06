"""Tests for the store: atomicity, .bak backup, corrupt handling, upserts."""

import json
import tempfile
import unittest
from pathlib import Path

from seo_change_tracker.models import Change, PageMetrics, PageSnapshot, QuerySnapshot
from seo_change_tracker.store import Store


def _change(change_id=1, url="https://example.com/a"):
    return Change(
        id=change_id, url=url, change_type="title",
        old_value="Old", new_value="New", hypothesis="H", date="2026-11-10",
    )


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "store.json"

    def tearDown(self):
        self.tmp.cleanup()


class TestFreshStore(StoreTestCase):
    def test_missing_file_starts_empty(self):
        store = Store(self.path)
        self.assertEqual(store.changes, [])
        self.assertEqual(store.page_snapshots, [])
        self.assertIsNone(store.corrupt)

    def test_default_config(self):
        store = Store(self.path)
        self.assertEqual(store.config["window_days"], 28)
        self.assertEqual(store.config["skip_days"], 7)
        self.assertEqual(store.config["improve_threshold"], 10)
        self.assertEqual(store.config["hurt_threshold"], 10)
        self.assertEqual(store.config["site"], "")

    def test_next_change_id_starts_at_1(self):
        store = Store(self.path)
        self.assertEqual(store.next_change_id(), 1)

    def test_save_creates_valid_json(self):
        store = Store(self.path)
        store.add_change(_change())
        data = json.loads(self.path.read_text())
        self.assertEqual(len(data["changes"]), 1)
        self.assertEqual(data["changes"][0]["url"], "https://example.com/a")


class TestChangeCrud(StoreTestCase):
    def test_add_and_get(self):
        store = Store(self.path)
        store.add_change(_change(1))
        self.assertIsNotNone(store.get_change(1))
        self.assertIsNone(store.get_change(99))

    def test_ids_never_reused(self):
        store = Store(self.path)
        store.add_change(_change(1))
        store.add_change(_change(2))
        store.delete_change(2)
        self.assertEqual(store.next_change_id(), 2)

    def test_delete_existing(self):
        store = Store(self.path)
        store.add_change(_change(1))
        self.assertTrue(store.delete_change(1))
        self.assertEqual(store.changes, [])

    def test_delete_missing_returns_false(self):
        store = Store(self.path)
        self.assertFalse(store.delete_change(42))

    def test_changes_survive_reload(self):
        store = Store(self.path)
        store.add_change(_change(1))
        store.add_change(_change(2, "https://example.com/b"))
        reloaded = Store(self.path)
        self.assertEqual(len(reloaded.changes), 2)
        self.assertEqual(reloaded.changes[1].url, "https://example.com/b")


class TestSnapshots(StoreTestCase):
    def _snapshot(self, snap_date, clicks=10):
        return PageSnapshot(
            date=snap_date, label="",
            pages={"https://example.com/a": PageMetrics(clicks, 100, 10.0, 2.0)},
        )

    def test_upsert_new_returns_false(self):
        store = Store(self.path)
        self.assertFalse(store.upsert_page_snapshot(self._snapshot("2026-11-30")))

    def test_upsert_same_date_replaces(self):
        store = Store(self.path)
        store.upsert_page_snapshot(self._snapshot("2026-11-30", clicks=10))
        replaced = store.upsert_page_snapshot(self._snapshot("2026-11-30", clicks=99))
        self.assertTrue(replaced)
        self.assertEqual(len(store.page_snapshots), 1)
        self.assertEqual(
            store.page_snapshot_on("2026-11-30").pages["https://example.com/a"].clicks,
            99,
        )

    def test_snapshots_sorted_by_date(self):
        store = Store(self.path)
        store.upsert_page_snapshot(self._snapshot("2026-11-30"))
        store.upsert_page_snapshot(self._snapshot("2026-09-30"))
        store.upsert_page_snapshot(self._snapshot("2026-10-31"))
        self.assertEqual(
            store.page_snapshot_dates(),
            ["2026-09-30", "2026-10-31", "2026-11-30"],
        )

    def test_page_snapshot_on_missing(self):
        store = Store(self.path)
        self.assertIsNone(store.page_snapshot_on("2026-11-30"))

    def test_query_snapshot_replace_same_date_and_page(self):
        store = Store(self.path)
        snap = QuerySnapshot(
            date="2026-11-30", page="https://example.com/a",
            queries={"coffee": PageMetrics(5, 50, 10.0, 2.0)},
        )
        self.assertFalse(store.upsert_query_snapshot(snap))
        snap2 = QuerySnapshot(
            date="2026-11-30", page="https://example.com/a",
            queries={"coffee": PageMetrics(9, 90, 10.0, 1.0)},
        )
        self.assertTrue(store.upsert_query_snapshot(snap2))
        self.assertEqual(len(store.query_snapshots), 1)

    def test_query_snapshot_different_page_kept(self):
        store = Store(self.path)
        for page in ("https://example.com/a", "https://example.com/b"):
            store.upsert_query_snapshot(
                QuerySnapshot(date="2026-11-30", page=page, queries={})
            )
        self.assertEqual(len(store.query_snapshots), 2)

    def test_query_snapshot_on(self):
        store = Store(self.path)
        store.upsert_query_snapshot(
            QuerySnapshot(date="2026-11-30", page="https://example.com/a", queries={})
        )
        self.assertIsNotNone(
            store.query_snapshot_on("2026-11-30", "https://example.com/a")
        )
        self.assertIsNone(
            store.query_snapshot_on("2026-11-30", "https://example.com/b")
        )


class TestBackupAndCorruption(StoreTestCase):
    def test_bak_created_on_second_save(self):
        store = Store(self.path)
        store.add_change(_change(1))
        first_text = self.path.read_text()
        store.add_change(_change(2))
        bak = self.path.with_suffix(".json.bak")
        self.assertTrue(bak.exists())
        self.assertEqual(bak.read_text(), first_text)

    def test_no_bak_on_first_save(self):
        store = Store(self.path)
        store.add_change(_change(1))
        self.assertFalse(self.path.with_suffix(".json.bak").exists())

    def test_corrupt_store_flagged_not_crashed(self):
        self.path.write_text("{not valid json", encoding="utf-8")
        store = Store(self.path)
        self.assertIsNotNone(store.corrupt)
        self.assertEqual(store.changes, [])

    def test_corrupt_store_save_still_works(self):
        self.path.write_text("{not valid json", encoding="utf-8")
        store = Store(self.path)
        store.add_change(_change(1))
        reloaded = Store(self.path)
        self.assertEqual(len(reloaded.changes), 1)

    def test_non_object_json_flagged(self):
        self.path.write_text("[1, 2, 3]", encoding="utf-8")
        store = Store(self.path)
        self.assertIsNotNone(store.corrupt)

    def test_store_file_is_valid_json_after_many_saves(self):
        store = Store(self.path)
        for i in range(1, 6):
            store.add_change(_change(i))
        json.loads(self.path.read_text())  # raises if invalid

    def test_export_changes_json(self):
        store = Store(self.path)
        store.add_change(_change(1))
        exported = store.export_changes_json()
        self.assertEqual(len(exported), 1)
        self.assertEqual(exported[0]["id"], 1)


if __name__ == "__main__":
    unittest.main()
