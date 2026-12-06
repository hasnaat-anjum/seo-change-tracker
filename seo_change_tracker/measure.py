"""Measurement engine: before/after comparison and verdicts.

For each change the engine picks two GSC snapshots:

* **before** — the latest Pages snapshot dated *before* the change date.
* **after** — the latest Pages snapshot dated on or after
  ``change date + skip_days`` (the recrawl grace period) and no later than
  ``change date + skip_days + window_days``. If no snapshot falls inside
  that window, the latest snapshot after the skip date is used instead,
  so a late import still measures the change.

A verdict is only ever given when both snapshots exist and both contain
the changed URL. Percentages are rounded to 1 decimal; positions to
1 decimal. CTR is stored as a percent (2.5 means 2.5%).
"""

from __future__ import annotations

from datetime import date, timedelta

from .models import Change, PageMetrics, PageSnapshot, QuerySnapshot

# Verdict labels — kept as constants so reports, alerts and tests agree.
VERDICT_IMPROVED = "IMPROVED"
VERDICT_HURT = "HURT"
VERDICT_NO_CLEAR_CHANGE = "NO CLEAR CHANGE"
VERDICT_NOT_ENOUGH_DATA = "NOT ENOUGH DATA"

# A position move of half a place or less counts as "stable" for the
# CTR-based improvement rule.
POSITION_STABLE_DELTA = 0.5
# A position worsening of 2 or more places counts as real harm.
POSITION_HURT_DELTA = 2.0


def pct_change(before: float, after: float) -> float | None:
    """Percent change from *before* to *after*, rounded to 1 decimal.

    Returns None when *before* is zero (a percent change is meaningless
    there) so callers can treat it as "no baseline" instead of inventing
    an infinite number.
    """
    if before == 0:
        return None
    return round((after - before) / before * 100, 1)


def pick_windows(
    change_date: date,
    snapshots: list[PageSnapshot],
    skip_days: int,
    window_days: int,
) -> tuple[PageSnapshot | None, PageSnapshot | None]:
    """Pick the before and after snapshots for a change.

    Returns ``(before, after)`` where either side may be None when no
    snapshot qualifies. *before* is the latest snapshot strictly before
    the change date; *after* is the latest snapshot inside the window
    ``[change + skip_days, change + skip_days + window_days]``, falling
    back to the latest snapshot on or after ``change + skip_days``.
    """
    before_candidates = [s for s in snapshots if _parse(s.date) < change_date]
    before = max(before_candidates, key=lambda s: s.date) if before_candidates else None

    after_start = change_date + timedelta(days=skip_days)
    after_end = after_start + timedelta(days=window_days)
    in_window = [
        s
        for s in snapshots
        if after_start <= _parse(s.date) <= after_end
    ]
    if in_window:
        after = max(in_window, key=lambda s: s.date)
    else:
        later = [s for s in snapshots if _parse(s.date) >= after_start]
        after = max(later, key=lambda s: s.date) if later else None
    return before, after


def _parse(value: str) -> date:
    """Parse a stored YYYY-MM-DD date (store contents are validated on write)."""
    return date.fromisoformat(value)


def decide_verdict(
    clicks_pct: float | None,
    ctr_pct: float | None,
    position_delta: float | None,
    improve_threshold: float = 10,
    hurt_threshold: float = 10,
) -> str:
    """Decide a verdict from the three comparison numbers.

    * IMPROVED — clicks up by at least the improve threshold with the
      position no worse, OR CTR up by at least 15% with a stable position.
    * HURT — clicks down by at least the hurt threshold, OR the position
      worsened by 2 or more places.
    * NO CLEAR CHANGE — everything else (a small move either way).
    * NOT ENOUGH DATA — handled by the caller when a snapshot is missing;
      this function never returns it.
    """
    if position_delta is None:
        position_delta = 0.0
    if clicks_pct is not None and clicks_pct <= -hurt_threshold:
        return VERDICT_HURT
    if position_delta >= POSITION_HURT_DELTA:
        return VERDICT_HURT
    if clicks_pct is not None and clicks_pct >= improve_threshold and position_delta <= 0:
        return VERDICT_IMPROVED
    if ctr_pct is not None and ctr_pct >= 15 and abs(position_delta) <= POSITION_STABLE_DELTA:
        return VERDICT_IMPROVED
    return VERDICT_NO_CLEAR_CHANGE


def recommendation_for(verdict: str) -> str:
    """One-line advice for a verdict: keep, revert, or keep watching."""
    return {
        VERDICT_IMPROVED: "Keep — the change helped. Leave it in place.",
        VERDICT_HURT: "Revert — the change hurt performance. Undo it.",
        VERDICT_NO_CLEAR_CHANGE: "Watch — no clear effect yet. Leave it and re-check later.",
        VERDICT_NOT_ENOUGH_DATA: "Wait — import a GSC snapshot covering the after window.",
    }[verdict]


