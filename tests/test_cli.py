"""End-to-end CLI tests: run the real argparse entry point on temp stores."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from seo_change_tracker.cli import main

PAGES_CSV = """Top pages,Clicks,Impressions,CTR,Average position
https://example.com/a,100,1000,10%,5.0
https://example.com/b,50,500,10%,3.0
"""


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = str(Path(self.tmp.name) / "store.json")
        self.csv_path = Path(self.tmp.name) / "pages.csv"
        self.csv_path.write_text(PAGES_CSV, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, argv):
        """Run main() with --store injected; return (exit code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["--store", self.store] + argv)
        return code, out.getvalue(), err.getvalue()


class TestChangeCommands(CliTestCase):
    def test_add_and_list(self):
        code, out, _ = self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--old", "Old", "--new", "New Title",
            "--hypothesis", "Better title wins clicks.",
        ])
        self.assertEqual(code, 0)
        self.assertIn("Logged change #1", out)
        code, out, _ = self.run_cli(["change", "list"])
        self.assertIn("https://example.com/a", out)
        self.assertIn("1 change(s)", out)

    def test_add_defaults_date_to_today(self):
        import datetime
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "h1", "--new", "Heading",
        ])
        code, out, _ = self.run_cli(["change", "list"])
        self.assertIn(datetime.date.today().isoformat(), out)

    def test_add_rejects_bad_url(self):
        code, _, err = self.run_cli([
            "change", "add", "--url", "example.com",
            "--type", "title", "--new", "New",
        ])
        self.assertEqual(code, 1)
        self.assertIn("Invalid URL", err)

    def test_add_rejects_bad_date(self):
        code, _, err = self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New", "--date", "2026-02-30",
        ])
        self.assertEqual(code, 1)
        self.assertIn("Invalid date", err)

    def test_add_rejects_bad_type(self):
        # argparse enforces choices, so this exits via SystemExit (code 2).
        with self.assertRaises(SystemExit):
            self.run_cli([
                "change", "add", "--url", "https://example.com/a",
                "--type", "backlinks", "--new", "New",
            ])

    def test_add_missing_new_fails(self):
        code, _, err = self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "",
        ])
        self.assertEqual(code, 1)

    def test_title_length_warning_printed(self):
        code, out, _ = self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "x" * 70,
        ])
        self.assertEqual(code, 0)
        self.assertIn("Warning", out)
        self.assertIn("70 chars", out)

    def test_show_missing_id(self):
        code, _, err = self.run_cli(["change", "show", "99"])
        self.assertEqual(code, 1)
        self.assertIn("No change", err)

    def test_show_full_detail(self):
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New", "--hypothesis", "H",
        ])
        code, out, _ = self.run_cli(["change", "show", "1"])
        self.assertEqual(code, 0)
        self.assertIn("Hypothesis: H", out)

    def test_revert_requires_reason(self):
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New",
        ])
        code, _, err = self.run_cli(["change", "revert", "1", "--reason", ""])
        self.assertEqual(code, 1)

    def test_revert_and_list_filter(self):
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New",
        ])
        code, out, _ = self.run_cli(["change", "revert", "1", "--reason", "It hurt."])
        self.assertEqual(code, 0)
        self.assertIn("reverted", out)
        code, out, _ = self.run_cli(["change", "list", "--status", "reverted"])
        self.assertIn("https://example.com/a", out)
        code, out, _ = self.run_cli(["change", "list", "--status", "open"])
        self.assertIn("No changes logged", out)

    def test_delete(self):
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New",
        ])
        code, out, _ = self.run_cli(["change", "delete", "1"])
        self.assertEqual(code, 0)
        code, _, err = self.run_cli(["change", "delete", "1"])
        self.assertEqual(code, 1)

    def test_list_filters(self):
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New",
        ])
        self.run_cli([
            "change", "add", "--url", "https://example.com/b",
            "--type", "h1", "--new", "Head",
        ])
        code, out, _ = self.run_cli(["change", "list", "--type", "h1"])
        self.assertIn("https://example.com/b", out)
        self.assertNotIn("https://example.com/a", out)
        code, out, _ = self.run_cli(["change", "list", "--url", "example.com/b"])
        self.assertIn("https://example.com/b", out)
        self.assertNotIn("https://example.com/a", out)


