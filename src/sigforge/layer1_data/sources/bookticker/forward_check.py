"""Forward self-collection daily check helpers (pure, testable).

Liveness classification for a collector heartbeat and sealed-day detection
for the forward-mainline daily check. Raw file sizes are never a liveness
signal: use the heartbeat only.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


HEARTBEAT_FRESH_MAX_AGE_S = 30.0


def _parse_iso(ts: str) -> float:
    return datetime.fromisoformat(ts).timestamp()


def liveness_state(
    heartbeat: dict[str, Any] | None,
    *,
    now_ms: int | None = None,
    fresh_max_age_s: float = HEARTBEAT_FRESH_MAX_AGE_S,
) -> str:
    """Classify collector liveness from the heartbeat document.

    ``now_ms`` is a test seam. Fresh = heartbeat written within
    ``fresh_max_age_s``.
    """
    if heartbeat is None:
        return "NOT_RUNNING"
    try:
        running = bool(heartbeat.get("running"))
        ts = _parse_iso(heartbeat.get("ts", ""))
    except (TypeError, ValueError):
        return "CORRUPT"
    now = (
        datetime.now(timezone.utc).timestamp()
        if now_ms is None
        else now_ms / 1000
    )
    age = max(0.0, now - ts)
    if not running:
        return "STOPPED"
    return "RUNNING" if age <= fresh_max_age_s else "STALE"


def new_sealed_days(
    current_days: dict[str, Any], *, previous_sealed: set[str]
) -> list[str]:
    """Days that are sealed now but were not sealed at the last check."""
    return sorted(
        day
        for day, info in current_days.items()
        if info.get("sealed") and day not in previous_sealed
    )
