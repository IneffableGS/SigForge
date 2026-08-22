"""Collector root status: sealed/partial days + heartbeat freshness.

Provides operators with a single, evidence-based view of a collection root:
which UTC days are sealed, which are partial/unsealed (WORM: cannot resume in
place), whether a collector is currently running (fresh heartbeat), and
whether a stale "running" heartbeat indicates a possible stall.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.layer1_data.sources.bookticker.heartbeat import heartbeat_path
from sigforge.layer1_data.sources.bookticker.manifest import day_manifest_path


HEARTBEAT_FRESH_MAX_AGE_S = 30.0


def _parse_iso(ts: str) -> float:
    return datetime.fromisoformat(ts).timestamp()


def root_status(*, root: str | Path, now_ms: int | None = None) -> dict[str, Any]:
    """Classify the collection root: heartbeat state + per-day status.

    ``now_ms`` is a test seam for deterministic freshness classification.
    """
    root_path = Path(root)
    now = (
        datetime.now(timezone.utc).timestamp()
        if now_ms is None
        else now_ms / 1000
    )
    hb_path = heartbeat_path(root_path)
    hb: dict[str, Any] = {
        "present": hb_path.exists(),
        "running": None,
        "age_s": None,
        "state": "NOT_RUNNING",
        "messages_seen": None,
        "active_day": None,
        "reconnect_attempts": None,
    }
    if hb_path.exists():
        try:
            body = json.loads(hb_path.read_text(encoding="utf-8"))
            hb["running"] = bool(body.get("running"))
            hb["age_s"] = max(0.0, now - _parse_iso(body.get("ts", "")))
            hb["messages_seen"] = body.get("messages_seen")
            hb["active_day"] = body.get("active_day")
            hb["reconnect_attempts"] = body.get("reconnect_attempts")
            if hb["running"]:
                hb["state"] = (
                    "RUNNING"
                    if hb["age_s"] <= HEARTBEAT_FRESH_MAX_AGE_S
                    else "STALE"
                )
            else:
                hb["state"] = "STOPPED"
        except (ValueError, json.JSONDecodeError, OSError):
            hb["state"] = "CORRUPT"

    days: dict[str, Any] = {}
    raw_root = root_path / "raw"
    if raw_root.is_dir():
        for day_dir in sorted(raw_root.iterdir()):
            if not day_dir.is_dir():
                continue
            day_name = day_dir.name
            try:
                day_dt = datetime.strptime(
                    day_name, "%Y-%m-%d"
                ).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            symbols = sorted(p.name for p in day_dir.glob("*.jsonl.gz"))
            sealed = day_manifest_path(root_path, day_dt).exists()
            days[day_name] = {
                "sealed": sealed,
                "symbols_present": len(symbols),
                "symbols": symbols,
                "resume_in_place": (
                    False
                    if (not sealed and symbols)
                    else (True if sealed else None)
                ),
                "note": (
                    None
                    if sealed
                    else (
                        "partial day (WORM: cannot resume in place; new root "
                        "or human-approved cleanup required)"
                        if symbols
                        else "empty day directory"
                    )
                ),
            }

    partial_days = [
        d for d in days.values() if not d["sealed"] and d.get("symbols_present", 0) > 0
    ]
    if not hb_path.exists() and not days:
        verdict = "EMPTY"
    elif hb["state"] == "RUNNING":
        verdict = "RUNNING"
    elif hb["state"] == "STALE":
        verdict = "STALE"
    elif hb["state"] == "CORRUPT":
        verdict = "HEARTBEAT_CORRUPT"
    elif hb["state"] == "STOPPED":
        verdict = "PARTIAL_DAY_PRESENT" if partial_days else "STOPPED"
    else:
        verdict = "PARTIAL_DAY_PRESENT" if partial_days else "NOT_RUNNING"
    return {"heartbeat": hb, "days": days, "verdict": verdict}
