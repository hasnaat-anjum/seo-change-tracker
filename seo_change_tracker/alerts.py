"""Alerts: surface the changes and pages that need attention.

Alerts are severity-ranked (high first) and cover four situations:

1. The after-measurement window has closed but no GSC snapshot covering
   it has been imported yet — the change cannot be measured.
2. A change has a HURT verdict — it probably needs reverting.
3. A page's clicks dropped by 25% or more in the latest snapshot versus
   the previous one — a possible regression, change or no change.
4. A change is older than 60 days and still has no verdict.
"""

from __future__ import annotations

from datetime import date, timedelta

from .measure import VERDICT_HURT, VERDICT_NOT_ENOUGH_DATA
from .models import Change, PageSnapshot

# A page losing a quarter of its clicks between snapshots is worth a look.
PAGE_DROP_THRESHOLD_PCT = 25.0
# A change this old with no verdict is considered abandoned/unmeasured.
UNMEASURED_AGE_DAYS = 60
# A change is "stale" when its after window closed this long ago with no
# snapshot to measure it against.
STALE_AFTER_DAYS = 30


def build_alerts(
    changes: list[Change],
    snapshots: list[PageSnapshot],
    config: dict,
    today: date | None = None,
) -> list[dict]:
    """Build the severity-ranked alert list.

    Each alert is a dict with ``severity`` ("high"/"medium"/"low"),
    ``kind`` (one of the four situations above) and a plain ``message``.
    """
    today = today or date.today()
    alerts: list[dict] = []
    skip_days = int(config.get("skip_days", 7))
    window_days = int(config.get("window_days", 28))

    snapshot_dates = sorted(s.date for s in snapshots)
    latest_date = date.fromisoformat(snapshot_dates[-1]) if snapshot_dates else None

    for change in changes:
        if change.status == "reverted":
            continue
        change_date = date.fromisoformat(change.date)
        verdict = (change.measurement or {}).get("verdict")

        # 1. After window closed, but no snapshot covers it.
        after_close = change_date + timedelta(days=skip_days + window_days)
        if today > after_close and verdict in (None, VERDICT_NOT_ENOUGH_DATA):
            has_after = any(
                date.fromisoformat(d) >= change_date + timedelta(days=skip_days)
                for d in snapshot_dates
            )
            if not has_after:
                alerts.append(
                    {
                        "severity": "high",
                        "kind": "missing_snapshot",
                        "message": (
                            f"Change #{change.id} ({change.change_type} on "
                            f"{change.url}, {change.date}) cannot be measured: "
                            "its after window closed but no GSC snapshot "
                            "has been imported since the change."
                        ),
                    }
                )

        # 2. A measured change that hurt.
        if verdict == VERDICT_HURT:
            alerts.append(
                {
                    "severity": "high",
                    "kind": "hurt_change",
                    "message": (
                        f"Change #{change.id} ({change.change_type} on "
                        f"{change.url}, {change.date}) HURT performance — "
                        "consider reverting it."
                    ),
                }
            )

        # 4. Old and still unmeasured (never measured, or measured but
        #    with no usable verdict because data is missing).
        if verdict in (None, VERDICT_NOT_ENOUGH_DATA) and (today - change_date).days > UNMEASURED_AGE_DAYS:
            alerts.append(
                {
                    "severity": "medium",
                    "kind": "unmeasured_old",
                    "message": (
                        f"Change #{change.id} ({change.change_type} on "
                        f"{change.url}) is {(today - change_date).days} days "
                        "old and still has no measurement."
                    ),
                }
            )

    # 3. Pages whose clicks fell sharply in the latest snapshot.
    if len(snapshots) >= 2:
        latest = snapshots[-1]
        previous = snapshots[-2]
        for url, metrics in latest.pages.items():
            old = previous.pages.get(url)
            if old is None or old.clicks == 0:
                continue
            drop = (old.clicks - metrics.clicks) / old.clicks * 100
            if drop >= PAGE_DROP_THRESHOLD_PCT:
                alerts.append(
                    {
                        "severity": "medium",
                        "kind": "page_regression",
                        "message": (
                            f"{url}: clicks fell {drop:.1f}% "
                            f"({old.clicks} -> {metrics.clicks}) between "
                            f"{previous.date} and {latest.date}."
                        ),
                    }
                )

    severity_rank = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: severity_rank.get(a["severity"], 9))
    return alerts
