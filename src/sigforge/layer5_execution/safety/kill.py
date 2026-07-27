"""Kill Switch — drives Safety State Machine to HALTED (Phase 2B-3).

Does not invent a second state store. Manual ops require confirm tokens.
Automatic callers may use ``trigger(reason, source=...)`` without confirm
(Risk Plane wiring is Phase 3 — interface only).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from sigforge.layer5_execution.safety.machine import SafetyStateMachine
from sigforge.layer5_execution.safety.state import IllegalTransitionError, SafetyState
from sigforge.layer5_execution.safety.store import save_safety_snapshot

if TYPE_CHECKING:
    from sigforge.contracts.trading_context import TradingContext
    from sigforge.persistence.repository import Repository

CONFIRM_KILL = "KILL_HALT"
CONFIRM_RESUME = "RESUME_TRADING"

_KILL_AUDIT_KEY = "kill_audit"
_AUDIT_CAP = 200

# Sources that may omit confirm (reserved auto / library hooks — not Risk Plane).
_CONFIRM_OPTIONAL_PREFIXES = ("auto:", "emergency_gate", "safety_hydrate", "library:")


class KillConfirmError(ValueError):
    """Missing or wrong confirm token for manual Kill / Resume."""


@dataclass(frozen=True, slots=True)
class KillResult:
    ok: bool
    action: str
    previous_state: str
    new_state: str
    event: dict[str, Any]
    message: str = ""


class KillSwitch:
    """Ops Kill Switch bound to durable SafetyStateMachine."""

    def __init__(self, repository: Repository) -> None:
        self._repository = repository
        self._sm = SafetyStateMachine(repository)

    @property
    def state(self) -> SafetyState:
        return self._sm.state

    @property
    def is_active(self) -> bool:
        return self._sm.state != SafetyState.NORMAL or self._sm.snapshot.effective_kill_switch()

    @property
    def machine(self) -> SafetyStateMachine:
        return self._sm

    def arm(self) -> None:
        """Mark Kill capability armed (Gate precondition)."""
        self._sm.snapshot.kill_armed = True
        save_safety_snapshot(self._repository, self._sm.snapshot)

    def status(self) -> dict[str, Any]:
        snap = self._sm.snapshot
        return {
            "state": snap.state.value,
            "kill_switch": snap.effective_kill_switch(),
            "kill_armed": snap.kill_armed,
            "opens_allowed": snap.opens_allowed,
            "promotion_locked": snap.promotion_locked,
            "last_reason": snap.last_reason,
            "last_source": snap.last_source,
        }

    def trigger(
        self,
        *,
        reason: str,
        source: str,
        operator: str = "",
        confirm: str | None = None,
    ) -> KillResult:
        """Enter HALTED. Manual sources require ``confirm=KILL_HALT``."""
        self._require_confirm_if_manual(
            source=source, confirm=confirm, expected=CONFIRM_KILL, action="kill"
        )
        previous = self._sm.state
        if previous == SafetyState.HALTED:
            event = self._make_event(
                action="kill",
                reason=reason,
                source=source,
                operator=operator,
                previous_state=previous.value,
                new_state=SafetyState.HALTED.value,
                result="ok",
            )
            self._append_audit(event)
            return KillResult(
                ok=True,
                action="kill",
                previous_state=previous.value,
                new_state=SafetyState.HALTED.value,
                event=event,
                message="already_halted",
            )

        try:
            self._path_to_halted(reason=reason, source=source)
        except IllegalTransitionError as exc:
            event = self._make_event(
                action="kill",
                reason=reason,
                source=source,
                operator=operator,
                previous_state=previous.value,
                new_state=SafetyState.HALTED.value,
                result="rejected",
            )
            self._append_audit(event)
            return KillResult(
                ok=False,
                action="kill",
                previous_state=previous.value,
                new_state=self._sm.state.value,
                event=event,
                message=str(exc),
            )

        self._sm.snapshot.promotion_locked = True
        self._sm.snapshot.kill_armed = True
        save_safety_snapshot(self._repository, self._sm.snapshot)

        event = self._make_event(
            action="kill",
            reason=reason,
            source=source,
            operator=operator,
            previous_state=previous.value,
            new_state=self._sm.state.value,
            result="ok",
        )
        self._append_audit(event)
        return KillResult(
            ok=True,
            action="kill",
            previous_state=previous.value,
            new_state=self._sm.state.value,
            event=event,
            message="halted",
        )

    def resume(
        self,
        *,
        confirm: str,
        operator: str = "",
        reason: str = "ops_resume",
    ) -> KillResult:
        """Explicit resume only. Never called automatically.

        Requires ``confirm=RESUME_TRADING`` and Execution Truth Verified.
        Path: HALTED/EMERGENCY → RECOVERY → NORMAL.
        """
        if (confirm or "").strip() != CONFIRM_RESUME:
            raise KillConfirmError(
                f"resume requires confirm={CONFIRM_RESUME!r}"
            )

        previous = self._sm.state
        truth = self._repository.load_execution_truth_state()
        if truth is None or truth.get("truth_verified") is not True:
            event = self._make_event(
                action="resume",
                reason=reason,
                source="cli",
                operator=operator,
                previous_state=previous.value,
                new_state=previous.value,
                result="rejected",
            )
            self._append_audit(event)
            return KillResult(
                ok=False,
                action="resume",
                previous_state=previous.value,
                new_state=previous.value,
                event=event,
                message="truth_not_verified",
            )

        if previous == SafetyState.NORMAL:
            event = self._make_event(
                action="resume",
                reason=reason,
                source="cli",
                operator=operator,
                previous_state=previous.value,
                new_state=previous.value,
                result="ok",
            )
            self._append_audit(event)
            return KillResult(
                ok=True,
                action="resume",
                previous_state=previous.value,
                new_state=previous.value,
                event=event,
                message="already_normal",
            )

        try:
            if previous == SafetyState.REDUCING:
                self._sm.transition(
                    SafetyState.HALTED, reason="resume_abort_reducing", source="kill_resume"
                )
            if self._sm.state in (SafetyState.HALTED, SafetyState.EMERGENCY):
                self._sm.transition(
                    SafetyState.RECOVERY, reason=reason, source="kill_resume"
                )
            if self._sm.state == SafetyState.RECOVERY:
                self._sm.transition(
                    SafetyState.NORMAL, reason=reason, source="kill_resume"
                )
        except IllegalTransitionError as exc:
            event = self._make_event(
                action="resume",
                reason=reason,
                source="cli",
                operator=operator,
                previous_state=previous.value,
                new_state=self._sm.state.value,
                result="rejected",
            )
            self._append_audit(event)
            return KillResult(
                ok=False,
                action="resume",
                previous_state=previous.value,
                new_state=self._sm.state.value,
                event=event,
                message=str(exc),
            )

        event = self._make_event(
            action="resume",
            reason=reason,
            source="cli",
            operator=operator,
            previous_state=previous.value,
            new_state=self._sm.state.value,
            result="ok",
        )
        self._append_audit(event)
        return KillResult(
            ok=True,
            action="resume",
            previous_state=previous.value,
            new_state=self._sm.state.value,
            event=event,
            message="resumed",
        )

    def apply_to_context(self, context: TradingContext) -> None:
        self._sm.apply_to_context(context)

    def list_kill_audits(self) -> list[dict[str, Any]]:
        raw = self._repository.get_state(_KILL_AUDIT_KEY, "")
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        return data if isinstance(data, list) else []

    def _path_to_halted(self, *, reason: str, source: str) -> None:
        state = self._sm.state
        if state == SafetyState.HALTED:
            return
        if state == SafetyState.NORMAL:
            self._sm.transition(SafetyState.HALTED, reason=reason, source=source)
            return
        if state == SafetyState.REDUCING:
            self._sm.transition(SafetyState.HALTED, reason=reason, source=source)
            return
        if state == SafetyState.RECOVERY:
            self._sm.transition(SafetyState.HALTED, reason=reason, source=source)
            return
        if state == SafetyState.EMERGENCY:
            self._sm.transition(SafetyState.HALTED, reason=reason, source=source)
            return
        raise IllegalTransitionError(f"cannot kill from {state.value}")

    def _require_confirm_if_manual(
        self,
        *,
        source: str,
        confirm: str | None,
        expected: str,
        action: str,
    ) -> None:
        src = (source or "").strip()
        if any(src.startswith(p) for p in _CONFIRM_OPTIONAL_PREFIXES):
            return
        if (confirm or "").strip() != expected:
            raise KillConfirmError(
                f"{action} requires confirm={expected!r} for source={src!r}"
            )

    @staticmethod
    def _make_event(
        *,
        action: str,
        reason: str,
        source: str,
        operator: str,
        previous_state: str,
        new_state: str,
        result: str,
    ) -> dict[str, Any]:
        return {
            "event_id": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": action,
            "reason": reason,
            "source": source,
            "previous_state": previous_state,
            "new_state": new_state,
            "operator": operator,
            "result": result,
        }

    def _append_audit(self, event: dict[str, Any]) -> None:
        events = self.list_kill_audits()
        events.append(event)
        if len(events) > _AUDIT_CAP:
            events = events[-_AUDIT_CAP:]
        self._repository.set_state(_KILL_AUDIT_KEY, json.dumps(events))
