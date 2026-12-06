"""Tests for the demo seed data: expected verdict mix and hand-checked numbers."""

import tempfile
import unittest
from pathlib import Path

from seo_change_tracker.demo import EXPECTED_VERDICTS, seed_store
from seo_change_tracker.measure import measure_all
from seo_change_tracker.store import Store


class TestDemoSeed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "store.json")
        seed_store(self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def test_eight_changes(self):
        self.assertEqual(len(self.store.changes), 8)

    def test_three_page_snapshots(self):
        self.assertEqual(len(self.store.page_snapshots), 3)
        self.assertEqual(
            self.store.page_snapshot_dates(),
            ["2026-09-30", "2026-10-31", "2026-11-30"],
        )

    def test_query_snapshots_for_two_pages(self):
        pages = {s.page for s in self.store.query_snapshots}
        self.assertEqual(len(pages), 2)
        self.assertEqual(len(self.store.query_snapshots), 4)

    def test_site_config_set(self):
        self.assertEqual(self.store.config["site"], "https://beanandleaf.example")

    def test_expected_verdict_mix(self):
        measure_all(
            self.store.changes,
            self.store.page_snapshots,
            self.store.query_snapshots,
            self.store.config,
        )
        verdicts = {
            c.id: c.measurement["verdict"] for c in self.store.changes
        }
        self.assertEqual(verdicts, EXPECTED_VERDICTS)

    def test_verdict_mix_contains_all_four(self):
        measure_all(
            self.store.changes,
            self.store.page_snapshots,
            self.store.query_snapshots,
            self.store.config,
        )
        verdicts = {c.measurement["verdict"] for c in self.store.changes}
        for expected in ("IMPROVED", "HURT", "NO CLEAR CHANGE", "NOT ENOUGH DATA"):
            self.assertIn(expected, verdicts)

    def test_hand_checked_numbers_change_1(self):
        # /beans title: 120 -> 150 clicks (+25.0%), position 8.2 -> 6.5.
        measure_all(
            self.store.changes,
            self.store.page_snapshots,
            self.store.query_snapshots,
            self.store.config,
        )
        change = self.store.get_change(1)
        self.assertEqual(change.measurement["clicks_pct"], 25.0)
        self.assertEqual(change.measurement["position_delta"], -1.7)
        self.assertEqual(change.measurement["before"]["clicks"], 120)
        self.assertEqual(change.measurement["after"]["clicks"], 150)

    def test_hand_checked_numbers_change_2(self):
        # /brewing-guide meta: 200 -> 160 clicks (-20.0%), position 5.1 -> 7.4.
        measure_all(
            self.store.changes,
            self.store.page_snapshots,
            self.store.query_snapshots,
            self.store.config,
        )
        change = self.store.get_change(2)
        self.assertEqual(change.measurement["clicks_pct"], -20.0)
        self.assertEqual(change.measurement["position_delta"], 2.3)

    def test_hand_checked_numbers_change_7(self):
        # /old-menu redirect: 50 -> 30 clicks (-40.0%).
        measure_all(
            self.store.changes,
            self.store.page_snapshots,
            self.store.query_snapshots,
            self.store.config,
        )
        change = self.store.get_change(7)
        self.assertEqual(change.measurement["clicks_pct"], -40.0)

    def test_query_mix_for_change_1(self):
        measure_all(
            self.store.changes,
            self.store.page_snapshots,
            self.store.query_snapshots,
            self.store.config,
        )
        mix = self.store.get_change(1).measurement["query_mix"]
        self.assertIsNotNone(mix)
        self.assertEqual(mix["gained_count"], 1)
        self.assertEqual(mix["gained"][0]["query"], "single origin beans")

    def test_seed_twice_refused(self):
        with self.assertRaises(ValueError):
            seed_store(self.store)


if __name__ == "__main__":
    unittest.main()
