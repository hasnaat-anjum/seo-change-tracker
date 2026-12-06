# SEO Change Tracker

**Did that SEO change actually work?** A free, local, open-source CLI that logs every SEO change you make to a site, imports your Google Search Console exports as dated snapshots, and measures the real before/after impact of each change — with a keep / revert verdict.

## The problem it fills

SEOs change titles, metas and content constantly and never know if it helped — the only tools are expensive enterprise split-testing SaaS, a single-shot A/B calculator, a Word doc log template, or a Google Sheets system. No free local tool runs the whole workflow with history. This one does.

## Who it helps

- **Freelancers and SEO consultants** who change client titles, metas and content every week and need proof of what worked.
- **Small business owners and marketers** who want to know whether their last website edit helped or hurt Google traffic — without paying for enterprise software.
- **Bloggers and content teams** who refresh old posts and want a before/after record for every refresh.

## Features

- **Change log** — record every change per URL (title, meta description, H1, content refresh, internal links, schema, redirect, other) with old/new values, a hypothesis, a date and an owner. Validation for URLs, dates and types, plus warnings when a title is over 60 chars or a meta description over 160.
- **GSC import** — import Google Search Console Pages CSV exports as dated snapshots (header aliases handled, bad rows tolerated and counted, re-importing a date replaces it with a warning). Queries CSVs can be imported per page to compare the query mix before/after.
- **Measurement engine** — for each change, picks the latest snapshot before the change and the latest snapshot after a configurable recrawl skip period (default 7 days) inside a configurable window (default 28 days), then compares clicks, impressions, CTR and average position. Verdicts: **IMPROVED** (clicks up ≥10% with position no worse, or CTR up ≥15% with a stable position), **HURT** (clicks down ≥10% or position worse by ≥2), **NO CLEAR CHANGE** (within ±10%), **NOT ENOUGH DATA** (a snapshot is missing — never claims a verdict without both snapshots).
- **Dashboard** — totals, recent changes, biggest wins, biggest losses, changes awaiting measurement, and stale changes.
- **Alerts** — severity-ranked: missing after-window snapshots, HURT changes, pages whose clicks dropped ≥25% between snapshots, and changes over 60 days old still unmeasured.
- **Reports** — terminal, Markdown, JSON, CSV and self-contained HTML (inline CSS + SVG bar chart, no external files) exports with a per-change table and a keep / revert / watch recommendation.
- **Config** — `window_days`, `skip_days`, `improve_threshold`, `hurt_threshold`, `site`, all validated and persisted in the store.
- **Safe local data** — atomic JSON store (`~/.seo-change-tracker/store.json`) with a `.bak` backup of the previous good store; a corrupted store is reported, never crashes the CLI. CSV/JSON export of the change log.
- **Demo data** — one command seeds a fictional coffee site with 8 changes and 3 snapshots so you can see a full verdict mix immediately.

## How to use

No dependencies — Python 3.9+ standard library only. No API key, no network calls, no scraping: all numbers come from your own GSC CSV exports.

```bash
# 1. Log a change you just made
seo-change-tracker change add --url https://example.com/guide \
  --type title --old "Coffee Guide" --new "Best Coffee Guide 2026 — Brew Like a Barista" \
  --hypothesis "Adding 'Best' and the year will lift clicks from buyers."

# 2. Export Pages from Google Search Console (Performance > Pages > Export)
#    and import it as a dated snapshot
seo-change-tracker import gsc gsc-pages-2026-11-30.csv --date 2026-11-30 --label "Nov 2026"

# 3. Optionally import the Queries export for a page, to compare query mix
seo-change-tracker import queries gsc-queries-guide-2026-11-30.csv \
  --page https://example.com/guide --date 2026-11-30

# 4. Measure every change against the snapshots
seo-change-tracker measure

# 5. See the dashboard, alerts and a report
seo-change-tracker dashboard
seo-change-tracker alerts
seo-change-tracker report --format md --output report.md
```

Example output:

```
#1 title https://beanandleaf.example/beans (2026-09-30 -> 2026-10-31): IMPROVED (clicks +25.0%, position -1.7)
#2 meta-description https://beanandleaf.example/brewing-guide (2026-09-30 -> 2026-10-31): HURT (clicks -20.0%, position +2.3)

Measured 8 change(s): 2 improved, 2 hurt, 2 no clear change, 2 not enough data.
```

More commands:

```bash
seo-change-tracker change list --status measured
seo-change-tracker change show 1
seo-change-tracker change revert 2 --reason "CTR fell after the new meta."
seo-change-tracker change delete 8
seo-change-tracker config show
seo-change-tracker config set skip_days 10
seo-change-tracker export --format csv --output changes.csv
seo-change-tracker report --format html --output report.html
```

## Demo

Try the whole workflow in under a minute with fictional data (a coffee site, `beanandleaf.example`):

```bash
seo-change-tracker demo
seo-change-tracker measure
seo-change-tracker dashboard
seo-change-tracker report --format md
```

The demo seeds 8 changes, 3 Pages snapshots (Sep, Oct, Nov 2026) and query snapshots for 2 pages, producing a verdict mix of 2 IMPROVED, 2 HURT, 2 NO CLEAR CHANGE and 2 NOT ENOUGH DATA. The demo CSVs live in `examples/`, and a full sample report with hand-verified numbers is in [`examples/demo-report.md`](examples/demo-report.md).

## How measurement works

1. **Before snapshot** — the latest imported snapshot dated *before* the change date.
2. **After snapshot** — the latest snapshot dated on or after `change date + skip_days` (default 7 recrawl days) and inside `change date + skip_days + window_days` (default 28 days). If no snapshot falls inside the window, the latest snapshot after the skip date is used instead.
3. **Verdict** — computed from the percent change in clicks, CTR and average position (see Features). A verdict is only given when both snapshots exist and both contain the changed URL.

## Technologies

- Python 3.9+ standard library only — no third-party dependencies.
- `argparse` CLI, `dataclasses` for models, atomic JSON store (`tempfile` + `os.replace`) with `.bak` backups.
- `unittest` test suite (195 tests).

## Project structure

```
seo-change-tracker/
├── seo_change_tracker/
│   ├── __init__.py      # package version
│   ├── __main__.py      # python -m seo_change_tracker
│   ├── cli.py           # argparse subcommands
│   ├── models.py        # Change / Snapshot dataclasses + validation
│   ├── store.py         # atomic JSON store + .bak
│   ├── gsc.py           # GSC CSV parsing (header aliases, bad-row tolerance)
│   ├── measure.py       # window selection + verdict engine + query-mix compare
│   ├── report.py        # terminal / md / json / csv / html renderers
│   ├── alerts.py        # severity-ranked alerts
│   ├── config.py        # validated config keys + defaults
│   └── demo.py          # fictional Bean & Leaf Coffee demo data
├── tests/               # unittest suite (195 tests, stdlib only)
├── examples/            # demo GSC CSVs + demo-report.md
├── README.md
├── CHANGELOG.md
├── LICENSE              # MIT
└── requirements.txt     # stdlib only — no dependencies
```

## Running the tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT — see [LICENSE](LICENSE).
