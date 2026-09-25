"""One-shot Experiment lifecycle state machine.

Instance-level experiment states are stored append-only in
ExperimentalStore. Fill truth drives ENTERED/EXITED; exits are dispatched
through the existing ExitController (single exit authority).
"""

from __future__ import annotations

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.experiments.contracts import (
    ExperimentalDecisionLike,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.guard import guard_experimental_intent
from sigforge.experiments.intent import build_experimental_trade_intent
from sigforge.experiments.sizing import VenueAlignedSizing
from sigforge.experiments.store import ExperimentalStore

EXPERIMENT_NOT_STARTED = "EXPERIMENT_NOT_STARTED"
SIGNAL_DETECTED = "SIGNAL_DETECTED"
ENTRY_PENDING = "ENTRY_PENDING"
ENTERED = "ENTERED"
EXIT_PENDING = "EXIT_PENDING"
EXITED = "EXITED"
RECONCILIATION = "RECONCILIATION"
OUTCOME = "OUTCOME"
EVALUATION_LEDGER = "EVALUATION_LEDGER"
EXPERIMENT_COMPLETED = "EXPERIMENT_COMPLETED"
RECONCILIATION_FAILURE = "EXPERIMENT_COMPLETED_WITH_RECONCILIATION_FAILURE"


class ExperimentLifecycle:
    def __init__(
        self,
        store: ExperimentalStore,
        definition: ExperimentalStrategyDefinition,
    ) -> None:
        self._store = store
        self._definition = definition

    @property
    def status(self) -> str:
        return (
            self._store.current_status(self._definition.experiment_id)
            or EXPERIMENT_NOT_STARTED
        )

    def _is_terminal(self) -> bool:
        return self.status in (
            EXPERIMENT_COMPLETED,
            RECONCILIATION_FAILURE,
        )

    def mark_signal(self, decision: ExperimentalDecisionLike) -> list[str]:
        """Record one signal; duplicates and terminal states fail closed."""
        reasons: list[str] = []
        if decision.experiment_id != self._definition.experiment_id:
            reasons.append("decision experiment_id mismatch")
        if self._is_terminal():
            reasons.append("experiment already completed")
        elif self.status not in (EXPERIMENT_NOT_STARTED, SIGNAL_DETECTED):
            reasons.append(f"signal not allowed in state {self.status}")
        if self._store.is_signal_consumed(
            self._definition.experiment_id, decision.signal_identity
        ):
            reasons.append("signal already consumed")
        if reasons:
            return reasons
        self._store.consume_signal(
            self._definition.experiment_id, decision.signal_identity
        )
        self._store.set_status(self._definition.experiment_id, SIGNAL_DETECTED)
        return []

    def prepare_intent(
        self,
        decision: ExperimentalDecisionLike,
        *,
        sizing: VenueAlignedSizing | None = None,
    ) -> tuple[TradeIntent | None, list[str]]:
        """Build one guarded EXPERIMENTAL intent; ENTRY_PENDING on success."""
        reasons: list[str] = []
        if self.status != SIGNAL_DETECTED:
            reasons.append(f"intent requires SIGNAL_DETECTED, got {self.status}")
        admission = self._store.admission_for(self._definition.experiment_id)
        intent = (
            build_experimental_trade_intent(
                decision=decision, definition=self._definition, sizing=sizing
            )
            if not reasons
            else None
        )
        if intent is not None:
            guard_reasons = guard_experimental_intent(intent, admission)
            reasons.extend(guard_reasons)
        if reasons:
            return None, reasons
        self._store.set_status(self._definition.experiment_id, ENTRY_PENDING)
        return intent, []

    def on_entry_fill(self, order: OrderResult) -> bool:
        if self.status != ENTRY_PENDING or not order.success:
            return False
        self._store.set_status(self._definition.experiment_id, ENTERED)
        return True

    def on_exit_request(self) -> bool:
        if self.status != ENTERED:
            return False
        self._store.set_status(self._definition.experiment_id, EXIT_PENDING)
        return True

    def on_exit_fill(self, order: OrderResult) -> bool:
        if self.status != EXIT_PENDING or not order.success:
            return False
        self._store.set_status(self._definition.experiment_id, EXITED)
        return True

    def complete(self) -> bool:
        if self.status not in (EXITED, EVALUATION_LEDGER):
            return False
        self._store.set_status(self._definition.experiment_id, EXPERIMENT_COMPLETED)
        return True

    def record_reconciliation(self, status: str) -> bool:
        if self.status != EXITED:
            return False
        target = RECONCILIATION if status == "PASS" else RECONCILIATION_FAILURE
        self._store.set_status(self._definition.experiment_id, target)
        return True

    def record_outcome(self) -> bool:
        if self.status != RECONCILIATION:
            return False
        self._store.set_status(self._definition.experiment_id, OUTCOME)
        return True

    def record_evaluation(self) -> bool:
        if self.status != OUTCOME:
            return False
        self._store.set_status(self._definition.experiment_id, EVALUATION_LEDGER)
        return True
