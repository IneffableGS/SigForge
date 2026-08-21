"""P0: pilot state machine + append-only persistence (isolated domain)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.pilot.context import PilotPhase


class PilotStateError(ValueError):
    """Illegal pilot state transition (fail-closed)."""


_REQUIRE_APPROVAL: dict[PilotPhase, PilotPhase] = {
    PilotPhase.P3_MAINNET_50: PilotPhase.P2_DEMO,
    PilotPhase.P4_MAINNET_200: PilotPhase.P3_MAINNET_50,
}


class PilotStateMachine:
    """P0->P1->P2->P3->P4 with approval gates; HALTED/STOPPED terminal.

    Deliberately has no ``real_trading_eligible`` / ``certified_candidate``
    fields: the pilot can never mutate certification or eligibility.
    """

    def __init__(self, initial: PilotPhase = PilotPhase.P0_ARCHITECTURE_READY) -> None:
        self._current = initial
        self._history: list[dict[str, Any]] = []

    @property
    def current(self) -> PilotPhase:
        return self._current

    @property
    def history(self) -> tuple[dict[str, Any], ...]:
        return tuple(self._history)

    def snapshot(self) -> dict[str, Any]:
        return {
            "current": self._current.value,
            "transitions": list(self._history),
        }

    @classmethod
    def from_snapshot(cls, payload: dict[str, Any]) -> "PilotStateMachine":
        machine = cls(initial=PilotPhase(payload["current"]))
        machine._history = list(payload.get("transitions") or [])
        return machine

    def advance(
        self,
        target: PilotPhase,
        *,
        approval: bool = False,
        p3_completed: bool = False,
        reason: str = "",
    ) -> PilotPhase:
        self._validate_active()
        order = [
            PilotPhase.P0_ARCHITECTURE_READY,
            PilotPhase.P1_PAPER,
            PilotPhase.P2_DEMO,
            PilotPhase.P3_MAINNET_50,
            PilotPhase.P4_MAINNET_200,
        ]
        if self._current not in order or target not in order:
            raise PilotStateError(
                f"illegal transition {self._current.value} -> {target.value}"
            )
        if order.index(target) != order.index(self._current) + 1:
            raise PilotStateError(
                f"skip not allowed: {self._current.value} -> {target.value}"
            )
        if target in _REQUIRE_APPROVAL:
            if not approval:
                raise PilotStateError(
                    f"{target.value} requires explicit human approval"
                )
        if target == PilotPhase.P4_MAINNET_200 and not p3_completed:
            raise PilotStateError(
                "P4 requires p3_completed=True (independent human review)"
            )
        self._record(target, approval=approval, reason=reason)
        self._current = target
        return self._current

    def halt(self, reason: str) -> PilotPhase:
        if not reason:
            raise PilotStateError("halt requires a reason")
        self._record(PilotPhase.HALTED, approval=False, reason=reason)
        self._current = PilotPhase.HALTED
        return self._current

    def stop(self, reason: str) -> PilotPhase:
        if not reason:
            raise PilotStateError("stop requires a reason")
        self._record(PilotPhase.STOPPED, approval=False, reason=reason)
        self._current = PilotPhase.STOPPED
        return self._current

    def can_enter_real_orders(self) -> bool:
        return self._current in {
            PilotPhase.P2_DEMO,
            PilotPhase.P3_MAINNET_50,
            PilotPhase.P4_MAINNET_200,
        }

    def _validate_active(self) -> None:
        if self._current in {PilotPhase.HALTED, PilotPhase.STOPPED}:
            raise PilotStateError(
                f"pilot is terminal ({self._current.value}); no further transitions"
            )

    def _record(self, target: PilotPhase, *, approval: bool, reason: str) -> None:
        self._history.append(
            {
                "from": self._current.value,
                "to": target.value,
                "approval": bool(approval),
                "reason": reason or "",
                "ts": datetime.now(timezone.utc).isoformat(),
            }
        )


class PilotStateStore:
    """JSON persistence; transitions array is append-only (never truncated)."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        if not self._path.exists():
            self.save(PilotStateMachine())

    def load(self) -> dict[str, Any]:
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:  # pragma: no cover
            raise PilotStateError(f"pilot state unreadable: {exc}") from exc

    def save(self, machine: PilotStateMachine) -> None:
        existing: list[dict[str, Any]] = []
        if self._path.exists():
            try:
                existing = list(self.load().get("transitions") or [])
            except PilotStateError:
                raise
        fresh = list(machine.history)
        if len(fresh) < len(existing):
            raise PilotStateError(
                "pilot state history shrink attempt rejected (append-only)"
            )
        if fresh[: len(existing)] == existing:
            # Machine carried the persisted history forward.
            transitions = fresh
        else:
            # Machine was constructed fresh; append new transitions, avoiding
            # duplicating the last persisted entry when it is replayed.
            tail = fresh
            while tail and existing and tail[0] == existing[-1]:
                tail = tail[1:]
            transitions = existing + tail
        payload = {
            "current": machine.current.value,
            "transitions": transitions,
        }
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp.replace(self._path)
