"""Tests for GSC CSV parsing: header aliases, bad-row tolerance, dedup."""

import unittest

from seo_change_tracker.gsc import parse_gsc_csv

PAGES_CSV = """Top pages,Clicks,Impressions,CTR,Average position
https://example.com/a,120,4200,2.9%,8.2
https://example.com/b,200,9800,2.0%,5.1
"""

ALT_HEADERS_CSV = """Page,Clicks,Impressions,CTR,Position
https://example.com/a,10,100,10%,2.0
"""

URL_HEADER_CSV = """URL,Clicks,Impressions,CTR,Position
https://example.com/a,10,100,10%,2.0
"""

QUERIES_CSV = """Query,Clicks,Impressions,CTR,Position
best coffee,45,1500,3.0%,7.1
arabica beans,30,900,3.3%,9.2
"""


class TestPagesParsing(unittest.TestCase):
    def test_standard_headers(self):
        result = parse_gsc_csv(PAGES_CSV, kind="pages")
        self.assertEqual(result.imported, 2)
        self.assertEqual(result.skipped, 0)
        metrics = result.rows["https://example.com/a"]
        self.assertEqual(metrics.clicks, 120)
        self.assertEqual(metrics.impressions, 4200)
        self.assertAlmostEqual(metrics.ctr, 2.9)
        self.assertAlmostEqual(metrics.position, 8.2)

    def test_top_pages_alias(self):
        result = parse_gsc_csv(PAGES_CSV, kind="pages")
        self.assertIn("https://example.com/b", result.rows)

    def test_page_alias(self):
        result = parse_gsc_csv(ALT_HEADERS_CSV, kind="pages")
        self.assertEqual(result.imported, 1)

    def test_url_alias(self):
        result = parse_gsc_csv(URL_HEADER_CSV, kind="pages")
        self.assertEqual(result.imported, 1)

    def test_position_alias(self):
        result = parse_gsc_csv(ALT_HEADERS_CSV, kind="pages")
        self.assertAlmostEqual(result.rows["https://example.com/a"].position, 2.0)

    def test_ctr_percent_sign_stripped(self):
        result = parse_gsc_csv(PAGES_CSV, kind="pages")
        self.assertAlmostEqual(result.rows["https://example.com/a"].ctr, 2.9)

    def test_ctr_without_percent_sign(self):
        csv_text = "Page,Clicks,Impressions,CTR,Position\nhttps://example.com/a,10,100,2.5,3.0\n"
        result = parse_gsc_csv(csv_text, kind="pages")
        self.assertAlmostEqual(result.rows["https://example.com/a"].ctr, 2.5)

    def test_header_case_insensitive(self):
        csv_text = "TOP PAGES,CLICKS,IMPRESSIONS,CTR,AVERAGE POSITION\nhttps://example.com/a,1,10,10%,1.0\n"
        result = parse_gsc_csv(csv_text, kind="pages")
        self.assertEqual(result.imported, 1)

    def test_comma_thousands(self):
        csv_text = 'Page,Clicks,Impressions,CTR,Position\nhttps://example.com/a,"1,200","12,000",10%,3.0\n'
        result = parse_gsc_csv(csv_text, kind="pages")
        self.assertEqual(result.rows["https://example.com/a"].clicks, 1200)
        self.assertEqual(result.rows["https://example.com/a"].impressions, 12000)


class TestBadRows(unittest.TestCase):
    def test_blank_url_row_skipped_and_counted(self):
        csv_text = PAGES_CSV + ",5,50,10%,1.0\n"
        result = parse_gsc_csv(csv_text, kind="pages")
        self.assertEqual(result.imported, 2)
        self.assertEqual(result.skipped, 1)
        self.assertEqual(result.total, 3)

    def test_non_numeric_row_skipped(self):
        csv_text = PAGES_CSV + "https://example.com/c,abc,100,2%,3.0\n"
        result = parse_gsc_csv(csv_text, kind="pages")
        self.assertEqual(result.imported, 2)
        self.assertEqual(result.skipped, 1)
        self.assertEqual(len(result.errors), 1)

    def test_one_bad_row_does_not_lose_good_rows(self):
        csv_text = (
            "Page,Clicks,Impressions,CTR,Position\n"
            "https://example.com/a,10,100,10%,2.0\n"
            "https://example.com/b,xx,100,10%,2.0\n"
            "https://example.com/c,30,300,10%,4.0\n"
        )
        result = parse_gsc_csv(csv_text, kind="pages")
        self.assertEqual(result.imported, 2)
        self.assertIn("https://example.com/c", result.rows)

    def test_missing_required_column_raises(self):
        csv_text = "Page,Clicks,Impressions\nhttps://example.com/a,10,100\n"
        with self.assertRaises(ValueError):
            parse_gsc_csv(csv_text, kind="pages")

    def test_empty_file_raises(self):
        with self.assertRaises(ValueError):
            parse_gsc_csv("", kind="pages")

    def test_unknown_kind_raises(self):
        with self.assertRaises(ValueError):
            parse_gsc_csv(PAGES_CSV, kind="devices")


class TestDedupAndQueries(unittest.TestCase):
    def test_duplicate_url_keeps_last_row(self):
        csv_text = (
            "Page,Clicks,Impressions,CTR,Position\n"
            "https://example.com/a,10,100,10%,2.0\n"
            "https://example.com/a,20,200,10%,1.5\n"
        )
        result = parse_gsc_csv(csv_text, kind="pages")
        self.assertEqual(result.imported, 2)
        self.assertEqual(len(result.rows), 1)
        self.assertEqual(result.rows["https://example.com/a"].clicks, 20)

    def test_queries_kind(self):
        result = parse_gsc_csv(QUERIES_CSV, kind="queries")
        self.assertEqual(result.imported, 2)
        self.assertEqual(result.rows["best coffee"].clicks, 45)

    def test_queries_top_queries_alias(self):
        csv_text = "Top queries,Clicks,Impressions,CTR,Position\ncoffee,5,50,10%,2.0\n"
        result = parse_gsc_csv(csv_text, kind="queries")
        self.assertEqual(result.imported, 1)

    def test_queries_rejects_pages_header(self):
        with self.assertRaises(ValueError):
            parse_gsc_csv(PAGES_CSV, kind="queries")


if __name__ == "__main__":
    unittest.main()
