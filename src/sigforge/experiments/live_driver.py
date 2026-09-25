"""Experiment 0 live/paper driver - HITL-gated, single execution spine.

Mirrors the sanctioned PilotHarness pattern (propose -> PendingApproval ->
Human confirm) but is driven by the frozen EXPERIMENTAL strategy decision,
never by a human signal. Live mode requires consent + passed preflight.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.guard import guard_experimental_exit_intent
from sigforge.experiments.intent import build_experimental_exit_intent
from sigforge.experiments.lifecycle import ENTERED, ExperimentLifecycle
from sigforge.experiments.preflight import (
    LivePreflightResult,
    run_experiment_preflight,
)
from sigforge.experiments.sizing import (
    EXPERIMENT_PRICE_DRIFT_PCT,
    VenueAlignedSizing,
    align_order_to_venue_step,
    resolve_venue_min_notional,
    resolve_venue_step,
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
        price_drift_pct: Decimal | None = None,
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
        self._price_drift_pct = (
            Decimal(str(price_drift_pct))
            if price_drift_pct is not None
            else EXPERIMENT_PRICE_DRIFT_PCT
        )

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

    def _exchange(self) -> Any | None:
        pipeline = getattr(self._runtime, "pipeline", None)
        return getattr(pipeline, "exchange", None)

    def _aligned_entry_sizing(self) -> VenueAlignedSizing | None:
        """Step-aligned entry sizing for the LIVE path (``None`` in paper/tests).

        Live entries MUST prove the declared notional cap holds after the venue
        step normalization, so a missing step / price / legal quantity fails
        closed instead of falling back to the un-aligned static value.
        """
        if self._mode != "live":
            return None
        exchange = self._exchange()
        if exchange is None:
            raise ExperimentLiveGuard("runtime exchange missing (fail closed)")
        symbol = self._definition.symbol
        step = resolve_venue_step(exchange, symbol)
        if step is None:
            raise ExperimentLiveGuard(
                "venue step size unavailable; cannot prove the notional cap "
                "(fail closed)"
            )
        try:
            reference_price = Decimal(str(exchange.fetch_ticker_price(symbol)))
        except Exception as exc:  # noqa: BLE001 - unknown price fails closed
            raise ExperimentLiveGuard(
                f"venue reference price unavailable (fail closed): {exc}"
            ) from exc
        aligned = align_order_to_venue_step(
            definition=self._definition,
            step_size=step,
            reference_price=reference_price,
            price_drift_pct=self._price_drift_pct,
            min_notional=resolve_venue_min_notional(exchange, symbol),
        )
        if aligned is None:
            raise ExperimentLiveGuard(
                "the declared notional cap is not expressible as a legal venue "
                "order at this price/step (fail closed)"
            )
        return aligned

    def propose(self, decision: ExperimentalStrategyDecision) -> Any:
        self._guard_live()
        if self.lifecycle.mark_signal(decision):
            raise ExperimentLiveGuard("signal rejected by lifecycle")
        intent, reasons = self.lifecycle.prepare_intent(
            decision, sizing=self._aligned_entry_sizing()
        )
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

    def exit(self, *, reason: str | None = None) -> Any:
        """Propose the one-shot reduce-only exit through the single seam.

        The exit is never executed here: it produces a PendingApproval that a
        human must confirm, exactly like the entry. It reuses the existing
        Pipeline (Risk / Policy / HITL / OMS) and never calls the venue.
        """
        self._guard_live()
        if self.lifecycle.status != ENTERED:
            raise ExperimentLiveGuard(
                f"exit requires ENTERED, got {self.lifecycle.status}"
            )
        intent = build_experimental_exit_intent(
            definition=self._definition,
            **({"reason": reason} if reason else {}),
        )
        admission = self._store.admission_for(self._definition.experiment_id)
        reasons = guard_experimental_exit_intent(intent, admission)
        if reasons:
            raise ExperimentLiveGuard("exit intent rejected: " + "; ".join(reasons))
        pipeline = getattr(self._runtime, "pipeline", None)
        if pipeline is None:
            raise ExperimentLiveGuard("runtime pipeline missing")
        proposal = pipeline.propose(intent)
        if not proposal.risk_passed or proposal.approval is None:
            raise ExperimentLiveGuard(
                "exit requires PendingApproval (HITL); "
                f"risk_passed={proposal.risk_passed} message={proposal.message}"
            )
        if not self.lifecycle.on_exit_request():
            raise ExperimentLiveGuard(
                "exit proposal created but lifecycle rejected the exit request"
            )
        self._last_intent = intent
        return proposal

    def _pending_intent(self, approval_id: str) -> TradeIntent | None:
        """Resolve the pending approval's intent (cross-process safe).

        A PendingApproval that cannot be resolved is NOT the same as "probably
        ours": there is no fallback to an in-memory last intent, so an unknown
        or foreign approval id fails closed before any execution.
        """
        pipeline = getattr(self._runtime, "pipeline", None)
        manager = getattr(pipeline, "approval_manager", None)
        store = getattr(manager, "store", None)
        approval = store.get_pending(approval_id) if store is not None else None
        intent = getattr(approval, "intent", None)
        return intent if isinstance(intent, TradeIntent) else None

    def _assert_own_intent(self, intent: TradeIntent | None, approval_id: str) -> None:
        """Fail closed unless the pending intent belongs to this experiment."""
        if intent is None:
            raise ExperimentLiveGuard(
                f"no resolvable intent for approval {approval_id} (fail closed)"
            )
        source = intent.strategy_source or {}
        if source.get("experiment_id") != self._definition.experiment_id:
            raise ExperimentLiveGuard(
                "approval does not belong to this experiment (fail closed)"
            )
        from sigforge.contracts.intent_source import IntentSource

        if intent.intent_source is not IntentSource.EXPERIMENTAL:
            raise ExperimentLiveGuard(
                "approval intent_source is not EXPERIMENTAL (fail closed)"
            )

    def confirm(self, approval_id: str) -> OrderResult:
        self._guard_live()
        pipeline = getattr(self._runtime, "pipeline", None)
        if pipeline is None:
            raise ExperimentLiveGuard("runtime pipeline missing")
        intent = self._pending_intent(approval_id)
        self._assert_own_intent(intent, approval_id)
        order = pipeline.confirm_and_execute(approval_id)
        if order.success and intent is not None and intent.intent_type is IntentType.CLOSE:
            if not self.lifecycle.on_exit_fill(order):
                raise ExperimentLiveGuard(
                    f"exit fill recorded but lifecycle rejected it "
                    f"(state={self.lifecycle.status})"
                )
            return order
        if (
            order.success
            and order.fill_price is not None
            and order.amount is not None
            and intent is not None
            and intent.intent_type
            in {IntentType.OPEN_LONG, IntentType.OPEN_SHORT}
        ):
            side = (
                "long"
                if intent.intent_type == IntentType.OPEN_LONG
                else "short"
            )
            position_id = order.position_id or f"exp-{self._definition.experiment_id}"
            ok, msg = self._controller.register_open_from_fill(
                position_id=position_id,
                symbol=intent.symbol,
                side=side,
                intent=intent,
                order_result=order,
            )
            if not ok:
                raise ExperimentLiveGuard(
                    f"entry registration failed: {msg}"
                )
            self.lifecycle.on_entry_fill(order)
        return order
