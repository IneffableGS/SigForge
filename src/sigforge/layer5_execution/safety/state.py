"""Safety operational states (Phase 2B-1).

Extends the runtime TradingState triad with RECOVERY / EMERGENCY for the
Safety Control Plane. Maps onto TradingContext for RiskGuard block-open.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4

from sigforge.contracts.trading_state import TradingState


class SafetyState(StrEnum):
    NORMAL = "normal"
    HALTED = "halted"
    REDUCING = "reducing"
    RECOVERY = "recovery"
    EMERGENCY = "emergency"


# Legal directed edges. Same-state transitions are always illegal.
_ALLOWED: dict[SafetyState, frozenset[SafetyState]] = {
    SafetyState.NORMAL: frozenset(
        {
            SafetyState.HALTED,
            SafetyState.REDUCING,
            SafetyState.RECOVERY,
            SafetyState.EMERGENCY,
        }
    ),
    SafetyState.HALTED: frozenset(
        {
            SafetyState.REDUCING,
            SafetyState.RECOVERY,
            SafetyState.EMERGENCY,
        }
    ),
    SafetyState.REDUCING: frozenset(
        {
            SafetyState.HALTED,
            SafetyState.EMERGENCY,
        }
    ),
    SafetyState.RECOVERY: frozenset(
        {
            SafetyState.NORMAL,
            SafetyState.HALTED,
            SafetyState.EMERGENCY,
        }
    ),
    SafetyState.EMERGENCY: frozenset(
        {
            SafetyState.HALTED,
            SafetyState.RECOVERY,
            SafetyState.REDUCING,
        }
    ),
}


class IllegalTransitionError(ValueError):
    """Raised when a transition is not in the frozen legal graph."""


@dataclass(frozen=True, slots=True)
class SafetyAuditEvent:
    event_id: str
    timestamp: str
    old_state: SafetyState
    new_state: SafetyState
    reason: str
    source: str
    result: str  # "ok" | "rejected"

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "old_state": self.old_state.value,
            "new_state": self.new_state.value,
            "reason": self.reason,
            "source": self.source,
            "result": self.result,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SafetyAuditEvent:
        return cls(
            event_id=str(data["event_id"]),
            timestamp=str(data["timestamp"]),
            old_state=SafetyState(str(data["old_state"])),
            new_state=SafetyState(str(data["new_state"])),
            reason=str(data.get("reason", "")),
            source=str(data.get("source", "")),
            result=str(data.get("result", "ok")),
        )


@dataclass
class SafetySnapshot:
    """Persisted safety control state."""

    state: SafetyState = SafetyState.NORMAL
    kill_armed: bool = False
    kill_switch: bool = False
    flatten_active: bool = False
    flatten_campaign_id: str | None = None
    promotion_locked: bool = False
    last_reason: str = ""
    last_source: str = ""
    fail_closed_on_load: bool = False
    audit_log: list[SafetyAuditEvent] = field(default_factory=list)
    updated_at: str = ""
    schema_version: str = "1"

    @property
    def opens_allowed(self) -> bool:
        return self.state == SafetyState.NORMAL and not self.kill_switch

    def to_trading_state(self) -> TradingState:
        if self.state == SafetyState.REDUCING:
            return TradingState.REDUCING
        if self.state == SafetyState.NORMAL and not self.kill_switch:
            return TradingState.NORMAL
        # HALTED / RECOVERY / EMERGENCY → HALTED for RiskGuard
        return TradingState.HALTED

    def effective_kill_switch(self) -> bool:
        if self.state in (
            SafetyState.HALTED,
            SafetyState.REDUCING,
            SafetyState.RECOVERY,
            SafetyState.EMERGENCY,
        ):
            return True
        return bool(self.kill_switch)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "state": self.state.value,
            "kill_armed": self.kill_armed,
            "kill_switch": self.effective_kill_switch(),
            "flatten_active": self.flatten_active,
            "flatten_campaign_id": self.flatten_campaign_id,
            "promotion_locked": self.promotion_locked,
            "last_reason": self.last_reason,
            "last_source": self.last_source,
            "fail_closed_on_load": self.fail_closed_on_load,
            "audit_log": [e.to_dict() for e in self.audit_log],
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SafetySnapshot:
        audit_raw = data.get("audit_log") or []
        events: list[SafetyAuditEvent] = []
        for item in audit_raw:
            if isinstance(item, dict):
                try:
                    events.append(SafetyAuditEvent.from_dict(item))
                except (KeyError, ValueError):
                    continue
        return cls(
            state=SafetyState(str(data.get("state", SafetyState.NORMAL.value))),
            kill_armed=bool(data.get("kill_armed", False)),
            kill_switch=bool(data.get("kill_switch", False)),
            flatten_active=bool(data.get("flatten_active", False)),
            flatten_campaign_id=data.get("flatten_campaign_id"),
            promotion_locked=bool(data.get("promotion_locked", False)),
            last_reason=str(data.get("last_reason", "")),
            last_source=str(data.get("last_source", "")),
            fail_closed_on_load=bool(data.get("fail_closed_on_load", False)),
            audit_log=events,
            updated_at=str(data.get("updated_at", "")),
            schema_version=str(data.get("schema_version", "1")),
        )


def is_transition_allowed(old: SafetyState, new: SafetyState) -> bool:
    if old == new:
        return False
    return new in _ALLOWED.get(old, frozenset())


def make_audit_event(
    *,
    old_state: SafetyState,
    new_state: SafetyState,
    reason: str,
    source: str,
    result: str,
) -> SafetyAuditEvent:
    return SafetyAuditEvent(
        event_id=str(uuid4()),
        timestamp=datetime.now(timezone.utc).isoformat(),
        old_state=old_state,
        new_state=new_state,
        reason=reason,
        source=source,
        result=result,
    )


_AUDIT_CAP = 200