def measure_change(
    change: Change,
    snapshots: list[PageSnapshot],
    query_snapshots: list[QuerySnapshot],
    config: dict,
) -> dict:
    """Measure one change and return its measurement dict.

    The dict carries the snapshot dates used, the before/after numbers,
    the percent changes, the verdict, the recommendation, and — when
    Queries snapshots exist for both windows — a query-mix comparison
    (top queries gained and lost).
    """
    change_date = _parse(change.date)
    skip_days = int(config.get("skip_days", 7))
    window_days = int(config.get("window_days", 28))
    before_snap, after_snap = pick_windows(
        change_date, snapshots, skip_days, window_days
    )

    measurement: dict = {
        "before_date": before_snap.date if before_snap else None,
        "after_date": after_snap.date if after_snap else None,
        "before": None,
        "after": None,
        "clicks_pct": None,
        "impressions_pct": None,
        "ctr_pct": None,
        "position_delta": None,
        "verdict": VERDICT_NOT_ENOUGH_DATA,
        "recommendation": recommendation_for(VERDICT_NOT_ENOUGH_DATA),
        "query_mix": None,
    }

    before_metrics = before_snap.pages.get(change.url) if before_snap else None
    after_metrics = after_snap.pages.get(change.url) if after_snap else None
    # Record whichever side exists, so reports can show partial data
    # instead of hiding a snapshot that was actually imported.
    measurement["before"] = before_metrics.to_dict() if before_metrics else None
    measurement["after"] = after_metrics.to_dict() if after_metrics else None
    if before_metrics is None or after_metrics is None:
        return measurement

    measurement["clicks_pct"] = pct_change(before_metrics.clicks, after_metrics.clicks)
    measurement["impressions_pct"] = pct_change(
        before_metrics.impressions, after_metrics.impressions
    )
    measurement["ctr_pct"] = pct_change(before_metrics.ctr, after_metrics.ctr)
    measurement["position_delta"] = round(
        after_metrics.position - before_metrics.position, 1
    )
    verdict = decide_verdict(
        measurement["clicks_pct"],
        measurement["ctr_pct"],
        measurement["position_delta"],
        improve_threshold=float(config.get("improve_threshold", 10)),
        hurt_threshold=float(config.get("hurt_threshold", 10)),
    )
    measurement["verdict"] = verdict
    measurement["recommendation"] = recommendation_for(verdict)

    # Query-mix comparison: which search queries gained or lost clicks
    # between the two windows, when Queries snapshots exist for both.
    before_q = _queries_for(query_snapshots, before_snap.date, change.url)
    after_q = _queries_for(query_snapshots, after_snap.date, change.url)
    if before_q is not None and after_q is not None:
        measurement["query_mix"] = compare_query_mix(before_q, after_q)
    return measurement


def _queries_for(
    snapshots: list[QuerySnapshot], snapshot_date: str, page: str
) -> dict[str, PageMetrics] | None:
    """Return the query->metrics map for a date+page, or None if absent."""
    for snap in snapshots:
        if snap.date == snapshot_date and snap.page == page:
            return snap.queries
    return None


def compare_query_mix(
    before: dict[str, PageMetrics], after: dict[str, PageMetrics]
) -> dict:
    """Compare query performance between two snapshots.

    Returns the top queries gained (in the after snapshot but not before,
    or with more clicks), the top queries lost, and per-query click deltas
    for queries present in both.
    """
    gained: list[dict] = []
    lost: list[dict] = []
    changed: list[dict] = []
    for query, metrics in after.items():
        if query not in before:
            gained.append(
                {"query": query, "clicks": metrics.clicks, "position": metrics.position}
            )
        else:
            delta = metrics.clicks - before[query].clicks
            if delta != 0:
                changed.append(
                    {
                        "query": query,
                        "clicks_before": before[query].clicks,
                        "clicks_after": metrics.clicks,
                        "clicks_delta": delta,
                    }
                )
    for query, metrics in before.items():
        if query not in after:
            lost.append(
                {"query": query, "clicks": metrics.clicks, "position": metrics.position}
            )
    gained.sort(key=lambda item: item["clicks"], reverse=True)
    lost.sort(key=lambda item: item["clicks"], reverse=True)
    changed.sort(key=lambda item: abs(item["clicks_delta"]), reverse=True)
    return {
        "gained": gained[:5],
        "lost": lost[:5],
        "changed": changed[:5],
        "gained_count": len(gained),
        "lost_count": len(lost),
    }


def measure_all(
    changes: list[Change],
    snapshots: list[PageSnapshot],
    query_snapshots: list[QuerySnapshot],
    config: dict,
) -> list[Change]:
    """Measure every open or previously measured change and store the result.

    Reverted changes are skipped — their verdict is history, not a live
    question. Returns the list of changes that were (re)measured.
    """
    measured = []
    for change in changes:
        if change.status == "reverted":
            continue
        change.measurement = measure_change(
            change, snapshots, query_snapshots, config
        )
        change.status = "measured"
        measured.append(change)
    return measured
