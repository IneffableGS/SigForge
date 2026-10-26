"""Attach recent Binance delisting / listing announcements to a snapshot (OI-36 decision use).

The announcement store is filled by ``scripts/ops/sync_binance_announcements.py``
every 30 minutes. A delisting announcement naming the symbol in the last
``WINDOW_DAYS`` makes ``layer4_decision.agents.risk.RiskAgent`` refuse new
positions (fail-safe: it only removes trades).

A stale or missing store: in analysis (paper) it is only reported, so a sync
outage cannot halt research; in execution modes (testnet / live, ``fail_closed``)
it also blocks new positions, because there an unknown delisting state must not
be traded through. The sync job writes every trading profile's own data dir.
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


def _with_block(out: dict[str, Any], fail_closed: bool) -> dict[str, Any]:
    if out["delisting"]:
        out["block_new_positions"], out["block_reason"] = True, "delisting announcement"
    elif fail_closed and out["status"] != "ok":
        out["block_new_positions"] = True
        out["block_reason"] = f"announcement data {out['status']} (fail-closed in execution mode)"
    else:
        out["block_new_positions"], out["block_reason"] = False, None
    return out


def exchange_events_for(symbol: str, data_dir: str | Path, *, now: datetime | None = None,
                        fail_closed: bool = False) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    db = Path(data_dir) / DB_PATH
    status_file = db.parent / "status.json"
    if not db.is_file():
        return _with_block({"status": "missing", "delisting": [], "listing": []}, fail_closed)
    status = "ok"
    try:
        finished = datetime.fromisoformat(json.loads(status_file.read_text(encoding="utf-8"))["finished_utc"])
        if now - finished > STALE_AFTER:
            status = "stale"
    except (OSError, ValueError, KeyError, TypeError):
        status = "stale"
    base = symbol.split(":")[0].split("/")[0].upper()
    events = AnnouncementStore(db).recent_for(base, days=WINDOW_DAYS, now=now)
    return _with_block({
        "status": status,
        "delisting": [e for e in events if e["catalog"] == "Delisting"],
        "listing": [e for e in events if e["catalog"] != "Delisting"],
    }, fail_closed)


def attach_exchange_events(snapshot, data_dir: str | Path, *, now: datetime | None = None,
                           fail_closed: bool = False) -> None:
    try:
        snapshot.metadata[METADATA_KEY] = exchange_events_for(snapshot.symbol, data_dir, now=now,
                                                              fail_closed=fail_closed)
    except Exception as exc:  # noqa: BLE001 - an unreadable store must not break analyze
        snapshot.metadata[METADATA_KEY] = _with_block(
            {"status": f"error: {type(exc).__name__}", "delisting": [], "listing": []}, fail_closed)
