"""Tests for the measurement engine: windows, verdicts, query mix."""

import unittest
from datetime import date

from seo_change_tracker.measure import (
    VERDICT_HURT,
    VERDICT_IMPROVED,
    VERDICT_NO_CLEAR_CHANGE,
    VERDICT_NOT_ENOUGH_DATA,
    compare_query_mix,
    decide_verdict,
    measure_change,
    measure_all,
    pct_change,
    pick_windows,
    recommendation_for,
)
from seo_change_tracker.models import Change, PageMetrics, PageSnapshot, QuerySnapshot

URL = "https://example.com/page"
CONFIG = {"window_days": 28, "skip_days": 7, "improve_threshold": 10, "hurt_threshold": 10}


def _snap(snap_date, clicks, position=5.0, ctr=2.0, impressions=1000):
    return PageSnapshot(
        date=snap_date,
        pages={URL: PageMetrics(clicks, impressions, ctr, position)},
    )


def _change(change_date="2026-10-05"):
    return Change(
        id=1, url=URL, change_type="title", old_value="Old", new_value="New",
        hypothesis="H", date=change_date,
    )


class TestPctChange(unittest.TestCase):
    def test_up(self):
        self.assertEqual(pct_change(100, 125), 25.0)

    def test_down(self):
        self.assertEqual(pct_change(200, 160), -20.0)

    def test_rounds_to_one_decimal(self):
        self.assertEqual(pct_change(3, 4), 33.3)

    def test_zero_before_returns_none(self):
        self.assertIsNone(pct_change(0, 50))

    def test_no_change(self):
        self.assertEqual(pct_change(100, 100), 0.0)


class TestPickWindows(unittest.TestCase):
    def test_basic_before_and_after(self):
        snaps = [_snap("2026-09-30", 100), _snap("2026-10-31", 120)]
        before, after = pick_windows(date(2026, 10, 5), snaps, 7, 28)
        self.assertEqual(before.date, "2026-09-30")
        self.assertEqual(after.date, "2026-10-31")

    def test_latest_before_is_chosen(self):
        snaps = [_snap("2026-09-01", 90), _snap("2026-09-30", 100), _snap("2026-10-31", 120)]
        before, _ = pick_windows(date(2026, 10, 5), snaps, 7, 28)
        self.assertEqual(before.date, "2026-09-30")

    def test_snapshot_on_change_date_is_not_before(self):
        snaps = [_snap("2026-10-05", 100), _snap("2026-10-31", 120)]
        before, _ = pick_windows(date(2026, 10, 5), snaps, 7, 28)
        self.assertIsNone(before)

    def test_skip_days_ignored_after_window(self):
        # Change Oct 5, skip 7 -> after must be >= Oct 12.
        snaps = [_snap("2026-09-30", 100), _snap("2026-10-10", 110), _snap("2026-10-31", 120)]
        _, after = pick_windows(date(2026, 10, 5), snaps, 7, 28)
        self.assertEqual(after.date, "2026-10-31")

    def test_no_after_snapshot(self):
        snaps = [_snap("2026-09-30", 100)]
        _, after = pick_windows(date(2026, 10, 5), snaps, 7, 28)
        self.assertIsNone(after)

    def test_no_before_snapshot(self):
        snaps = [_snap("2026-10-31", 120)]
        before, _ = pick_windows(date(2026, 10, 5), snaps, 7, 28)
        self.assertIsNone(before)

    def test_fallback_to_latest_after_window(self):
        # Window is Oct 12 - Nov 9; only a Dec snapshot exists, use it.
        snaps = [_snap("2026-09-30", 100), _snap("2026-12-15", 130)]
        _, after = pick_windows(date(2026, 10, 5), snaps, 7, 28)
        self.assertEqual(after.date, "2026-12-15")

    def test_latest_in_window_chosen(self):
        snaps = [_snap("2026-09-30", 100), _snap("2026-10-20", 110), _snap("2026-11-05", 115)]
        _, after = pick_windows(date(2026, 10, 5), snaps, 7, 28)
        self.assertEqual(after.date, "2026-11-05")


