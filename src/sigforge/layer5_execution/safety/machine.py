"""Safety State Machine — transitions, query, audit, context apply."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sigforge.layer5_execution.safety.state import (
    IllegalTransitionError,
    SafetyAuditEvent,
    SafetySnapshot,
    SafetyState,
    is_transition_allowed,
    make_audit_event,
    _AUDIT_CAP,
)
from sigforge.layer5_execution.safety.store import (
    hydrate_snapshot_for_runtime,
    load_safety_snapshot,
    save_safety_snapshot,
)

if TYPE_CHECKING:
    from sigforge.contracts.trading_context import TradingContext
    from sigforge.persistence.repository import Repository


class SafetyStateMachine:
    """Durable Safety Control Plane state machine.

    Source of truth is the persisted snapshot — not process memory alone.
    """

    def __init__(self, repository: Repository) -> None:
        self._repository = repository
        loaded = load_safety_snapshot(repository)
        if loaded is None:
            self._snapshot = SafetySnapshot(
                state=SafetyState.NORMAL,
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
            save_safety_snapshot(repository, self._snapshot)
        else:
            before = loaded.state
            self._snapshot = hydrate_snapshot_for_runtime(loaded)
            if self._snapshot.fail_closed_on_load and before != self._snapshot.state:
                ev = make_audit_event(
                    old_state=before,
                    new_state=self._snapshot.state,
                    reason="restart_fail_closed",
                    source="safety_hydrate",
                    result="ok",
                )
                self._append_audit(ev)
                self._snapshot.updated_at = ev.timestamp
                save_safety_snapshot(repository, self._snapshot)

    @property
    def state(self) -> SafetyState:
        return self._snapshot.state

    @property
    def snapshot(self) -> SafetySnapshot:
        return self._snapshot

    @property
    def opens_allowed(self) -> bool:
        return self._snapshot.opens_allowed

    def list_audit_events(self) -> list[SafetyAuditEvent]:
        return list(self._snapshot.audit_log)

    def transition(
        self,
        new_state: SafetyState,
        *,
        reason: str,
        source: str,
    ) -> SafetyAuditEvent:
        old = self._snapshot.state
        if not is_transition_allowed(old, new_state):
            rejected = make_audit_event(
                old_state=old,
                new_state=new_state,
                reason=reason,
                source=source,
                result="rejected",
            )
            self._append_audit(rejected)
            self._snapshot.updated_at = rejected.timestamp
            save_safety_snapshot(self._repository, self._snapshot)
            raise IllegalTransitionError(
                f"illegal safety transition {old.value} → {new_state.value}"
            )

        ok = make_audit_event(
            old_state=old,
            new_state=new_state,
            reason=reason,
            source=source,
            result="ok",
        )
        self._snapshot.state = new_state
        self._snapshot.last_reason = reason
        self._snapshot.last_source = source
        self._snapshot.updated_at = ok.timestamp
        self._snapshot.fail_closed_on_load = False

        if new_state == SafetyState.NORMAL:
            self._snapshot.kill_switch = False
            self._snapshot.flatten_active = False
            self._snapshot.flatten_campaign_id = None
        elif new_state == SafetyState.REDUCING:
            self._snapshot.kill_switch = True
            self._snapshot.flatten_active = True
        elif new_state in (
            SafetyState.HALTED,
            SafetyState.RECOVERY,
            SafetyState.EMERGENCY,
        ):
            self._snapshot.kill_switch = True
            if new_state != SafetyState.REDUCING:
                self._snapshot.flatten_active = False
            if new_state == SafetyState.EMERGENCY:
                self._snapshot.promotion_locked = True
            if new_state == SafetyState.HALTED:
                self._snapshot.promotion_locked = True

        self._append_audit(ok)
        save_safety_snapshot(self._repository, self._snapshot)
        return ok

    def apply_to_context(self, context: TradingContext) -> None:
        """Project Safety state onto TradingContext for RiskGuard / ModeRuntime."""
        context.kill_switch = self._snapshot.effective_kill_switch()
        context.trading_state = self._snapshot.to_trading_state()
        if self._snapshot.promotion_locked:
            context.promotion_locked = True
        if self._snapshot.last_reason:
            context.emergency_reason = self._snapshot.last_reason

    def _append_audit(self, event: SafetyAuditEvent) -> None:
        self._snapshot.audit_log.append(event)
        if len(self._snapshot.audit_log) > _AUDIT_CAP:
            self._snapshot.audit_log = self._snapshot.audit_log[-_AUDIT_CAP:]