class TestImportAndMeasure(CliTestCase):
    def test_import_gsc_then_measure(self):
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New", "--date", "2026-10-05",
        ])
        code, out, _ = self.run_cli(
            ["import", "gsc", str(self.csv_path), "--date", "2026-09-30"]
        )
        self.assertEqual(code, 0)
        self.assertIn("2 pages", out)
        # Second snapshot with more clicks.
        csv2 = Path(self.tmp.name) / "pages2.csv"
        csv2.write_text(
            "Top pages,Clicks,Impressions,CTR,Average position\n"
            "https://example.com/a,150,1500,10%,4.0\n"
            "https://example.com/b,50,500,10%,3.0\n",
            encoding="utf-8",
        )
        self.run_cli(["import", "gsc", str(csv2), "--date", "2026-10-31"])
        code, out, _ = self.run_cli(["measure"])
        self.assertEqual(code, 0)
        self.assertIn("IMPROVED", out)
        self.assertIn("50.0%", out)

    def test_import_same_date_replacement_warns(self):
        code, out, _ = self.run_cli(
            ["import", "gsc", str(self.csv_path), "--date", "2026-09-30"]
        )
        self.assertEqual(code, 0)
        code, out, _ = self.run_cli(
            ["import", "gsc", str(self.csv_path), "--date", "2026-09-30"]
        )
        self.assertIn("replaced", out)

    def test_import_missing_file_fails(self):
        code, _, err = self.run_cli(
            ["import", "gsc", "/nonexistent.csv", "--date", "2026-09-30"]
        )
        self.assertEqual(code, 1)

    def test_import_bad_csv_fails(self):
        bad = Path(self.tmp.name) / "bad.csv"
        bad.write_text("Page,Clicks\nhttps://example.com/a,10\n", encoding="utf-8")
        code, _, err = self.run_cli(
            ["import", "gsc", str(bad), "--date", "2026-09-30"]
        )
        self.assertEqual(code, 1)

    def test_import_queries(self):
        queries = Path(self.tmp.name) / "queries.csv"
        queries.write_text(
            "Query,Clicks,Impressions,CTR,Position\ncoffee,45,1500,3%,7.1\n",
            encoding="utf-8",
        )
        code, out, _ = self.run_cli([
            "import", "queries", str(queries),
            "--page", "https://example.com/a", "--date", "2026-09-30",
        ])
        self.assertEqual(code, 0)
        self.assertIn("1 queries", out)

    def test_import_queries_rejects_bad_page(self):
        code, _, err = self.run_cli([
            "import", "queries", str(self.csv_path),
            "--page", "not-a-url", "--date", "2026-09-30",
        ])
        self.assertEqual(code, 1)

    def test_measure_with_no_changes(self):
        code, out, _ = self.run_cli(["measure"])
        self.assertEqual(code, 0)
        self.assertIn("No changes to measure", out)


class TestDashboardAlertsReport(CliTestCase):
    def test_dashboard_empty(self):
        code, out, _ = self.run_cli(["dashboard"])
        self.assertEqual(code, 0)
        self.assertIn("Changes: 0", out)

    def test_alerts_empty(self):
        code, out, _ = self.run_cli(["alerts"])
        self.assertEqual(code, 0)
        self.assertIn("No alerts", out)

    def test_report_formats(self):
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New", "--date", "2026-10-05",
        ])
        for fmt in ("md", "json", "csv", "html", "terminal"):
            code, out, _ = self.run_cli(["report", "--format", fmt])
            self.assertEqual(code, 0, fmt)
            self.assertTrue(out.strip(), fmt)
        data = json.loads(self.run_cli(["report", "--format", "json"])[1])
        self.assertEqual(data["summary"]["total"], 1)

    def test_report_to_file(self):
        out_path = Path(self.tmp.name) / "report.md"
        code, out, _ = self.run_cli(
            ["report", "--format", "md", "--output", str(out_path)]
        )
        self.assertEqual(code, 0)
        self.assertTrue(out_path.exists())
        self.assertIn("# SEO Change Tracker", out_path.read_text())

    def test_export_json_and_csv(self):
        self.run_cli([
            "change", "add", "--url", "https://example.com/a",
            "--type", "title", "--new", "New",
        ])
        code, out, _ = self.run_cli(["export", "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)), 1)
        code, out, _ = self.run_cli(["export", "--format", "csv"])
        self.assertEqual(code, 0)
        self.assertIn("change_type", out)


class TestConfigCli(CliTestCase):
    def test_config_show_defaults(self):
        code, out, _ = self.run_cli(["config", "show"])
        self.assertEqual(code, 0)
        self.assertIn("window_days = 28", out)
        self.assertIn("skip_days = 7", out)

    def test_config_set_and_show(self):
        code, out, _ = self.run_cli(["config", "set", "window_days", "14"])
        self.assertEqual(code, 0)
        self.assertIn("Set window_days = 14", out)
        code, out, _ = self.run_cli(["config", "show"])
        self.assertIn("window_days = 14", out)

    def test_config_set_unknown_key(self):
        code, _, err = self.run_cli(["config", "set", "bogus", "1"])
        self.assertEqual(code, 1)

    def test_config_set_bad_value(self):
        code, _, err = self.run_cli(["config", "set", "window_days", "0"])
        self.assertEqual(code, 1)

    def test_config_persists(self):
        self.run_cli(["config", "set", "site", "https://example.com"])
        from seo_change_tracker.store import Store
        store = Store(self.store)
        self.assertEqual(store.config["site"], "https://example.com")


class TestDemoCli(CliTestCase):
    def test_demo_then_measure_then_dashboard(self):
        code, out, _ = self.run_cli(["demo"])
        self.assertEqual(code, 0)
        self.assertIn("Demo data seeded", out)
        code, out, _ = self.run_cli(["measure"])
        self.assertEqual(code, 0)
        self.assertIn("IMPROVED", out)
        self.assertIn("HURT", out)
        code, out, _ = self.run_cli(["dashboard"])
        self.assertEqual(code, 0)
        self.assertIn("Changes: 8", out)
        self.assertIn("2 improved", out)
        self.assertIn("2 hurt", out)

    def test_demo_twice_refused(self):
        self.run_cli(["demo"])
        code, _, err = self.run_cli(["demo"])
        self.assertEqual(code, 1)
        self.assertIn("not empty", err)

    def test_demo_report_contains_all_verdicts(self):
        self.run_cli(["demo"])
        self.run_cli(["measure"])
        code, out, _ = self.run_cli(["report", "--format", "md"])
        for verdict in ("IMPROVED", "HURT", "NO CLEAR CHANGE", "NOT ENOUGH DATA"):
            self.assertIn(verdict, out)


if __name__ == "__main__":
    unittest.main()