class TestDecideVerdict(unittest.TestCase):
    def test_improved_clicks_up_and_position_better(self):
        self.assertEqual(decide_verdict(25.0, 0.0, -1.7), VERDICT_IMPROVED)

    def test_improved_exactly_plus_10_boundary(self):
        self.assertEqual(decide_verdict(10.0, 0.0, -0.5), VERDICT_IMPROVED)

    def test_not_improved_clicks_up_but_position_worse(self):
        self.assertEqual(
            decide_verdict(25.0, 0.0, 1.5), VERDICT_NO_CLEAR_CHANGE
        )

    def test_improved_via_ctr_with_stable_position(self):
        self.assertEqual(decide_verdict(5.0, 20.0, 0.2), VERDICT_IMPROVED)

    def test_ctr_up_but_position_unstable_not_improved(self):
        self.assertEqual(decide_verdict(5.0, 20.0, 1.5), VERDICT_NO_CLEAR_CHANGE)

    def test_ctr_boundary_exactly_15(self):
        self.assertEqual(decide_verdict(0.0, 15.0, 0.0), VERDICT_IMPROVED)

    def test_hurt_clicks_down(self):
        self.assertEqual(decide_verdict(-20.0, 0.0, 0.0), VERDICT_HURT)

    def test_hurt_exactly_minus_10_boundary(self):
        self.assertEqual(decide_verdict(-10.0, 0.0, 0.0), VERDICT_HURT)

    def test_hurt_position_worse_by_2(self):
        self.assertEqual(decide_verdict(0.0, 0.0, 2.0), VERDICT_HURT)

    def test_position_worse_by_1_9_not_hurt(self):
        self.assertEqual(decide_verdict(0.0, 0.0, 1.9), VERDICT_NO_CLEAR_CHANGE)

    def test_hurt_wins_over_improved_ctr(self):
        # Clicks down 12% but CTR up 20%: harm dominates.
        self.assertEqual(decide_verdict(-12.0, 20.0, 0.0), VERDICT_HURT)

    def test_no_clear_change_small_move(self):
        self.assertEqual(decide_verdict(5.0, 2.0, 0.1), VERDICT_NO_CLEAR_CHANGE)

    def test_no_clear_change_just_under_threshold(self):
        self.assertEqual(decide_verdict(9.9, 0.0, -0.1), VERDICT_NO_CLEAR_CHANGE)

    def test_custom_thresholds(self):
        self.assertEqual(
            decide_verdict(15.0, 0.0, -0.5, improve_threshold=20), VERDICT_NO_CLEAR_CHANGE
        )
        self.assertEqual(
            decide_verdict(-15.0, 0.0, 0.0, hurt_threshold=20), VERDICT_NO_CLEAR_CHANGE
        )

    def test_none_clicks_pct_falls_back_to_ctr(self):
        self.assertEqual(decide_verdict(None, 20.0, 0.0), VERDICT_IMPROVED)
        self.assertEqual(decide_verdict(None, 0.0, 0.0), VERDICT_NO_CLEAR_CHANGE)


class TestRecommendations(unittest.TestCase):
    def test_all_verdicts_have_recommendations(self):
        expected_word = {
            VERDICT_IMPROVED: "keep",
            VERDICT_HURT: "revert",
            VERDICT_NO_CLEAR_CHANGE: "watch",
            VERDICT_NOT_ENOUGH_DATA: "wait",
        }
        for verdict, word in expected_word.items():
            self.assertIn(word, recommendation_for(verdict).lower())

    def test_improved_says_keep(self):
        self.assertIn("Keep", recommendation_for(VERDICT_IMPROVED))

    def test_hurt_says_revert(self):
        self.assertIn("Revert", recommendation_for(VERDICT_HURT))


