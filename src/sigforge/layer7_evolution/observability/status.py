"""Sprint 5 Commit 1: unified read-only observability status aggregation.

Aggregates EXISTING truth sources WITHOUT duplicating their judgment logic:

- runtime heartbeat file (written by ``runtime_health.write_heartbeat``)
- watchdog state file (written by ``run_watchdog_once``)
- recovery evidence (``ops/recovery-report-*.json``, written by startup recovery)
- open incidents (``IncidentLog.list_open`` — existing logic)
- alert channel config (``settings.alerts`` + ``FeishuNotifier.configured``)

Sections degrade independently (``available=false`` + reason) when a source
is missing. This module NEVER writes and NEVER reimplements detection logic.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - degrade on unreadable source
        return None


def _heartbeat_section(path: Path) -> dict[str, Any]:
    payload = _read_json(path)
    if payload is None:
        return {"available": False, "reason": "heartbeat file missing or unreadable"}
    return {"available": True, "payload": payload}


def _watchdog_section(path: Path) -> dict[str, Any]:
    payload = _read_json(path)
    if payload is None:
        return {"available": False, "reason": "watchdog state file missing or unreadable"}
    return {"available": True, "payload": payload}


def _recovery_section(data_dir: Path) -> dict[str, Any]:
    ops_dir = data_dir / "ops"
    if not ops_dir.is_dir():
        return {"available": False, "reason": "no ops dir"}
    reports = sorted(ops_dir.glob("recovery-report-*.json"), reverse=True)
    if not reports:
        return {"available": False, "reason": "no recovery reports"}
    parsed: list[dict[str, Any]] = []
    for report in reports:
        raw = _read_json(report)
        if raw is not None:
            parsed.append({"file": report.name, **raw})
    return {
        "available": True,
        "count": len(parsed),
        "latest": reports[0].name,
        "reports": parsed,
    }


def _incidents_section(data_dir: Path) -> dict[str, Any]:
    db = data_dir / "sigforge.db"
    if not db.exists():
        return {"available": False, "reason": "no repository db"}
    try:
        from sigforge.layer5_execution.ops.incident import IncidentLog
        from sigforge.persistence.repository import Repository

        log = IncidentLog(Repository(db))
        open_items = [item.to_dict() for item in log.list_open()]
        return {"available": True, "open_count": len(open_items), "open": open_items}
    except Exception as exc:  # noqa: BLE001 - degrade on read error
        return {"available": False, "reason": f"incident read error: {exc}"}


def _alerts_section(settings: Any) -> dict[str, Any]:
    channel = str(
        getattr(getattr(settings, "alerts", None), "push_channel", "") or ""
    )
    configured = False
    try:
        from sigforge.notifications.feishu import FeishuNotifier

        configured = FeishuNotifier().configured
    except Exception:  # noqa: BLE001
        configured = False
    return {"available": True, "push_channel": channel, "feishu_configured": configured}


@dataclass(frozen=True)
class ObservabilityStatus:
    read_only: bool = True
    runtime_health: dict[str, Any] = None  # type: ignore[assignment]
    watchdog: dict[str, Any] = None  # type: ignore[assignment]
    recovery: dict[str, Any] = None  # type: ignore[assignment]
    incidents: dict[str, Any] = None  # type: ignore[assignment]
    alerts_channel: dict[str, Any] = None  # type: ignore[assignment]

    def to_dict(self) -> dict[str, Any]:
        return {
            "read_only": self.read_only,
            "runtime_health": self.runtime_health,
            "watchdog": self.watchdog,
            "recovery": self.recovery,
            "incidents": self.incidents,
            "alerts_channel": self.alerts_channel,
        }


def build_observability_status(
    data_dir: str | Path,
    *,
    settings: Any = None,
) -> ObservabilityStatus:
    """Read-only aggregation of existing observability truth sources."""
    data_dir = Path(data_dir)
    return ObservabilityStatus(
        runtime_health=_heartbeat_section(
            data_dir / "health" / "sigforge_heartbeat.json"
        ),
        watchdog=_watchdog_section(data_dir / "health" / "watchdog_state.json"),
        recovery=_recovery_section(data_dir),
        incidents=_incidents_section(data_dir),
        alerts_channel=_alerts_section(settings),
    )
