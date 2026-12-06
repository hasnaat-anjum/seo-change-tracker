"""Data models and validation for the SEO Change Tracker.

A *change* is one SEO edit made to one URL on a known date, together with
the hypothesis behind it. A *snapshot* is one dated import of a Google
Search Console export (Pages or Queries) — the raw evidence every
measurement is computed from. Nothing here touches the network.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

# The only change types the tracker understands. Keeping this list fixed
# makes filtering, reporting and verdicts consistent across the log.
CHANGE_TYPES = (
    "title",
    "meta-description",
    "h1",
    "content-refresh",
    "internal-links",
    "schema",
    "redirect",
    "other",
)

# Search engines truncate titles around 60 characters and meta
# descriptions around 160; longer values still work, but the user
# should know they will be cut off in the results page.
TITLE_MAX_CHARS = 60
META_MAX_CHARS = 160

_URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ValidationError(ValueError):
    """Raised when user input fails validation (bad URL, date or type)."""


def validate_url(url: str) -> str:
    """Return a stripped URL, or raise ValidationError if it is not http(s)."""
    url = (url or "").strip()
    if not _URL_RE.match(url):
        raise ValidationError(
            f"Invalid URL {url!r}: must start with http:// or https://"
        )
    return url


def validate_date(value: str) -> date:
    """Parse a YYYY-MM-DD date, or raise ValidationError."""
    value = (value or "").strip()
    if not _DATE_RE.match(value):
        raise ValidationError(
            f"Invalid date {value!r}: use YYYY-MM-DD, e.g. 2026-11-15"
        )
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError(f"Invalid date {value!r}: not a real calendar date")


def validate_change_type(value: str) -> str:
    """Return a lower-cased change type, or raise ValidationError."""
    value = (value or "").strip().lower()
    if value not in CHANGE_TYPES:
        raise ValidationError(
            f"Invalid change type {value!r}: choose one of "
            + ", ".join(CHANGE_TYPES)
        )
    return value


def length_warnings(change_type: str, new_value: str) -> list[str]:
    """Return human-readable warnings when a new value is too long to display.

    A title over 60 chars or a meta description over 160 chars is only a
    warning, never an error — the change is still recorded.
    """
    warnings: list[str] = []
    if change_type == "title" and len(new_value) > TITLE_MAX_CHARS:
        warnings.append(
            f"Title is {len(new_value)} chars (over {TITLE_MAX_CHARS}); "
            "Google will likely truncate it in search results."
        )
    if change_type == "meta-description" and len(new_value) > META_MAX_CHARS:
        warnings.append(
            f"Meta description is {len(new_value)} chars "
            f"(over {META_MAX_CHARS}); Google will likely truncate it."
        )
    return warnings


@dataclass
class Change:
    """One logged SEO change to one URL."""

    id: int
    url: str
    change_type: str
    old_value: str
    new_value: str
    hypothesis: str
    date: str  # YYYY-MM-DD
    owner: str = ""
    # open = not yet measured, measured = a verdict exists,
    # reverted = the change was undone (verdicts are kept for history).
    status: str = "open"
    reverted_reason: str = ""
    reverted_date: str = ""
    # Filled in by the measurement engine; None until measured.
    measurement: dict | None = None

    def to_dict(self) -> dict:
        """Serialise the change to a plain JSON-friendly dict."""
        return {
            "id": self.id,
            "url": self.url,
            "change_type": self.change_type,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "hypothesis": self.hypothesis,
            "date": self.date,
            "owner": self.owner,
            "status": self.status,
            "reverted_reason": self.reverted_reason,
            "reverted_date": self.reverted_date,
            "measurement": self.measurement,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Change":
        """Rebuild a Change from a stored dict, tolerating missing keys."""
        return cls(
            id=int(data.get("id", 0)),
            url=str(data.get("url", "")),
            change_type=str(data.get("change_type", "other")),
            old_value=str(data.get("old_value", "")),
            new_value=str(data.get("new_value", "")),
            hypothesis=str(data.get("hypothesis", "")),
            date=str(data.get("date", "")),
            owner=str(data.get("owner", "")),
            status=str(data.get("status", "open")),
            reverted_reason=str(data.get("reverted_reason", "")),
            reverted_date=str(data.get("reverted_date", "")),
            measurement=data.get("measurement"),
        )


@dataclass
class PageMetrics:
    """Search performance of one page in one GSC snapshot."""

    clicks: int = 0
    impressions: int = 0
    ctr: float = 0.0  # percent, e.g. 2.5 means 2.5%
    position: float = 0.0  # average position, lower is better

    def to_dict(self) -> dict:
        """Serialise the metrics to a plain JSON-friendly dict."""
        return {
            "clicks": self.clicks,
            "impressions": self.impressions,
            "ctr": self.ctr,
            "position": self.position,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PageMetrics":
        """Rebuild PageMetrics from a stored dict, tolerating missing keys."""
        return cls(
            clicks=int(data.get("clicks", 0) or 0),
            impressions=int(data.get("impressions", 0) or 0),
            ctr=float(data.get("ctr", 0.0) or 0.0),
            position=float(data.get("position", 0.0) or 0.0),
        )


@dataclass
class PageSnapshot:
    """One dated GSC Pages export: performance per URL on that date."""

    date: str  # YYYY-MM-DD — the date the snapshot represents
    label: str = ""
    pages: dict[str, PageMetrics] = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Serialise the snapshot to a plain JSON-friendly dict."""
        return {
            "date": self.date,
            "label": self.label,
            "pages": {url: m.to_dict() for url, m in self.pages.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PageSnapshot":
        """Rebuild a PageSnapshot from a stored dict."""
        return cls(
            date=str(data.get("date", "")),
            label=str(data.get("label", "")),
            pages={
                url: PageMetrics.from_dict(m)
                for url, m in data.get("pages", {}).items()
            },
        )


@dataclass
class QuerySnapshot:
    """One dated GSC Queries export for a single page URL."""

    date: str  # YYYY-MM-DD
    page: str  # the URL the queries belong to
    label: str = ""
    queries: dict[str, PageMetrics] = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Serialise the snapshot to a plain JSON-friendly dict."""
        return {
            "date": self.date,
            "page": self.page,
            "label": self.label,
            "queries": {q: m.to_dict() for q, m in self.queries.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> "QuerySnapshot":
        """Rebuild a QuerySnapshot from a stored dict."""
        return cls(
            date=str(data.get("date", "")),
            page=str(data.get("page", "")),
            label=str(data.get("label", "")),
            queries={
                q: PageMetrics.from_dict(m)
                for q, m in data.get("queries", {}).items()
            },
        )
