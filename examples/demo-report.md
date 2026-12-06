# Demo Report — Bean & Leaf Coffee (fictional site)

This is a real sample report produced by running the demo end to end.
All data is fictional — the site is `beanandleaf.example`, and the numbers
come from the demo GSC CSVs in this `examples/` folder, not from any real
website.

## How it was produced

```bash
seo-change-tracker demo
seo-change-tracker measure
seo-change-tracker dashboard
seo-change-tracker alerts
seo-change-tracker report --format md --output report.md
```

## Terminal output (real, unedited)

```
$ seo-change-tracker demo
Demo data seeded: Bean & Leaf Coffee — 8 changes, 3 Pages snapshots, query snapshots for 2 pages.
Next: run 'measure', then 'dashboard' or 'report'.

$ seo-change-tracker measure
#1 title https://beanandleaf.example/beans (2026-09-30 -> 2026-10-31): IMPROVED (clicks +25.0%, position -1.7)
#2 meta-description https://beanandleaf.example/brewing-guide (2026-09-30 -> 2026-10-31): HURT (clicks -20.0%, position +2.3)
#3 h1 https://beanandleaf.example/espresso-machines (2026-09-30 -> 2026-10-31): NO CLEAR CHANGE (clicks +5.0%, position +0.1)
#4 content-refresh https://beanandleaf.example/cold-brew (2026-10-31 -> None): NOT ENOUGH DATA (clicks —, position —)
#5 schema https://beanandleaf.example/beans (2026-09-30 -> 2026-10-31): IMPROVED (clicks +25.0%, position -1.7)
#6 internal-links https://beanandleaf.example/blog (2026-09-30 -> 2026-10-31): NO CLEAR CHANGE (clicks -5.0%, position +0.1)
#7 redirect https://beanandleaf.example/old-menu (2026-09-30 -> 2026-10-31): HURT (clicks -40.0%, position +2.5)
#8 title https://beanandleaf.example/gift-cards (None -> 2026-09-30): NOT ENOUGH DATA (clicks —, position —)

Measured 8 change(s): 2 improved, 2 hurt, 2 no clear change, 2 not enough data.

$ seo-change-tracker dashboard
SEO Change Tracker — Dashboard
Site: https://beanandleaf.example
Snapshots: 3 Pages (2026-09-30, 2026-10-31, 2026-11-30)
Changes: 8 logged, 2 improved, 2 hurt, 2 no clear change, 2 not enough data

Recent changes:
  #4 2026-11-25 content-refresh   NOT ENOUGH DATA  https://beanandleaf.example/cold-brew
  #7 2026-10-20 redirect          HURT             https://beanandleaf.example/old-menu
  #3 2026-10-15 h1                NO CLEAR CHANGE  https://beanandleaf.example/espresso-machines
  #6 2026-10-12 internal-links    NO CLEAR CHANGE  https://beanandleaf.example/blog
  #2 2026-10-10 meta-description  HURT             https://beanandleaf.example/brewing-guide

Biggest wins:
  #1 title https://beanandleaf.example/beans: +25.0% clicks
  #5 schema https://beanandleaf.example/beans: +25.0% clicks
  #3 h1 https://beanandleaf.example/espresso-machines: +5.0% clicks

Biggest losses:
  #7 redirect https://beanandleaf.example/old-menu: -40.0% clicks
  #2 meta-description https://beanandleaf.example/brewing-guide: -20.0% clicks
  #6 internal-links https://beanandleaf.example/blog: -5.0% clicks

Awaiting measurement:
  #4 content-refresh https://beanandleaf.example/cold-brew (after window opens 2026-12-02)
  #8 title https://beanandleaf.example/gift-cards (after window opens 2026-09-27)

Stale changes (no after snapshot 30+ days after the change):
  None.

$ seo-change-tracker alerts
[HIGH] hurt_change: Change #2 (meta-description on https://beanandleaf.example/brewing-guide, 2026-10-10) HURT performance — consider reverting it.
[HIGH] hurt_change: Change #7 (redirect on https://beanandleaf.example/old-menu, 2026-10-20) HURT performance — consider reverting it.
[MEDIUM] unmeasured_old: Change #8 (title on https://beanandleaf.example/gift-cards) is 77 days old and still has no measurement.
[MEDIUM] page_regression: https://beanandleaf.example/old-menu: clicks fell 60.0% (30 -> 12) between 2026-10-31 and 2026-11-30.

4 alert(s).
```

