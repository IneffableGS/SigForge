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


def restart_safety(
    *,
    heartbeat_state: str,
    process_alive: bool,
    current_day_files_exist: bool,
    current_day_sealed: bool,
) -> dict[str, Any]:
    """Decide whether a collector restart is safe / needed / blocked.

    Never blind-restarts: a stale heartbeat with a live process is an ALERT
    (investigate, do not kill); a dead process with a partial WORM day is
    BLOCKED (the day cannot resume in place); a dead process with no
    current-day files or a sealed day is SAFE to start fresh.
    """
    if heartbeat_state == "RUNNING" and process_alive:
        return {"verdict": "HEALTHY", "reason": "collector running, heartbeat fresh"}
    if process_alive:
        return {
            "verdict": "ALERT",
            "reason": (
                f"heartbeat {heartbeat_state} but process alive: investigate "
                "before any action (no blind restart)"
            ),
        }
    if current_day_files_exist and not current_day_sealed:
        return {
            "verdict": "RESTART_BLOCKED",
            "reason": (
                "process dead and current UTC day is a partial WORM day: "
                "cannot resume in place; wait for next UTC day or use a fresh root"
            ),
        }
    return {
        "verdict": "RESTART_SAFE",
        "reason": "process dead and no partial WORM day blocks a fresh start",
    }


def disk_headroom(
    *,
    free_gb: float,
    forward_root_gb: float,
    warn_gb: float = 10.0,
    crit_gb: float = 5.0,
    forward_budget_gb: float = 30.0,
) -> dict[str, Any]:
    """Classify disk headroom for the forward root + drive free space."""
    if forward_root_gb > forward_budget_gb:
        return {
            "verdict": "OVER",
            "reason": (
                f"forward root {forward_root_gb:.1f} GB > budget {forward_budget_gb}"
            ),
        }
    if free_gb <= crit_gb:
        return {"verdict": "CRIT", "reason": f"free {free_gb:.1f} GB <= {crit_gb}"}
    if free_gb <= warn_gb:
        return {"verdict": "WARN", "reason": f"free {free_gb:.1f} GB <= {warn_gb}"}
    return {"verdict": "OK", "reason": "disk headroom sufficient"}


def monitor_verdict(*, restart: dict[str, Any], disk: dict[str, Any]) -> dict[str, Any]:
    """Composite operational verdict for the forward collector."""
    if restart["verdict"] == "HEALTHY" and disk["verdict"] == "OK":
        return {"verdict": "HEALTHY", "exit_code": 0, "restart": restart, "disk": disk}
    problems = [
        f"restart={restart['verdict']}",
        f"disk={disk['verdict']}",
    ]
    return {
        "verdict": "ALERT",
        "exit_code": 1,
        "problems": problems,
        "restart": restart,
        "disk": disk,
    }
