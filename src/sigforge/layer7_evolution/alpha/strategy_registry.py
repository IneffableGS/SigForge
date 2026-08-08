"""Strategy Candidate Registry (Phase AL-2 A).

Strategy (alpha family) lifecycle management with states
``candidate -> shadow -> validated -> deprecated``. Append-only transition
audit, runtime projection registry. Independent from bandit arms: registering
or deprecating a strategy never touches BanditPolicy / arm state.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


STRATEGY_STATUSES = ("candidate", "shadow", "validated", "deprecated")

_VALID_TRANSITIONS: dict[str, set[str]] = {
    "": {"candidate"},
    "candidate": {"shadow", "validated", "deprecated"},
    "shadow": {"validated", "deprecated"},
    "validated": {"deprecated"},
    "deprecated": set(),
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class StrategyTransitionEvent:
    """Append-only audit fact for one strategy status change."""

    strategy_id: str
    from_status: str
    to_status: str
    reason: str
    evidence: str = ""
    timestamp: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "reason": self.reason,
            "evidence": self.evidence,
            "timestamp": self.timestamp,
        }


@dataclass(frozen=True)
class StrategyCandidate:
    """Current projected state of one strategy candidate."""

    strategy_id: str
    family: str
    status: str = "candidate"
    name: str = ""
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)
    evidence: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "family": self.family,
            "status": self.status,
            "name": self.name,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "evidence": self.evidence,
            "meta": dict(self.meta),
        }


class StrategyRegistry:
    """Runtime projection over append-only strategy lifecycle events."""

    def __init__(self) -> None:
        self._candidates: dict[str, StrategyCandidate] = {}
        self._events: list[StrategyTransitionEvent] = []

    def register(
        self,
        strategy_id: str,
        family: str,
        *,
        name: str = "",
        evidence: str = "",
        meta: dict[str, Any] | None = None,
    ) -> StrategyCandidate:
        """Register a new candidate (idempotent: returns existing candidate)."""

        existing = self._candidates.get(strategy_id)
        if existing is not None:
            return existing
        if not strategy_id or not family:
            raise ValueError("strategy_id and family are required")
        candidate = StrategyCandidate(
            strategy_id=strategy_id,
            family=family,
            name=name or family,
            evidence=evidence,
            meta=dict(meta or {}),
        )
        self._candidates[strategy_id] = candidate
        self._events.append(
            StrategyTransitionEvent(
                strategy_id=strategy_id,
                from_status="",
                to_status="candidate",
                reason="REGISTERED",
                evidence=evidence,
            )
        )
        return candidate

    def transition(
        self,
        strategy_id: str,
        to_status: str,
        *,
        reason: str,
        evidence: str = "",
    ) -> bool:
        """Move a strategy to ``to_status``; returns False on no-op/duplicate."""

        candidate = self._candidates.get(strategy_id)
        if candidate is None:
            raise KeyError(f"unknown strategy_id: {strategy_id}")
        if to_status not in STRATEGY_STATUSES:
            raise ValueError(f"invalid status: {to_status!r}")
        if to_status == candidate.status:
            return False
        if to_status not in _VALID_TRANSITIONS.get(candidate.status, set()):
            raise ValueError(
                f"invalid transition {candidate.status!r} -> {to_status!r}"
            )
        updated = StrategyCandidate(
            strategy_id=candidate.strategy_id,
            family=candidate.family,
            status=to_status,
            name=candidate.name,
            created_at=candidate.created_at,
            updated_at=_now_iso(),
            evidence=evidence or candidate.evidence,
            meta=dict(candidate.meta),
        )
        self._candidates[strategy_id] = updated
        self._events.append(
            StrategyTransitionEvent(
                strategy_id=strategy_id,
                from_status=candidate.status,
                to_status=to_status,
                reason=reason,
                evidence=evidence,
            )
        )
        return True

    def get(self, strategy_id: str) -> StrategyCandidate | None:
        return self._candidates.get(strategy_id)

    def list(self, *, status: str | None = None) -> list[StrategyCandidate]:
        out = [c for c in self._candidates.values()]
        if status is not None:
            out = [c for c in out if c.status == status]
        return sorted(out, key=lambda c: c.created_at)

    def eligible_ids(self) -> list[str]:
        """Non-deprecated strategy ids (selection-engine candidate set)."""

        return [
            c.strategy_id
            for c in self._candidates.values()
            if c.status != "deprecated"
        ]

    def events(
        self,
        strategy_id: str | None = None,
    ) -> list[StrategyTransitionEvent]:
        if strategy_id is None:
            return list(self._events)
        return [e for e in self._events if e.strategy_id == strategy_id]

    def snapshot(self) -> dict[str, Any]:
        return {
            "strategies": {
                sid: c.to_dict() for sid, c in self._candidates.items()
            },
            "events": [e.to_dict() for e in self._events],
            "eligible_ids": self.eligible_ids(),
        }
