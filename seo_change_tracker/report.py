"""Report rendering: terminal, Markdown, JSON, CSV and self-contained HTML.

Every renderer works from the same per-change measurement rows, so the
numbers in the terminal, the Markdown file and the HTML file always agree.
The HTML report is a single file with inline CSS and an inline SVG bar
chart of before vs after clicks per measured change — no external files,
no JavaScript, no network.
"""

from __future__ import annotations

import csv
import html as html_lib
import io
import json

from .measure import (
    VERDICT_HURT,
    VERDICT_IMPROVED,
    VERDICT_NO_CLEAR_CHANGE,
    VERDICT_NOT_ENOUGH_DATA,
)
from .models import Change

VERDICT_ORDER = (
    VERDICT_IMPROVED,
    VERDICT_HURT,
    VERDICT_NO_CLEAR_CHANGE,
    VERDICT_NOT_ENOUGH_DATA,
)


def _fmt_pct(value: float | None) -> str:
    """Format a percent change as '+25.0%' or '—' when there is no value."""
    if value is None:
        return "—"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.1f}%"


def _fmt_delta(value: float | None) -> str:
    """Format a position delta; negative is good (position improved)."""
    if value is None:
        return "—"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.1f}"


def build_rows(changes: list[Change]) -> list[dict]:
    """Build one flat report row per change from its stored measurement."""
    rows = []
    for change in changes:
        m = change.measurement or {}
        before = m.get("before") or {}
        after = m.get("after") or {}
        rows.append(
            {
                "id": change.id,
                "url": change.url,
                "type": change.change_type,
                "date": change.date,
                "status": change.status,
                "verdict": m.get("verdict", VERDICT_NOT_ENOUGH_DATA),
                "recommendation": m.get("recommendation", ""),
                "before_date": m.get("before_date"),
                "after_date": m.get("after_date"),
                "clicks_before": before.get("clicks"),
                "clicks_after": after.get("clicks"),
                "clicks_pct": m.get("clicks_pct"),
                "impressions_before": before.get("impressions"),
                "impressions_after": after.get("impressions"),
                "impressions_pct": m.get("impressions_pct"),
                "ctr_before": before.get("ctr"),
                "ctr_after": after.get("ctr"),
                "ctr_pct": m.get("ctr_pct"),
                "position_before": before.get("position"),
                "position_after": after.get("position"),
                "position_delta": m.get("position_delta"),
            }
        )
    return rows


def summary_counts(rows: list[dict]) -> dict:
    """Count verdicts across the report rows."""
    counts = {verdict: 0 for verdict in VERDICT_ORDER}
    for row in rows:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    counts["total"] = len(rows)
    return counts


