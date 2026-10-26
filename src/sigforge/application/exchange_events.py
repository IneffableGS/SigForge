"""Attach recent Binance delisting / listing announcements to a snapshot (OI-36 decision use).

The announcement store is filled by ``scripts/ops/sync_binance_announcements.py``
every 30 minutes. A delisting announcement naming the symbol in the last
``WINDOW_DAYS`` makes ``layer4_decision.agents.risk.RiskAgent`` refuse new
positions (fail-safe: it only removes trades). A stale or missing store is
reported in the snapshot, not treated as a veto, so an outage of the sync job
cannot halt every decision; the source-health panel flags the stale job.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.binance_announcements import DB_PATH, AnnouncementStore

WINDOW_DAYS = 30
STALE_AFTER = timedelta(hours=2)
METADATA_KEY = "exchange_events"


def exchange_events_for(symbol: str, data_dir: str | Path, *, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    db = Path(data_dir) / DB_PATH
    status_file = db.parent / "status.json"
    if not db.is_file():
        return {"status": "missing", "delisting": [], "listing": []}
    status = "ok"
    try:
        finished = datetime.fromisoformat(json.loads(status_file.read_text(encoding="utf-8"))["finished_utc"])
        if now - finished > STALE_AFTER:
            status = "stale"
    except (OSError, ValueError, KeyError, TypeError):
        status = "stale"
    base = symbol.split(":")[0].split("/")[0].upper()
    events = AnnouncementStore(db).recent_for(base, days=WINDOW_DAYS, now=now)
    return {
        "status": status,
        "delisting": [e for e in events if e["catalog"] == "Delisting"],
        "listing": [e for e in events if e["catalog"] != "Delisting"],
    }


def attach_exchange_events(snapshot, data_dir: str | Path, *, now: datetime | None = None) -> None:
    try:
        snapshot.metadata[METADATA_KEY] = exchange_events_for(snapshot.symbol, data_dir, now=now)
    except Exception as exc:  # noqa: BLE001 - an unreadable store must not break analyze
        snapshot.metadata[METADATA_KEY] = {"status": f"error: {type(exc).__name__}", "delisting": [], "listing": []}
