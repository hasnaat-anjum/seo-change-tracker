"""Command-line interface for the SEO Change Tracker.

Usage examples::

    seo-change-tracker change add --url https://example.com/page \\
        --type title --old "Old Title" --new "New Title" \\
        --hypothesis "A clearer title will lift clicks."
    seo-change-tracker import gsc pages.csv --date 2026-11-30 --label "Nov 2026"
    seo-change-tracker measure
    seo-change-tracker dashboard
    seo-change-tracker report --format md --output report.md
    seo-change-tracker demo

Everything is local: the store is a JSON file (default
``~/.seo-change-tracker/store.json``), overridable with ``--store``.
No network calls, no API keys — all numbers come from the user's own
Google Search Console CSV exports.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from . import __version__
from .alerts import build_alerts
from .config import config_keys, validate_config_value
from .demo import seed_store
from .gsc import parse_gsc_file
from .measure import (
    VERDICT_HURT,
    VERDICT_IMPROVED,
    VERDICT_NO_CLEAR_CHANGE,
    VERDICT_NOT_ENOUGH_DATA,
    measure_all,
)
from .models import (
    CHANGE_TYPES,
    Change,
    PageSnapshot,
    QuerySnapshot,
    ValidationError,
    length_warnings,
    validate_change_type,
    validate_date,
    validate_url,
)
from .report import (
    _fmt_delta,
    _fmt_pct,
    build_rows,
    render_csv,
    render_html,
    render_json,
    render_markdown,
    render_terminal,
    summary_counts,
)
from .store import CorruptStoreError, Store

VERDICTS = (
    VERDICT_IMPROVED,
    VERDICT_HURT,
    VERDICT_NO_CLEAR_CHANGE,
    VERDICT_NOT_ENOUGH_DATA,
)


def _fail(message: str) -> int:
    """Print an error to stderr and return the failure exit code."""
    print(f"Error: {message}", file=sys.stderr)
    return 1


def _open_store(store_path: str | None) -> Store | None:
    """Open the store, reporting corruption instead of crashing."""
    try:
        store = Store(store_path)
    except CorruptStoreError as exc:  # pragma: no cover - defensive
        print(f"Error: store is corrupt: {exc}", file=sys.stderr)
        return None
    if store.corrupt:
        print(
            f"Warning: store file is corrupt ({store.corrupt}). "
            "Starting with an empty store; the previous good store may "
            "still be in store.json.bak.",
            file=sys.stderr,
        )
    return store


def _print_change(change: Change) -> None:
    """Print one change in a compact, readable form."""
    print(f"#{change.id} [{change.status}] {change.change_type} — {change.url}")
    print(f"  Date: {change.date}" + (f"  Owner: {change.owner}" if change.owner else ""))
    print(f"  Old: {change.old_value}")
    print(f"  New: {change.new_value}")
    print(f"  Hypothesis: {change.hypothesis}")
    if change.status == "reverted":
        print(f"  Reverted {change.reverted_date}: {change.reverted_reason}")
    if change.measurement:
        m = change.measurement
        print(
            f"  Verdict: {m.get('verdict')} "
            f"(clicks {m.get('clicks_pct')}%, position {m.get('position_delta')})"
        )


# -- change subcommands --------------------------------------------------
def cmd_change_add(args: argparse.Namespace) -> int:
    """Add one change to the log."""
    store = _open_store(args.store)
    if store is None:
        return 1
    try:
        url = validate_url(args.url)
        change_type = validate_change_type(args.type)
        change_date = validate_date(args.date) if args.date else date.today()
    except ValidationError as exc:
        return _fail(str(exc))
    if not args.new:
        return _fail("--new is required: record what you changed it to.")
    for warning in length_warnings(change_type, args.new):
        print(f"Warning: {warning}")
    change = Change(
        id=store.next_change_id(),
        url=url,
        change_type=change_type,
        old_value=args.old or "",
        new_value=args.new,
        hypothesis=args.hypothesis or "",
        date=change_date.isoformat(),
        owner=args.owner or "",
    )
    store.add_change(change)
    print(f"Logged change #{change.id}: {change_type} on {url} ({change.date})")
    return 0


def cmd_change_list(args: argparse.Namespace) -> int:
    """List changes, optionally filtered by status, type or URL."""
    store = _open_store(args.store)
    if store is None:
        return 1
    changes = store.changes
    if args.status:
        changes = [c for c in changes if c.status == args.status]
    if args.type:
        changes = [c for c in changes if c.change_type == args.type]
    if args.url:
        changes = [c for c in changes if args.url in c.url]
    if not changes:
        print("No changes logged yet. Use 'change add' to log your first one.")
        return 0
    for change in sorted(changes, key=lambda c: (c.date, c.id)):
        verdict = (change.measurement or {}).get("verdict", "")
        print(
            f"#{change.id:<4} {change.date}  {change.change_type:<17} "
            f"{change.status:<9} {verdict:<16} {change.url}"
        )
    print(f"\n{len(changes)} change(s).")
    return 0


def cmd_change_show(args: argparse.Namespace) -> int:
    """Show one change in full, including its measurement."""
    store = _open_store(args.store)
    if store is None:
        return 1
    change = store.get_change(args.id)
    if change is None:
        return _fail(f"No change with id #{args.id}.")
    _print_change(change)
    if change.measurement:
        m = change.measurement
        print(f"  Before ({m.get('before_date')}): {m.get('before')}")
        print(f"  After  ({m.get('after_date')}): {m.get('after')}")
        print(f"  Recommendation: {m.get('recommendation')}")
        mix = m.get("query_mix")
        if mix:
            print(
                f"  Query mix: {mix['gained_count']} queries gained, "
                f"{mix['lost_count']} lost"
            )
            for item in mix["gained"]:
                print(f"    + {item['query']} ({item['clicks']} clicks)")
            for item in mix["lost"]:
                print(f"    - {item['query']} ({item['clicks']} clicks)")
    return 0


def cmd_change_revert(args: argparse.Namespace) -> int:
    """Mark a change as reverted, with a reason."""
    store = _open_store(args.store)
    if store is None:
        return 1
    change = store.get_change(args.id)
    if change is None:
        return _fail(f"No change with id #{args.id}.")
    if change.status == "reverted":
        return _fail(f"Change #{args.id} is already reverted.")
    if not args.reason:
        return _fail("--reason is required: say why you are reverting it.")
    try:
        revert_date = validate_date(args.date) if args.date else date.today()
    except ValidationError as exc:
        return _fail(str(exc))
    change.status = "reverted"
    change.reverted_reason = args.reason
    change.reverted_date = revert_date.isoformat()
    store.save()
    print(f"Change #{change.id} marked as reverted ({change.reverted_date}).")
    return 0


def cmd_change_delete(args: argparse.Namespace) -> int:
    """Delete a change from the log."""
    store = _open_store(args.store)
    if store is None:
        return 1
    if store.delete_change(args.id):
        print(f"Deleted change #{args.id}.")
        return 0
    return _fail(f"No change with id #{args.id}.")


# -- import subcommands --------------------------------------------------
def cmd_import_gsc(args: argparse.Namespace) -> int:
    """Import a GSC Pages CSV export as a dated snapshot."""
    store = _open_store(args.store)
    if store is None:
        return 1
    try:
        snapshot_date = validate_date(args.date) if args.date else date.today()
    except ValidationError as exc:
        return _fail(str(exc))
    try:
        result = parse_gsc_file(args.csv, kind="pages")
    except (OSError, ValueError) as exc:
        return _fail(str(exc))
    snapshot = PageSnapshot(
        date=snapshot_date.isoformat(), label=args.label or "", pages=result.rows
    )
    replaced = store.upsert_page_snapshot(snapshot)
    if replaced:
        print(
            f"Warning: replaced the existing Pages snapshot for "
            f"{snapshot.date}."
        )
    label_part = f" ({args.label})" if args.label else ""
    print(
        f"Imported Pages snapshot {snapshot.date}{label_part}: "
        f"{result.imported} pages, {result.skipped} row(s) skipped."
    )
    for error in result.errors[:5]:
        print(f"  Skipped: {error}")
    return 0


def cmd_import_queries(args: argparse.Namespace) -> int:
    """Import a GSC Queries CSV export for one page URL."""
    store = _open_store(args.store)
    if store is None:
        return 1
    try:
        page = validate_url(args.page)
        snapshot_date = validate_date(args.date) if args.date else date.today()
    except ValidationError as exc:
        return _fail(str(exc))
    try:
        result = parse_gsc_file(args.csv, kind="queries")
    except (OSError, ValueError) as exc:
        return _fail(str(exc))
    snapshot = QuerySnapshot(
        date=snapshot_date.isoformat(),
        page=page,
        label=args.label or "",
        queries=result.rows,
    )
    replaced = store.upsert_query_snapshot(snapshot)
    if replaced:
        print(
            f"Warning: replaced the existing Queries snapshot for "
            f"{page} on {snapshot.date}."
        )
    print(
        f"Imported Queries snapshot for {page} on {snapshot.date}: "
        f"{result.imported} queries, {result.skipped} row(s) skipped."
    )
    for error in result.errors[:5]:
        print(f"  Skipped: {error}")
    return 0


# -- measure / dashboard / alerts ----------------------------------------
def cmd_measure(args: argparse.Namespace) -> int:
    """Measure every open/measured change against the GSC snapshots."""
    store = _open_store(args.store)
    if store is None:
        return 1
    if args.window_days is not None:
        store.config["window_days"] = args.window_days
    if args.skip_days is not None:
        store.config["skip_days"] = args.skip_days
    measured = measure_all(
        store.changes, store.page_snapshots, store.query_snapshots, store.config
    )
    store.save()
    if not measured:
        print("No changes to measure (log a change first, or all are reverted).")
        return 0
    counts = summary_counts(build_rows(store.changes))
    for change in measured:
        m = change.measurement or {}
        print(
            f"#{change.id} {change.change_type} {change.url} "
            f"({m.get('before_date')} -> {m.get('after_date')}): "
            f"{m.get('verdict')} "
            f"(clicks {_fmt_pct(m.get('clicks_pct'))}, "
            f"position {_fmt_delta(m.get('position_delta'))})"
        )
    print(
        f"\nMeasured {len(measured)} change(s): "
        f"{counts[VERDICT_IMPROVED]} improved, {counts[VERDICT_HURT]} hurt, "
        f"{counts[VERDICT_NO_CLEAR_CHANGE]} no clear change, "
        f"{counts[VERDICT_NOT_ENOUGH_DATA]} not enough data."
    )
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    """Show the dashboard: totals, wins, losses, and what is waiting."""
    store = _open_store(args.store)
    if store is None:
        return 1
    today = date.today()
    rows = build_rows(store.changes)
    counts = summary_counts(rows)
    site = store.config.get("site") or ""
    print("SEO Change Tracker — Dashboard")
    if site:
        print(f"Site: {site}")
    print(f"Snapshots: {len(store.page_snapshots)} Pages "
          f"({', '.join(store.page_snapshot_dates()) or 'none'})")
    print(
        f"Changes: {counts['total']} logged, "
        f"{counts[VERDICT_IMPROVED]} improved, {counts[VERDICT_HURT]} hurt, "
        f"{counts[VERDICT_NO_CLEAR_CHANGE]} no clear change, "
        f"{counts[VERDICT_NOT_ENOUGH_DATA]} not enough data"
    )

    print("\nRecent changes:")
    recent = sorted(store.changes, key=lambda c: (c.date, c.id), reverse=True)[:5]
    for change in recent:
        verdict = (change.measurement or {}).get("verdict", "unmeasured")
        print(f"  #{change.id} {change.date} {change.change_type:<17} "
              f"{verdict:<16} {change.url}")

    measured_rows = [
        r for r in rows if r["clicks_pct"] is not None
    ]
    wins = sorted(measured_rows, key=lambda r: r["clicks_pct"], reverse=True)[:3]
    losses = sorted(measured_rows, key=lambda r: r["clicks_pct"])[:3]
    print("\nBiggest wins:")
    for row in wins:
        if row["clicks_pct"] > 0:
            print(f"  #{row['id']} {row['type']} {row['url']}: "
                  f"+{row['clicks_pct']}% clicks")
    if not any(r["clicks_pct"] > 0 for r in wins):
        print("  None yet.")
    print("\nBiggest losses:")
    for row in losses:
        if row["clicks_pct"] < 0:
            print(f"  #{row['id']} {row['type']} {row['url']}: "
                  f"{row['clicks_pct']}% clicks")
    if not any(r["clicks_pct"] < 0 for r in losses):
        print("  None yet.")

    print("\nAwaiting measurement:")
    waiting = [
        c for c in store.changes
        if c.status != "reverted"
        and (c.measurement or {}).get("verdict") in (None, VERDICT_NOT_ENOUGH_DATA)
    ]
    for change in waiting:
        after_start = date.fromisoformat(change.date) + timedelta(
            days=int(store.config.get("skip_days", 7))
        )
        print(f"  #{change.id} {change.change_type} {change.url} "
              f"(after window opens {after_start})")
    if not waiting:
        print("  Nothing waiting — every change has a verdict.")

    print("\nStale changes (no after snapshot 30+ days after the change):")
    stale = _stale_changes(store, today)
    for change in stale:
        print(f"  #{change.id} {change.change_type} {change.url} ({change.date})")
    if not stale:
        print("  None.")
    return 0


def _stale_changes(store: Store, today: date) -> list[Change]:
    """Changes whose after window closed 30+ days ago with no snapshot."""
    stale = []
    skip = int(store.config.get("skip_days", 7))
    for change in store.changes:
        if change.status == "reverted":
            continue
        change_date = date.fromisoformat(change.date)
        after_start = change_date + timedelta(days=skip)
        has_after = any(
            date.fromisoformat(s.date) >= after_start
            for s in store.page_snapshots
        )
        if not has_after and (today - change_date).days >= 30:
            stale.append(change)
    return stale


def cmd_alerts(args: argparse.Namespace) -> int:
    """List severity-ranked alerts."""
    store = _open_store(args.store)
    if store is None:
        return 1
    alerts = build_alerts(
        store.changes, store.page_snapshots, store.config
    )
    if not alerts:
        print("No alerts — everything is measured and healthy.")
        return 0
    for alert in alerts:
        print(f"[{alert['severity'].upper()}] {alert['kind']}: {alert['message']}")
    print(f"\n{len(alerts)} alert(s).")
    return 0


# -- report / export / config / demo --------------------------------------
def cmd_report(args: argparse.Namespace) -> int:
    """Print the report, or write it to a file in the chosen format."""
    store = _open_store(args.store)
    if store is None:
        return 1
    rows = build_rows(store.changes)
    site = store.config.get("site") or ""
    fmt = args.format
    if fmt == "terminal":
        text = render_terminal(rows, site)
    elif fmt == "md":
        text = render_markdown(rows, site)
    elif fmt == "json":
        text = render_json(rows, site)
    elif fmt == "csv":
        text = render_csv(rows)
    elif fmt == "html":
        text = render_html(rows, site)
    else:  # pragma: no cover - argparse restricts choices
        return _fail(f"Unknown format {fmt!r}.")
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"Wrote {fmt} report to {args.output}")
    else:
        print(text)
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    """Export the change log as JSON or CSV."""
    store = _open_store(args.store)
    if store is None:
        return 1
    if args.format == "json":
        text = json.dumps(store.export_changes_json(), indent=2)
    else:
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=[
                "id", "url", "change_type", "old_value", "new_value",
                "hypothesis", "date", "owner", "status",
                "reverted_reason", "reverted_date",
            ],
        )
        writer.writeheader()
        for change in store.changes:
            data = change.to_dict()
            data.pop("measurement", None)
            writer.writerow(data)
        text = buffer.getvalue()
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"Exported {len(store.changes)} change(s) to {args.output}")
    else:
        print(text)
    return 0


def cmd_config_show(args: argparse.Namespace) -> int:
    """Show the current configuration."""
    store = _open_store(args.store)
    if store is None:
        return 1
    for key in config_keys():
        print(f"{key} = {store.config.get(key)}")
    return 0


def cmd_config_set(args: argparse.Namespace) -> int:
    """Set one configuration value (validated)."""
    store = _open_store(args.store)
    if store is None:
        return 1
    try:
        value = validate_config_value(args.key, args.value)
    except ValueError as exc:
        return _fail(str(exc))
    store.config[args.key] = value
    store.save()
    print(f"Set {args.key} = {value}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    """Seed the store with the fictional Bean & Leaf Coffee demo data."""
    store = _open_store(args.store)
    if store is None:
        return 1
    try:
        seed_store(store)
    except ValueError as exc:
        return _fail(str(exc))
    print(
        "Demo data seeded: Bean & Leaf Coffee — 8 changes, 3 Pages snapshots, "
        "query snapshots for 2 pages."
    )
    print("Next: run 'measure', then 'dashboard' or 'report'.")
    return 0


# -- argument parsing -----------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="seo-change-tracker",
        description="Log SEO changes, import GSC exports, and measure "
        "whether each change actually worked.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--store",
        default=None,
        help="Path to the JSON store (default ~/.seo-change-tracker/store.json)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # change
    change_p = sub.add_parser("change", help="Manage the change log")
    change_sub = change_p.add_subparsers(dest="change_command", required=True)
    add_p = change_sub.add_parser("add", help="Log a new SEO change")
    add_p.add_argument("--url", required=True)
    add_p.add_argument("--type", required=True, choices=CHANGE_TYPES)
    add_p.add_argument("--old", default="")
    add_p.add_argument("--new", required=True)
    add_p.add_argument("--hypothesis", default="")
    add_p.add_argument("--date", default=None, help="YYYY-MM-DD, default today")
    add_p.add_argument("--owner", default="")
    add_p.set_defaults(func=cmd_change_add)
    list_p = change_sub.add_parser("list", help="List logged changes")
    list_p.add_argument("--status", default=None, choices=["open", "measured", "reverted"])
    list_p.add_argument("--type", default=None, choices=CHANGE_TYPES)
    list_p.add_argument("--url", default=None, help="Filter by URL substring")
    list_p.set_defaults(func=cmd_change_list)
    show_p = change_sub.add_parser("show", help="Show one change in full")
    show_p.add_argument("id", type=int)
    show_p.set_defaults(func=cmd_change_show)
    revert_p = change_sub.add_parser("revert", help="Mark a change as reverted")
    revert_p.add_argument("id", type=int)
    revert_p.add_argument("--reason", required=True)
    revert_p.add_argument("--date", default=None)
    revert_p.set_defaults(func=cmd_change_revert)
    delete_p = change_sub.add_parser("delete", help="Delete a change")
    delete_p.add_argument("id", type=int)
    delete_p.set_defaults(func=cmd_change_delete)

    # import
    import_p = sub.add_parser("import", help="Import GSC CSV exports")
    import_sub = import_p.add_subparsers(dest="import_command", required=True)
    gsc_p = import_sub.add_parser("gsc", help="Import a GSC Pages CSV export")
    gsc_p.add_argument("csv")
    gsc_p.add_argument("--date", default=None, help="Snapshot date YYYY-MM-DD")
    gsc_p.add_argument("--label", default="")
    gsc_p.set_defaults(func=cmd_import_gsc)
    queries_p = import_sub.add_parser("queries", help="Import a GSC Queries CSV export")
    queries_p.add_argument("csv")
    queries_p.add_argument("--page", required=True, help="Page URL the queries belong to")
    queries_p.add_argument("--date", default=None)
    queries_p.add_argument("--label", default="")
    queries_p.set_defaults(func=cmd_import_queries)

    # measure / dashboard / alerts
    measure_p = sub.add_parser("measure", help="Measure every change against the snapshots")
    measure_p.add_argument("--window-days", type=int, default=None)
    measure_p.add_argument("--skip-days", type=int, default=None)
    measure_p.set_defaults(func=cmd_measure)
    dash_p = sub.add_parser("dashboard", help="Show the dashboard")
    dash_p.set_defaults(func=cmd_dashboard)
    alerts_p = sub.add_parser("alerts", help="Show severity-ranked alerts")
    alerts_p.set_defaults(func=cmd_alerts)

    # report / export
    report_p = sub.add_parser("report", help="Build a report")
    report_p.add_argument(
        "--format", default="terminal",
        choices=["terminal", "md", "json", "csv", "html"],
    )
    report_p.add_argument("--output", default=None)
    report_p.set_defaults(func=cmd_report)
    export_p = sub.add_parser("export", help="Export the change log")
    export_p.add_argument("--format", default="json", choices=["json", "csv"])
    export_p.add_argument("--output", default=None)
    export_p.set_defaults(func=cmd_export)

    # config
    config_p = sub.add_parser("config", help="View or change settings")
    config_sub = config_p.add_subparsers(dest="config_command", required=True)
    show_c = config_sub.add_parser("show", help="Show current settings")
    show_c.set_defaults(func=cmd_config_show)
    set_c = config_sub.add_parser("set", help="Set one setting")
    set_c.add_argument("key")
    set_c.add_argument("value")
    set_c.set_defaults(func=cmd_config_set)

    # demo
    demo_p = sub.add_parser("demo", help="Seed the fictional demo site")
    demo_p.set_defaults(func=cmd_demo)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point: parse arguments and dispatch to the subcommand."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
