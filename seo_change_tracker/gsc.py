"""Google Search Console CSV parsing.

Reads the CSV files Google Search Console lets you export (Pages and
Queries reports) and turns them into metrics. GSC's exported headers vary
by locale and by report, so column names are matched through aliases and
matching is case-insensitive. Bad rows (blank URL, non-numeric numbers)
are skipped and counted instead of aborting the whole import — one broken
row in a 500-row export must not lose the other 499.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from .models import PageMetrics

# Header aliases, matched case-insensitively after stripping whitespace.
# GSC exports have used all of these spellings across reports and locales.
PAGE_URL_HEADERS = ("page", "url", "top pages", "top page")
QUERY_HEADERS = ("query", "top queries", "top query", "keyword")
CLICKS_HEADERS = ("clicks",)
IMPRESSIONS_HEADERS = ("impressions",)
CTR_HEADERS = ("ctr",)
POSITION_HEADERS = ("position", "average position", "avg. position", "avg position")


@dataclass
class CsvImportResult:
    """Outcome of parsing one GSC CSV file."""

    rows: dict[str, PageMetrics] = field(default_factory=dict)
    imported: int = 0  # rows successfully parsed
    skipped: int = 0  # rows ignored (blank key or unparseable numbers)
    errors: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        """Total data rows seen (imported + skipped)."""
        return self.imported + self.skipped


def _normalise_header(name: str) -> str:
    """Lower-case and strip a header cell for alias matching."""
    return " ".join((name or "").strip().lower().split())


def _find_column(headers: list[str], aliases: tuple[str, ...]) -> str | None:
    """Return the actual header text matching one of the aliases, or None."""
    normalised = {_normalise_header(h): h for h in headers}
    for alias in aliases:
        if alias in normalised:
            return normalised[alias]
    return None


def _parse_int(raw: str) -> int | None:
    """Parse an integer that may contain commas or spaces; None if bad."""
    try:
        return int(str(raw).strip().replace(",", "").replace(" ", ""))
    except (ValueError, TypeError):
        return None


def _parse_float(raw: str) -> float | None:
    """Parse a float that may carry a % sign or commas; None if bad."""
    try:
        text = str(raw).strip().replace(",", "").replace("%", "")
        return float(text)
    except (ValueError, TypeError):
        return None


def parse_gsc_csv(text: str, kind: str = "pages") -> CsvImportResult:
    """Parse a GSC Pages or Queries CSV export.

    *kind* is ``"pages"`` (key column is the page URL) or ``"queries"``
    (key column is the search query). Returns the parsed rows plus counts
    of imported and skipped rows. Raises ValueError when the header row
    is missing a required column.
    """
    if kind not in ("pages", "queries"):
        raise ValueError(f"Unknown CSV kind {kind!r}: use 'pages' or 'queries'")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("CSV file is empty — no header row found")
    headers = [h for h in reader.fieldnames if h is not None]

    key_aliases = PAGE_URL_HEADERS if kind == "pages" else QUERY_HEADERS
    key_col = _find_column(headers, key_aliases)
    clicks_col = _find_column(headers, CLICKS_HEADERS)
    impressions_col = _find_column(headers, IMPRESSIONS_HEADERS)
    ctr_col = _find_column(headers, CTR_HEADERS)
    position_col = _find_column(headers, POSITION_HEADERS)

    missing = []
    if key_col is None:
        missing.append("Page/URL" if kind == "pages" else "Query")
    if clicks_col is None:
        missing.append("Clicks")
    if impressions_col is None:
        missing.append("Impressions")
    if ctr_col is None:
        missing.append("CTR")
    if position_col is None:
        missing.append("Position")
    if missing:
        raise ValueError(
            "CSV is missing required column(s): " + ", ".join(missing)
        )

    result = CsvImportResult()
    for line_no, row in enumerate(reader, start=2):
        key = (row.get(key_col) or "").strip()
        if not key:
            result.skipped += 1
            result.errors.append(f"Row {line_no}: missing page/query value")
            continue
        clicks = _parse_int(row.get(clicks_col))
        impressions = _parse_int(row.get(impressions_col))
        ctr = _parse_float(row.get(ctr_col))
        position = _parse_float(row.get(position_col))
        if clicks is None or impressions is None or ctr is None or position is None:
            result.skipped += 1
            result.errors.append(
                f"Row {line_no}: non-numeric value for {key!r}"
            )
            continue
        # A URL seen twice in one export keeps its last row (dedup).
        result.rows[key] = PageMetrics(
            clicks=clicks, impressions=impressions, ctr=ctr, position=position
        )
        result.imported += 1
    return result


def parse_gsc_file(path: str, kind: str = "pages") -> CsvImportResult:
    """Read a CSV file from disk and parse it as a GSC export."""
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        return parse_gsc_csv(handle.read(), kind=kind)
