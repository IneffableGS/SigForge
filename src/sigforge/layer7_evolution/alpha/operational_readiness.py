"""Sprint 3B Commit 2: first-order operational readiness checklist (read-only).

Checks only configuration and the runtime heartbeat file; never builds an
App, never touches canonical data, and never calls the venue.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ReadinessItem:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class OperationalReadiness:
    items: tuple[ReadinessItem, ...]
    ok: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "items": [
                {"name": item.name, "ok": item.ok, "detail": item.detail}
                for item in self.items
            ],
        }


def build_operational_readiness(
    settings: Any,
    *,
    heartbeat_path: str | Path | None = None,
    heartbeat_max_age_sec: int = 180,
) -> OperationalReadiness:
    """Read-only first-order operational readiness checklist."""
    items: list[ReadinessItem] = []

    force_open = settings.alpha.ops_gate.force_open
    items.append(
        ReadinessItem(
            "force_open_disabled",
            force_open is False,
            f"force_open={force_open!r}",
        )
    )
    modes = list(settings.execution.auto_confirm_modes)
    items.append(
        ReadinessItem(
            "auto_confirm_empty",
            modes == [],
            f"auto_confirm_modes={modes!r}",
        )
    )
    soft = list(settings.alpha.ops_gate.soft_block_modes or [])
    items.append(
        ReadinessItem(
            "live_soft_blocked",
            "live" in soft,
            f"soft_block_modes={soft!r}",
        )
    )
    channel = str(getattr(settings.alerts, "push_channel", "") or "")
    items.append(
        ReadinessItem(
            "alert_channel_configured",
            channel != "none",
            f"push_channel={channel!r}",
        )
    )
    role = str(getattr(settings, "profile_role", "") or "")
    items.append(
        ReadinessItem("trading_profile", role == "trading", f"profile_role={role!r}")
    )

    if heartbeat_path is not None:
        hb = Path(heartbeat_path)
        fresh = False
        detail = "heartbeat file missing"
        if hb.exists():
            age = time.time() - hb.stat().st_mtime
            fresh = age <= heartbeat_max_age_sec
            detail = f"heartbeat age={age:.0f}s (max {heartbeat_max_age_sec}s)"
        items.append(ReadinessItem("heartbeat_fresh", fresh, detail))

    return OperationalReadiness(tuple(items), all(item.ok for item in items))
