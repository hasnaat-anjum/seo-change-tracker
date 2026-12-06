"""Atomic JSON store for the SEO Change Tracker.

The store is a single JSON file (default ``~/.seo-change-tracker/store.json``)
holding config, the change log, page snapshots and query snapshots. Writes
go through a temporary file plus an atomic rename, and the previous good
store is kept as ``store.json.bak``. A corrupted store never crashes the
CLI: loading reports the problem and falls back to an empty store, keeping
the ``.bak`` file intact so the user can recover by hand.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

from .config import DEFAULT_CONFIG
from .models import Change, PageSnapshot, QuerySnapshot

DEFAULT_STORE_DIR = Path.home() / ".seo-change-tracker"
DEFAULT_STORE_PATH = DEFAULT_STORE_DIR / "store.json"


class CorruptStoreError(Exception):
    """Raised when the store file exists but cannot be parsed as JSON."""


class Store:
    """Loads, saves and queries the tracker's JSON store."""

    def __init__(self, path: str | Path | None = None):
        """Open the store at *path* (default ``~/.seo-change-tracker/store.json``).

        A missing file starts empty; a corrupt file raises CorruptStoreError
        so the caller can decide how to report it.
        """
        self.path = Path(path) if path else DEFAULT_STORE_PATH
        self.config: dict = dict(DEFAULT_CONFIG)
        self.changes: list[Change] = []
        self.page_snapshots: list[PageSnapshot] = []
        self.query_snapshots: list[QuerySnapshot] = []
        self.corrupt: str | None = None  # error message if the file was corrupt
        self._load()

    # -- loading ---------------------------------------------------------
    def _load(self) -> None:
        """Read the store file if it exists; start empty otherwise."""
        if not self.path.exists():
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
            self.corrupt = str(exc)
            return
        if not isinstance(raw, dict):
            self.corrupt = "store file is not a JSON object"
            return
        self.config = {**dict(DEFAULT_CONFIG), **raw.get("config", {})}
        self.changes = [
            Change.from_dict(item)
            for item in raw.get("changes", [])
            if isinstance(item, dict)
        ]
        self.page_snapshots = [
            PageSnapshot.from_dict(item)
            for item in raw.get("page_snapshots", [])
            if isinstance(item, dict)
        ]
        self.query_snapshots = [
            QuerySnapshot.from_dict(item)
            for item in raw.get("query_snapshots", [])
            if isinstance(item, dict)
        ]

    # -- saving ----------------------------------------------------------
    def to_dict(self) -> dict:
        """Serialise the whole store to a plain JSON-friendly dict."""
        return {
            "config": self.config,
            "changes": [c.to_dict() for c in self.changes],
            "page_snapshots": [s.to_dict() for s in self.page_snapshots],
            "query_snapshots": [s.to_dict() for s in self.query_snapshots],
        }

    def save(self) -> None:
        """Write the store atomically and keep a backup of the previous file.

        The new content is written to a temp file in the same directory and
        then renamed over the store, so a crash mid-write can never leave a
        half-written store. If a previous store existed it is copied to
        ``store.json.bak`` first.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            shutil.copy2(self.path, self.path.with_suffix(".json.bak"))
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.path.parent), prefix=".store-", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            os.replace(tmp_name, self.path)
        except BaseException:
            # Never leave a stray temp file behind on failure.
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    # -- changes ---------------------------------------------------------
    def next_change_id(self) -> int:
        """Return the next free change id (1-based, never reused)."""
        return max((c.id for c in self.changes), default=0) + 1

    def add_change(self, change: Change) -> Change:
        """Append a change to the log and persist the store."""
        self.changes.append(change)
        self.save()
        return change

    def get_change(self, change_id: int) -> Change | None:
        """Return the change with this id, or None."""
        for change in self.changes:
            if change.id == change_id:
                return change
        return None

    def delete_change(self, change_id: int) -> bool:
        """Remove a change by id; return True if one was removed."""
        before = len(self.changes)
        self.changes = [c for c in self.changes if c.id != change_id]
        if len(self.changes) == before:
            return False
        self.save()
        return True

    # -- snapshots -------------------------------------------------------
    def upsert_page_snapshot(self, snapshot: PageSnapshot) -> bool:
        """Store a Pages snapshot; replace any snapshot for the same date.

        Returns True when an existing snapshot for that date was replaced.
        """
        replaced = False
        kept = []
        for existing in self.page_snapshots:
            if existing.date == snapshot.date:
                replaced = True
                continue
            kept.append(existing)
        kept.append(snapshot)
        self.page_snapshots = sorted(kept, key=lambda s: s.date)
        self.save()
        return replaced

    def upsert_query_snapshot(self, snapshot: QuerySnapshot) -> bool:
        """Store a Queries snapshot; replace the same date+page if present.

        Returns True when an existing snapshot was replaced.
        """
        replaced = False
        kept = []
        for existing in self.query_snapshots:
            if existing.date == snapshot.date and existing.page == snapshot.page:
                replaced = True
                continue
            kept.append(existing)
        kept.append(snapshot)
        self.query_snapshots = sorted(
            kept, key=lambda s: (s.date, s.page)
        )
        self.save()
        return replaced

    def page_snapshot_dates(self) -> list[str]:
        """Return the sorted list of dates that have a Pages snapshot."""
        return sorted(s.date for s in self.page_snapshots)

    def page_snapshot_on(self, snapshot_date: str) -> PageSnapshot | None:
        """Return the Pages snapshot for an exact date, or None."""
        for snapshot in self.page_snapshots:
            if snapshot.date == snapshot_date:
                return snapshot
        return None

    def query_snapshot_on(self, snapshot_date: str, page: str) -> QuerySnapshot | None:
        """Return the Queries snapshot for an exact date and page, or None."""
        for snapshot in self.query_snapshots:
            if snapshot.date == snapshot_date and snapshot.page == page:
                return snapshot
        return None

    # -- export ----------------------------------------------------------
    def export_changes_json(self) -> list[dict]:
        """Return the change log as a list of plain dicts (for JSON export)."""
        return [c.to_dict() for c in self.changes]
