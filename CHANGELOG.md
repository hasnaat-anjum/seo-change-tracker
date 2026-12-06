# Changelog

## 1.0.0 — 2026-12-06

- Initial release.
- Change log with add / list / show / revert / delete and URL, date, type and title/meta length validation.
- GSC Pages and Queries CSV import with header aliases, bad-row tolerance and snapshot replacement.
- Before/after measurement engine with skip-days and window-days, verdicts (IMPROVED / HURT / NO CLEAR CHANGE / NOT ENOUGH DATA) and query-mix comparison.
- Dashboard, severity-ranked alerts, and reports in terminal, Markdown, JSON, CSV and self-contained HTML.
- Validated config (`window_days`, `skip_days`, `improve_threshold`, `hurt_threshold`, `site`).
- Atomic JSON store with `.bak` backup and corrupt-store handling.
- Demo data for the fictional Bean & Leaf Coffee site (8 changes, 3 snapshots, 4 verdict types).
- 195-test `unittest` suite (standard library only).
