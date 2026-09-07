"""Experiment 0 live/paper driver - HITL-gated, single execution spine.

Mirrors the sanctioned PilotHarness pattern (propose -> PendingApproval ->
Human confirm) but is driven by the frozen EXPERIMENTAL strategy decision,
never by a human signal. Live mode requires consent + passed preflight.
"""

from __future__ import annotations

from typing import Any

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.lifecycle import ExperimentLifecycle
from sigforge.experiments.preflight import (
    LivePreflightResult,
    run_experiment_preflight,
)
from sigforge.experiments.store import ExperimentalStore


class ExperimentLiveGuard(RuntimeError):
    """Experiment execution blocked (fail-closed)."""


class ExperimentLiveDriver:
    def __init__(
        self,
        runtime: Any,
        definition: ExperimentalStrategyDefinition,
        store: ExperimentalStore,
        *,
        mode: str = "paper",
        consent: bool = False,
        lifecycle: ExperimentLifecycle | None = None,
    ) -> None:
        self._runtime = runtime
        self._definition = definition
        self._store = store
        self._mode = mode.strip().lower()
        self._consent = bool(consent)
        self.lifecycle = lifecycle or ExperimentLifecycle(store, definition)
        pipeline = getattr(runtime, "pipeline", None)
        self._controller = ExitController(
            oms=getattr(pipeline, "oms", None) if pipeline is not None else None
        )
        self._preflight: LivePreflightResult | None = None
        self._last_intent: TradeIntent | None = None

    def run_preflight(self, **kwargs: Any) -> LivePreflightResult:
        self._preflight = run_experiment_preflight(
            self._runtime,
            self._definition,
            mode=self._mode,
            **kwargs,
        )
        return self._preflight

    def _guard_live(self) -> None:
        if self._mode != "live":
            return
        if not self._consent:
            raise ExperimentLiveGuard("live consent required")
        if self._preflight is None or not self._preflight.passed:
            raise ExperimentLiveGuard("live preflight not passed")

    def propose(self, decision: ExperimentalStrategyDecision) -> Any:
        self._guard_live()
        if self.lifecycle.mark_signal(decision):
            raise ExperimentLiveGuard("signal rejected by lifecycle")
        intent, reasons = self.lifecycle.prepare_intent(decision)
        if intent is None or reasons:
            raise ExperimentLiveGuard(
                "intent rejected: " + "; ".join(reasons)
            )
        self._last_intent = intent
        pipeline = getattr(self._runtime, "pipeline", None)
        if pipeline is None:
            raise ExperimentLiveGuard("runtime pipeline missing")
        proposal = pipeline.propose(intent)
        if (
            intent.intent_type in {IntentType.OPEN_LONG, IntentType.OPEN_SHORT}
            and proposal.risk_passed
            and proposal.approval is None
        ):
            raise ExperimentLiveGuard(
                "OPEN intent requires PendingApproval (HITL)"
            )
        return proposal

    def confirm(self, approval_id: str) -> OrderResult:
        self._guard_live()
        pipeline = getattr(self._runtime, "pipeline", None)
        if pipeline is None:
            raise ExperimentLiveGuard("runtime pipeline missing")
        order = pipeline.confirm_and_execute(approval_id)
        if (
            order.success
            and order.fill_price is not None
            and order.amount is not None
            and self._last_intent is not None
            and self._last_intent.intent_type
            in {IntentType.OPEN_LONG, IntentType.OPEN_SHORT}
        ):
            side = (
                "long"
                if self._last_intent.intent_type == IntentType.OPEN_LONG
                else "short"
            )
            position_id = order.position_id or f"exp-{self._definition.experiment_id}"
            ok, msg = self._controller.register_open_from_fill(
                position_id=position_id,
                symbol=self._last_intent.symbol,
                side=side,
                intent=self._last_intent,
                order_result=order,
            )
            if not ok:
                raise ExperimentLiveGuard(
                    f"entry registration failed: {msg}"
                )
            self.lifecycle.on_entry_fill(order)
        return order