## The Markdown report

# SEO Change Tracker — Report

**Site:** https://beanandleaf.example

**Changes:** 8 | **Improved:** 2 | **Hurt:** 2 | **No clear change:** 2 | **Not enough data:** 2

| ID | Type | URL | Date | Before | After | Clicks Δ | CTR Δ | Pos Δ | Verdict | Recommendation |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | title | https://beanandleaf.example/beans | 2026-10-05 | 2026-09-30: 120 clicks | 2026-10-31: 150 clicks | +25.0% | 0.0% | -1.7 | IMPROVED | Keep — the change helped. Leave it in place. |
| 2 | meta-description | https://beanandleaf.example/brewing-guide | 2026-10-10 | 2026-09-30: 200 clicks | 2026-10-31: 160 clicks | -20.0% | -15.0% | +2.3 | HURT | Revert — the change hurt performance. Undo it. |
| 3 | h1 | https://beanandleaf.example/espresso-machines | 2026-10-15 | 2026-09-30: 80 clicks | 2026-10-31: 84 clicks | +5.0% | -3.8% | +0.1 | NO CLEAR CHANGE | Watch — no clear effect yet. Leave it and re-check later. |
| 4 | content-refresh | https://beanandleaf.example/cold-brew | 2026-11-25 | 2026-10-31: 62 clicks | — | — | — | — | NOT ENOUGH DATA | Wait — import a GSC snapshot covering the after window. |
| 5 | schema | https://beanandleaf.example/beans | 2026-10-08 | 2026-09-30: 120 clicks | 2026-10-31: 150 clicks | +25.0% | 0.0% | -1.7 | IMPROVED | Keep — the change helped. Leave it in place. |
| 6 | internal-links | https://beanandleaf.example/blog | 2026-10-12 | 2026-09-30: 300 clicks | 2026-10-31: 285 clicks | -5.0% | -4.0% | +0.1 | NO CLEAR CHANGE | Watch — no clear effect yet. Leave it and re-check later. |
| 7 | redirect | https://beanandleaf.example/old-menu | 2026-10-20 | 2026-09-30: 50 clicks | 2026-10-31: 30 clicks | -40.0% | -10.7% | +2.5 | HURT | Revert — the change hurt performance. Undo it. |
| 8 | title | https://beanandleaf.example/gift-cards | 2026-09-20 | — | 2026-09-30: 40 clicks | — | — | — | NOT ENOUGH DATA | Wait — import a GSC snapshot covering the after window. |

_All numbers come from your own imported Google Search Console exports. No data is invented._

## Reading the verdicts

| # | Change | Before → After clicks | Verdict | Why |
|---|--------|----------------------|---------|-----|
| 1 | Title on /beans | 120 → 150 (+25.0%), position 8.2 → 6.5 | IMPROVED | Clicks up 25% and position improved. |
| 2 | Meta on /brewing-guide | 200 → 160 (−20.0%), position 5.1 → 7.4 | HURT | Clicks down 20% and position worsened by 2.3. |
| 3 | H1 on /espresso-machines | 80 → 84 (+5.0%), position 4.0 → 4.1 | NO CLEAR CHANGE | Inside the ±10% band. |
| 4 | Content refresh on /cold-brew | 62 clicks before; no snapshot after the skip window | NOT ENOUGH DATA | Changed 2026-11-25; the after window opens 2026-12-02. |
| 5 | Schema on /beans | 120 → 150 (+25.0%), position 8.2 → 6.5 | IMPROVED | Same window as #1 — both changes share the page. |
| 6 | Internal links on /blog | 300 → 285 (−5.0%), position 3.2 → 3.3 | NO CLEAR CHANGE | Inside the ±10% band. |
| 7 | Redirect /old-menu → /menu | 50 → 30 (−40.0%), position 11.0 → 13.5 | HURT | Clicks down 40%; also flagged as a page regression. |
| 8 | Title on /gift-cards | No snapshot before the 2026-09-20 change | NOT ENOUGH DATA | The earliest snapshot is 2026-09-30, after the change. |

Verdict mix: **2 IMPROVED, 2 HURT, 2 NO CLEAR CHANGE, 2 NOT ENOUGH DATA.**
