"""Tests for reports, alerts and config validation."""

import unittest
from datetime import date

from seo_change_tracker.alerts import build_alerts
from seo_change_tracker.config import config_keys, validate_config_value
from seo_change_tracker.models import Change, PageMetrics, PageSnapshot
from seo_change_tracker.report import (
    build_rows,
    render_csv,
    render_html,
    render_json,
    render_markdown,
    render_terminal,
    summary_counts,
)

URL = "https://example.com/page"


def _change(change_id, verdict, clicks_pct=25.0, status="measured", change_date="2026-10-05"):
    change = Change(
        id=change_id, url=URL, change_type="title", old_value="Old",
        new_value="New", hypothesis="H", date=change_date, status=status,
    )
    if verdict is not None:
        change.measurement = {
            "before_date": "2026-09-30", "after_date": "2026-10-31",
            "before": {"clicks": 100, "impressions": 1000, "ctr": 2.0, "position": 8.0},
            "after": {"clicks": 125, "impressions": 1100, "ctr": 2.2, "position": 6.0},
            "clicks_pct": clicks_pct, "impressions_pct": 10.0, "ctr_pct": 10.0,
            "position_delta": -2.0, "verdict": verdict,
            "recommendation": "Keep.", "query_mix": None,
        }
    return change


def _snap(snap_date, clicks):
    return PageSnapshot(
        date=snap_date,
        pages={URL: PageMetrics(clicks, 1000, 2.0, 5.0)},
    )


class TestSummaryAndRows(unittest.TestCase):
    def test_summary_counts(self):
        rows = build_rows([
            _change(1, "IMPROVED"), _change(2, "HURT"),
            _change(3, "NO CLEAR CHANGE"), _change(4, "NOT ENOUGH DATA"),
        ])
        counts = summary_counts(rows)
        self.assertEqual(counts["total"], 4)
        self.assertEqual(counts["IMPROVED"], 1)
        self.assertEqual(counts["HURT"], 1)
        self.assertEqual(counts["NO CLEAR CHANGE"], 1)
        self.assertEqual(counts["NOT ENOUGH DATA"], 1)

    def test_unmeasured_change_counts_as_not_enough_data(self):
        change = _change(1, None, status="open")
        rows = build_rows([change])
        self.assertEqual(rows[0]["verdict"], "NOT ENOUGH DATA")

    def test_empty_rows(self):
        self.assertEqual(summary_counts([])["total"], 0)


class TestRenderers(unittest.TestCase):
    def setUp(self):
        self.rows = build_rows([
            _change(1, "IMPROVED", 25.0),
            _change(2, "HURT", -20.0),
        ])

    def test_terminal_contains_verdicts(self):
        text = render_terminal(self.rows)
        self.assertIn("IMPROVED", text)
        self.assertIn("HURT", text)
        self.assertIn("+25.0%", text)
        self.assertIn("-20.0%", text)

    def test_terminal_includes_site(self):
        self.assertIn("example.com", render_terminal(self.rows, site="https://example.com"))

    def test_markdown_table(self):
        text = render_markdown(self.rows)
        self.assertIn("# SEO Change Tracker", text)
        self.assertIn("| 1 | title |", text)
        self.assertIn("IMPROVED", text)
        self.assertIn("HURT", text)

    def test_json_round_trip(self):
        import json
        data = json.loads(render_json(self.rows))
        self.assertEqual(data["summary"]["total"], 2)
        self.assertEqual(data["changes"][0]["verdict"], "IMPROVED")

    def test_csv_has_header_and_rows(self):
        import csv
        import io
        reader = list(csv.DictReader(io.StringIO(render_csv(self.rows))))
        self.assertEqual(len(reader), 2)
        self.assertEqual(reader[0]["verdict"], "IMPROVED")
        self.assertEqual(reader[1]["clicks_pct"], "-20.0")

    def test_html_is_self_contained(self):
        text = render_html(self.rows)
        self.assertIn("<!DOCTYPE html>", text)
        self.assertIn("IMPROVED", text)
        self.assertIn("<svg", text)
        self.assertNotIn("http://", text.replace("https://example.com", ""))
        self.assertNotIn("<script", text)

    def test_html_escapes_urls(self):
        rows = build_rows([_change(1, "IMPROVED")])
        rows[0]["url"] = "https://example.com/?a=1&b=2"
        text = render_html(rows)
        self.assertIn("&amp;", text)

    def test_html_no_measured_changes(self):
        rows = build_rows([_change(1, None, status="open")])
        text = render_html(rows)
        self.assertIn("No measured changes yet", text)

    def test_terminal_empty(self):
        text = render_terminal([])
        self.assertIn("Changes: 0", text)