class TestMeasureChange(unittest.TestCase):
    def test_improved_end_to_end(self):
        snaps = [_snap("2026-09-30", 120, position=8.2), _snap("2026-10-31", 150, position=6.5)]
        result = measure_change(_change(), snaps, [], CONFIG)
        self.assertEqual(result["verdict"], VERDICT_IMPROVED)
        self.assertEqual(result["clicks_pct"], 25.0)
        self.assertEqual(result["position_delta"], -1.7)
        self.assertEqual(result["before_date"], "2026-09-30")
        self.assertEqual(result["after_date"], "2026-10-31")

    def test_hurt_end_to_end(self):
        snaps = [_snap("2026-09-30", 200, position=5.1), _snap("2026-10-31", 160, position=7.4)]
        result = measure_change(_change("2026-10-10"), snaps, [], CONFIG)
        self.assertEqual(result["verdict"], VERDICT_HURT)
        self.assertEqual(result["clicks_pct"], -20.0)
        self.assertEqual(result["position_delta"], 2.3)

    def test_not_enough_data_missing_after(self):
        snaps = [_snap("2026-09-30", 120)]
        result = measure_change(_change("2026-11-25"), snaps, [], CONFIG)
        self.assertEqual(result["verdict"], VERDICT_NOT_ENOUGH_DATA)
        self.assertIsNone(result["after_date"])

    def test_not_enough_data_missing_before(self):
        snaps = [_snap("2026-10-31", 120)]
        result = measure_change(_change("2026-09-20"), snaps, [], CONFIG)
        self.assertEqual(result["verdict"], VERDICT_NOT_ENOUGH_DATA)
        self.assertIsNone(result["before_date"])

    def test_not_enough_data_url_missing_from_snapshot(self):
        other = PageSnapshot(
            date="2026-09-30",
            pages={"https://example.com/other": PageMetrics(10, 100, 1.0, 3.0)},
        )
        snaps = [other, _snap("2026-10-31", 120)]
        result = measure_change(_change(), snaps, [], CONFIG)
        self.assertEqual(result["verdict"], VERDICT_NOT_ENOUGH_DATA)

    def test_no_verdict_without_both_snapshots(self):
        result = measure_change(_change(), [], [], CONFIG)
        self.assertEqual(result["verdict"], VERDICT_NOT_ENOUGH_DATA)
        self.assertIsNone(result["before"])
        self.assertIsNone(result["after"])

    def test_partial_data_still_recorded(self):
        # Before snapshot exists but no after snapshot: the before numbers
        # are still recorded so reports can show them.
        snaps = [_snap("2026-09-30", 120)]
        result = measure_change(_change("2026-11-25"), snaps, [], CONFIG)
        self.assertEqual(result["verdict"], VERDICT_NOT_ENOUGH_DATA)
        self.assertEqual(result["before"]["clicks"], 120)
        self.assertIsNone(result["after"])
        # And the mirror case: after exists, before missing.
        snaps = [_snap("2026-10-31", 120)]
        result = measure_change(_change("2026-09-20"), snaps, [], CONFIG)
        self.assertIsNone(result["before"])
        self.assertEqual(result["after"]["clicks"], 120)

    def test_query_mix_attached_when_both_exist(self):
        snaps = [_snap("2026-09-30", 120), _snap("2026-10-31", 150)]
        q_before = QuerySnapshot(
            date="2026-09-30", page=URL,
            queries={"coffee": PageMetrics(45, 1500, 3.0, 7.1)},
        )
        q_after = QuerySnapshot(
            date="2026-10-31", page=URL,
            queries={
                "coffee": PageMetrics(60, 1900, 3.2, 5.8),
                "new query": PageMetrics(15, 500, 3.0, 10.2),
            },
        )
        result = measure_change(_change(), snaps, [q_before, q_after], CONFIG)
        self.assertIsNotNone(result["query_mix"])
        self.assertEqual(result["query_mix"]["gained_count"], 1)
        self.assertEqual(result["query_mix"]["gained"][0]["query"], "new query")

    def test_query_mix_none_when_queries_missing(self):
        snaps = [_snap("2026-09-30", 120), _snap("2026-10-31", 150)]
        result = measure_change(_change(), snaps, [], CONFIG)
        self.assertIsNone(result["query_mix"])


class TestCompareQueryMix(unittest.TestCase):
    def test_gained_lost_changed(self):
        before = {
            "a": PageMetrics(10, 100, 10.0, 2.0),
            "b": PageMetrics(20, 200, 10.0, 3.0),
            "c": PageMetrics(5, 50, 10.0, 4.0),
        }
        after = {
            "a": PageMetrics(15, 150, 10.0, 1.5),
            "b": PageMetrics(20, 200, 10.0, 3.0),
            "d": PageMetrics(8, 80, 10.0, 5.0),
        }
        mix = compare_query_mix(before, after)
        self.assertEqual(mix["gained_count"], 1)
        self.assertEqual(mix["gained"][0]["query"], "d")
        self.assertEqual(mix["lost_count"], 1)
        self.assertEqual(mix["lost"][0]["query"], "c")
        self.assertEqual(len(mix["changed"]), 1)
        self.assertEqual(mix["changed"][0]["query"], "a")
        self.assertEqual(mix["changed"][0]["clicks_delta"], 5)

    def test_empty_before(self):
        mix = compare_query_mix({}, {"x": PageMetrics(3, 30, 10.0, 2.0)})
        self.assertEqual(mix["gained_count"], 1)
        self.assertEqual(mix["lost_count"], 0)

    def test_identical_mix(self):
        metrics = {"a": PageMetrics(10, 100, 10.0, 2.0)}
        mix = compare_query_mix(metrics, dict(metrics))
        self.assertEqual(mix["gained_count"], 0)
        self.assertEqual(mix["lost_count"], 0)
        self.assertEqual(mix["changed"], [])


class TestMeasureAll(unittest.TestCase):
    def test_skips_reverted_changes(self):
        snaps = [_snap("2026-09-30", 100), _snap("2026-10-31", 120)]
        open_change = _change()
        reverted = _change("2026-10-06")
        reverted.id = 2
        reverted.status = "reverted"
        measured = measure_all([open_change, reverted], snaps, [], CONFIG)
        self.assertEqual(len(measured), 1)
        self.assertEqual(measured[0].id, 1)
        self.assertIsNone(reverted.measurement)

    def test_marks_changes_measured(self):
        snaps = [_snap("2026-09-30", 100), _snap("2026-10-31", 120)]
        change = _change()
        measure_all([change], snaps, [], CONFIG)
        self.assertEqual(change.status, "measured")
        self.assertIsNotNone(change.measurement)


if __name__ == "__main__":
    unittest.main()