def render_terminal(rows: list[dict], site: str = "") -> str:
    """Render the report as plain text for the terminal."""
    counts = summary_counts(rows)
    lines = ["SEO Change Tracker — Report"]
    if site:
        lines.append(f"Site: {site}")
    lines.append(
        f"Changes: {counts['total']}  |  Improved: {counts[VERDICT_IMPROVED]}"
        f"  |  Hurt: {counts[VERDICT_HURT]}"
        f"  |  No clear change: {counts[VERDICT_NO_CLEAR_CHANGE]}"
        f"  |  Not enough data: {counts[VERDICT_NOT_ENOUGH_DATA]}"
    )
    lines.append("")
    header = (
        f"{'ID':<4}{'Type':<18}{'Date':<12}{'Clicks':<16}"
        f"{'Pos':<12}{'Verdict':<18}"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for row in rows:
        clicks = (
            f"{row['clicks_before']} -> {row['clicks_after']} "
            f"({_fmt_pct(row['clicks_pct'])})"
            if row["clicks_before"] is not None
            else "—"
        )
        pos = (
            f"{row['position_before']} -> {row['position_after']}"
            if row["position_before"] is not None
            else "—"
        )
        lines.append(
            f"{row['id']:<4}{row['type']:<18}{row['date']:<12}"
            f"{clicks:<16}{pos:<12}{row['verdict']:<18}"
        )
    lines.append("")
    for row in rows:
        lines.append(
            f"#{row['id']} {row['type']} on {row['url']} ({row['date']}): "
            f"{row['verdict']} — {row['recommendation']}"
        )
    return "\n".join(lines)


def render_markdown(rows: list[dict], site: str = "") -> str:
    """Render the report as Markdown."""
    counts = summary_counts(rows)
    lines = ["# SEO Change Tracker — Report", ""]
    if site:
        lines.append(f"**Site:** {site}")
        lines.append("")
    lines.append(
        f"**Changes:** {counts['total']} | **Improved:** {counts[VERDICT_IMPROVED]} "
        f"| **Hurt:** {counts[VERDICT_HURT]} "
        f"| **No clear change:** {counts[VERDICT_NO_CLEAR_CHANGE]} "
        f"| **Not enough data:** {counts[VERDICT_NOT_ENOUGH_DATA]}"
    )
    lines.append("")
    lines.append(
        "| ID | Type | URL | Date | Before | After | Clicks Δ | CTR Δ | Pos Δ | Verdict | Recommendation |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        before = (
            f"{row['before_date']}: {row['clicks_before']} clicks"
            if row["before_date"] and row["clicks_before"] is not None
            else "—"
        )
        after = (
            f"{row['after_date']}: {row['clicks_after']} clicks"
            if row["after_date"] and row["clicks_after"] is not None
            else "—"
        )
        lines.append(
            f"| {row['id']} | {row['type']} | {row['url']} | {row['date']} "
            f"| {before} | {after} | {_fmt_pct(row['clicks_pct'])} "
            f"| {_fmt_pct(row['ctr_pct'])} | {_fmt_delta(row['position_delta'])} "
            f"| {row['verdict']} | {row['recommendation']} |"
        )
    lines.append("")
    lines.append(
        "_All numbers come from your own imported Google Search Console "
        "exports. No data is invented._"
    )
    return "\n".join(lines) + "\n"


def render_json(rows: list[dict], site: str = "") -> str:
    """Render the report as JSON."""
    return json.dumps(
        {"site": site, "summary": summary_counts(rows), "changes": rows},
        indent=2,
    )


def render_csv(rows: list[dict]) -> str:
    """Render the report as CSV."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "id", "type", "url", "date", "status", "verdict",
            "before_date", "after_date",
            "clicks_before", "clicks_after", "clicks_pct",
            "impressions_before", "impressions_after", "impressions_pct",
            "ctr_before", "ctr_after", "ctr_pct",
            "position_before", "position_after", "position_delta",
            "recommendation",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row["id"], row["type"], row["url"], row["date"], row["status"],
                row["verdict"], row["before_date"], row["after_date"],
                row["clicks_before"], row["clicks_after"], row["clicks_pct"],
                row["impressions_before"], row["impressions_after"],
                row["impressions_pct"], row["ctr_before"], row["ctr_after"],
                row["ctr_pct"], row["position_before"], row["position_after"],
                row["position_delta"], row["recommendation"],
            ]
        )
    return buffer.getvalue()


def _bar_chart_svg(rows: list[dict]) -> str:
    """Build a small inline SVG bar chart of before vs after clicks."""
    measured = [
        r for r in rows
        if r["clicks_before"] is not None and r["clicks_after"] is not None
    ]
    if not measured:
        return "<p>No measured changes yet — import GSC snapshots and run "
        "`seo-change-tracker measure` first.</p>"
    max_clicks = max(
        max(r["clicks_before"], r["clicks_after"]) for r in measured
    )
    max_clicks = max(max_clicks, 1)
    bar_w = 26
    gap = 14
    chart_w = len(measured) * (bar_w * 2 + gap) + 20
    chart_h = 220
    parts = [
        f'<svg width="{chart_w}" height="{chart_h}" '
        'role="img" aria-label="Before vs after clicks per change">'
    ]
    x = 10
    for row in measured:
        before_h = int(row["clicks_before"] / max_clicks * 160)
        after_h = int(row["clicks_after"] / max_clicks * 160)
        parts.append(
            f'<rect x="{x}" y="{180 - before_h}" width="{bar_w}" '
            f'height="{before_h}" fill="#94a3b8"/>'
        )
        parts.append(
            f'<rect x="{x + bar_w + 2}" y="{180 - after_h}" width="{bar_w}" '
            f'height="{after_h}" fill="#2563eb"/>'
        )
        parts.append(
            f'<text x="{x + bar_w}" y="198" font-size="11" text-anchor="middle">'
            f"#{html_lib.escape(str(row['id']))}</text>"
        )
        x += bar_w * 2 + gap
    parts.append("</svg>")
    parts.append(
        '<p><span style="color:#94a3b8">■</span> Before clicks &nbsp; '
        '<span style="color:#2563eb">■</span> After clicks</p>'
    )
    return "\n".join(parts)


def render_html(rows: list[dict], site: str = "") -> str:
    """Render the report as a single self-contained HTML file."""
    counts = summary_counts(rows)
    esc = html_lib.escape
    table_rows = []
    for row in rows:
        table_rows.append(
            "<tr>"
            f"<td>{row['id']}</td><td>{esc(row['type'])}</td>"
            f"<td>{esc(row['url'])}</td><td>{esc(row['date'])}</td>"
            f"<td>{row['clicks_before'] if row['clicks_before'] is not None else '—'}</td>"
            f"<td>{row['clicks_after'] if row['clicks_after'] is not None else '—'}</td>"
            f"<td>{_fmt_pct(row['clicks_pct'])}</td>"
            f"<td>{_fmt_pct(row['ctr_pct'])}</td>"
            f"<td>{_fmt_delta(row['position_delta'])}</td>"
            f"<td>{esc(row['verdict'])}</td>"
            f"<td>{esc(row['recommendation'])}</td>"
            "</tr>"
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>SEO Change Tracker — Report</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #1e293b; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; font-size: 14px; }}
th {{ background: #f1f5f9; }}
</style>
</head>
<body>
<h1>SEO Change Tracker — Report</h1>
{f"<p><strong>Site:</strong> {esc(site)}</p>" if site else ""}
<p><strong>Changes:</strong> {counts['total']} |
<strong>Improved:</strong> {counts[VERDICT_IMPROVED]} |
<strong>Hurt:</strong> {counts[VERDICT_HURT]} |
<strong>No clear change:</strong> {counts[VERDICT_NO_CLEAR_CHANGE]} |
<strong>Not enough data:</strong> {counts[VERDICT_NOT_ENOUGH_DATA]}</p>
<h2>Before vs after clicks</h2>
{_bar_chart_svg(rows)}
<h2>Per-change results</h2>
<table>
<tr><th>ID</th><th>Type</th><th>URL</th><th>Date</th><th>Clicks before</th>
<th>Clicks after</th><th>Clicks Δ</th><th>CTR Δ</th><th>Pos Δ</th>
<th>Verdict</th><th>Recommendation</th></tr>
{''.join(table_rows)}
</table>
<p><em>All numbers come from your own imported Google Search Console exports.
No data is invented.</em></p>
</body>
</html>
"""