class TestAlerts(unittest.TestCase):
    def test_no_alerts_when_healthy(self):
        changes = [_change(1, "IMPROVED")]
        snaps = [_snap("2026-09-30", 100), _snap("2026-10-31", 125)]
        alerts = build_alerts(changes, snaps, {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 5))
        self.assertEqual(alerts, [])

    def test_hurt_change_alert(self):
        changes = [_change(1, "HURT", -20.0)]
        alerts = build_alerts(changes, [], {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 5))
        kinds = [a["kind"] for a in alerts]
        self.assertIn("hurt_change", kinds)
        self.assertEqual(alerts[0]["severity"], "high")

    def test_missing_snapshot_alert(self):
        # Change Oct 5, window closed Nov 9, no snapshot after Oct 12.
        change = _change(1, None, status="open", change_date="2026-10-05")
        snaps = [_snap("2026-09-30", 100)]
        alerts = build_alerts([change], snaps, {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 20))
        self.assertIn("missing_snapshot", [a["kind"] for a in alerts])

    def test_no_missing_snapshot_alert_before_window_closes(self):
        change = _change(1, None, status="open", change_date="2026-10-05")
        snaps = [_snap("2026-09-30", 100)]
        alerts = build_alerts([change], snaps, {"skip_days": 7, "window_days": 28},
                              today=date(2026, 10, 20))
        self.assertNotIn("missing_snapshot", [a["kind"] for a in alerts])

    def test_page_regression_alert(self):
        snaps = [_snap("2026-09-30", 100), _snap("2026-10-31", 70)]
        alerts = build_alerts([], snaps, {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 5))
        self.assertIn("page_regression", [a["kind"] for a in alerts])

    def test_small_page_drop_no_alert(self):
        snaps = [_snap("2026-09-30", 100), _snap("2026-10-31", 80)]
        alerts = build_alerts([], snaps, {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 5))
        self.assertNotIn("page_regression", [a["kind"] for a in alerts])

    def test_old_unmeasured_alert(self):
        change = _change(1, None, status="open", change_date="2026-08-01")
        alerts = build_alerts([change], [_snap("2026-09-30", 100)],
                              {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 5))
        self.assertIn("unmeasured_old", [a["kind"] for a in alerts])

    def test_old_change_with_not_enough_data_also_alerts(self):
        change = _change(1, "NOT ENOUGH DATA", status="measured",
                         change_date="2026-08-01")
        alerts = build_alerts([change], [_snap("2026-09-30", 100)],
                              {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 5))
        self.assertIn("unmeasured_old", [a["kind"] for a in alerts])

    def test_reverted_changes_produce_no_alerts(self):
        change = _change(1, "HURT", -20.0, status="reverted")
        alerts = build_alerts([change], [], {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 5))
        self.assertEqual(alerts, [])

    def test_alerts_sorted_high_first(self):
        changes = [
            _change(1, "HURT", -20.0),
            _change(2, None, status="open", change_date="2026-08-01"),
        ]
        alerts = build_alerts(changes, [_snap("2026-09-30", 100)],
                              {"skip_days": 7, "window_days": 28},
                              today=date(2026, 11, 5))
        self.assertEqual(alerts[0]["severity"], "high")


class TestConfig(unittest.TestCase):
    def test_keys(self):
        keys = config_keys()
        for expected in ("window_days", "skip_days", "improve_threshold", "hurt_threshold", "site"):
            self.assertIn(expected, keys)

    def test_valid_int(self):
        self.assertEqual(validate_config_value("window_days", "14"), 14)

    def test_site_string(self):
        self.assertEqual(validate_config_value("site", "https://example.com"), "https://example.com")

    def test_unknown_key(self):
        with self.assertRaises(ValueError):
            validate_config_value("bogus", "1")

    def test_non_integer_rejected(self):
        with self.assertRaises(ValueError):
            validate_config_value("window_days", "abc")

    def test_below_minimum_rejected(self):
        with self.assertRaises(ValueError):
            validate_config_value("window_days", "0")

    def test_above_maximum_rejected(self):
        with self.assertRaises(ValueError):
            validate_config_value("skip_days", "91")

    def test_skip_days_zero_allowed(self):
        self.assertEqual(validate_config_value("skip_days", "0"), 0)

    def test_threshold_bounds(self):
        with self.assertRaises(ValueError):
            validate_config_value("improve_threshold", "0")
        with self.assertRaises(ValueError):
            validate_config_value("improve_threshold", "101")
        self.assertEqual(validate_config_value("improve_threshold", "100"), 100)


if __name__ == "__main__":
    unittest.main()
