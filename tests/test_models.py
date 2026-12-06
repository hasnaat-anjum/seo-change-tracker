"""Tests for models: validation, length warnings, dataclass round-trips."""

import unittest

from seo_change_tracker.models import (
    CHANGE_TYPES,
    Change,
    PageMetrics,
    PageSnapshot,
    QuerySnapshot,
    ValidationError,
    length_warnings,
    validate_change_type,
    validate_date,
    validate_url,
)


class TestValidateUrl(unittest.TestCase):
    def test_valid_http(self):
        self.assertEqual(validate_url("http://example.com/page"), "http://example.com/page")

    def test_valid_https(self):
        self.assertEqual(
            validate_url("https://example.com/a?b=c"), "https://example.com/a?b=c"
        )

    def test_strips_whitespace(self):
        self.assertEqual(validate_url("  https://example.com/  "), "https://example.com/")

    def test_rejects_bare_domain(self):
        with self.assertRaises(ValidationError):
            validate_url("example.com/page")

    def test_rejects_ftp(self):
        with self.assertRaises(ValidationError):
            validate_url("ftp://example.com/file")

    def test_rejects_empty(self):
        with self.assertRaises(ValidationError):
            validate_url("")

    def test_rejects_none(self):
        with self.assertRaises(ValidationError):
            validate_url(None)  # type: ignore[arg-type]

    def test_rejects_spaces_inside(self):
        with self.assertRaises(ValidationError):
            validate_url("https://exa mple.com/")


class TestValidateDate(unittest.TestCase):
    def test_valid_date(self):
        self.assertEqual(validate_date("2026-11-15").isoformat(), "2026-11-15")

    def test_leap_day(self):
        self.assertEqual(validate_date("2024-02-29").isoformat(), "2024-02-29")

    def test_rejects_wrong_format(self):
        with self.assertRaises(ValidationError):
            validate_date("15-11-2026")

    def test_rejects_slashes(self):
        with self.assertRaises(ValidationError):
            validate_date("2026/11/15")

    def test_rejects_impossible_date(self):
        with self.assertRaises(ValidationError):
            validate_date("2026-02-30")

    def test_rejects_month_13(self):
        with self.assertRaises(ValidationError):
            validate_date("2026-13-01")

    def test_rejects_empty(self):
        with self.assertRaises(ValidationError):
            validate_date("")


class TestValidateChangeType(unittest.TestCase):
    def test_all_listed_types_valid(self):
        for change_type in CHANGE_TYPES:
            self.assertEqual(validate_change_type(change_type), change_type)

    def test_case_insensitive(self):
        self.assertEqual(validate_change_type("Title"), "title")
        self.assertEqual(validate_change_type("META-DESCRIPTION"), "meta-description")

    def test_strips_whitespace(self):
        self.assertEqual(validate_change_type("  h1  "), "h1")

    def test_rejects_unknown(self):
        with self.assertRaises(ValidationError):
            validate_change_type("backlinks")

    def test_rejects_empty(self):
        with self.assertRaises(ValidationError):
            validate_change_type("")

    def test_eight_types(self):
        self.assertEqual(len(CHANGE_TYPES), 8)


class TestLengthWarnings(unittest.TestCase):
    def test_title_exactly_60_no_warning(self):
        self.assertEqual(length_warnings("title", "x" * 60), [])

    def test_title_61_warns(self):
        warnings = length_warnings("title", "x" * 61)
        self.assertEqual(len(warnings), 1)
        self.assertIn("61", warnings[0])

    def test_meta_exactly_160_no_warning(self):
        self.assertEqual(length_warnings("meta-description", "x" * 160), [])

    def test_meta_161_warns(self):
        warnings = length_warnings("meta-description", "x" * 161)
        self.assertEqual(len(warnings), 1)
        self.assertIn("161", warnings[0])

    def test_other_types_never_warn(self):
        self.assertEqual(length_warnings("h1", "x" * 500), [])
        self.assertEqual(length_warnings("schema", "x" * 500), [])

    def test_short_title_no_warning(self):
        self.assertEqual(length_warnings("title", "Short title"), [])


class TestChangeRoundTrip(unittest.TestCase):
    def _change(self):
        return Change(
            id=3, url="https://example.com/p", change_type="title",
            old_value="Old", new_value="New", hypothesis="H",
            date="2026-11-10", owner="Maya",
        )

    def test_to_dict_from_dict(self):
        change = self._change()
        restored = Change.from_dict(change.to_dict())
        self.assertEqual(restored, change)

    def test_defaults(self):
        change = Change(
            id=1, url="https://example.com/", change_type="other",
            old_value="", new_value="x", hypothesis="", date="2026-11-10",
        )
        self.assertEqual(change.status, "open")
        self.assertEqual(change.owner, "")
        self.assertIsNone(change.measurement)

    def test_from_dict_tolerates_missing_keys(self):
        restored = Change.from_dict({"id": 1, "url": "https://example.com/"})
        self.assertEqual(restored.change_type, "other")
        self.assertEqual(restored.status, "open")


class TestSnapshotRoundTrip(unittest.TestCase):
    def test_page_snapshot(self):
        snap = PageSnapshot(
            date="2026-11-30", label="Nov",
            pages={"https://example.com/": PageMetrics(10, 100, 2.5, 4.0)},
        )
        restored = PageSnapshot.from_dict(snap.to_dict())
        self.assertEqual(restored, snap)

    def test_query_snapshot(self):
        snap = QuerySnapshot(
            date="2026-11-30", page="https://example.com/",
            queries={"coffee": PageMetrics(5, 50, 10.0, 2.0)},
        )
        restored = QuerySnapshot.from_dict(snap.to_dict())
        self.assertEqual(restored, snap)

    def test_metrics_defaults(self):
        metrics = PageMetrics.from_dict({})
        self.assertEqual((metrics.clicks, metrics.impressions), (0, 0))
        self.assertEqual((metrics.ctr, metrics.position), (0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
