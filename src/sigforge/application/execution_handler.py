from __future__ import annotations

import logging
from types import SimpleNamespace

from sigforge.contracts.intent import TradeIntent
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer5_execution.pipeline import ExecutionPipeline, ProposalResult
from sigforge.application.outcome import ensure_outcome_published
from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.application.production_execution_authority import (
    ProductionExecutionAuthority,
    build_production_execution_authority,
)

logger = logging.getLogger(__name__)


class ExecutionIntentHandler:
    """L5 subscriber — executes TradeIntentEvent via hard-coded risk + approval routing."""

    def __init__(
        self,
        pipeline: ExecutionPipeline,
        bus=None,
        *,
        event_envelope_v2: bool = False,
        production_event_wiring_v1: bool = False,
        decision_ledger=None,
        event_store=None,
        production_canonical_gate=None,
        execution_authority: ProductionExecutionAuthority | None = None,
        evaluation_ledger=None,
        data_dir=None,
    ) -> None:
        self._pipeline = pipeline
        self._execution_authority = execution_authority or build_production_execution_authority(
            pipeline,
            mode=getattr(pipeline, "mode", None),
            canonical_gate=production_canonical_gate,
        )
        self._bus = bus
        self._event_envelope_v2 = event_envelope_v2
        self._production_event_wiring_v1 = production_event_wiring_v1
        self._decision_ledger = decision_ledger
        self._event_store = event_store
        self._evaluation_ledger = evaluation_ledger
        self._data_dir = data_dir
        self.last_proposal: ProposalResult | None = None
        self.last_trace_id: str | None = None
        self.last_intent: TradeIntent | None = None

    async def handle(self, event: Event) -> None:
        if event.event_type != EventType.TRADE_INTENT:
            return
        intent = TradeIntent.model_validate(event.payload)
        self.last_trace_id = event.trace_id
        self.last_intent = intent
        self.last_proposal = self._execution_authority.propose(
            intent, trace_id=event.trace_id
        )
        auto_result = getattr(self.last_proposal, "auto_result", None)
        if self._bus and auto_result and auto_result.success:
            pew = self._production_event_wiring_v1
            await ensure_outcome_published(
                self._bus,
                event.trace_id,
                intent,
                auto_result,
                event_envelope_v2=self._event_envelope_v2,
                decision_ledger=self._decision_ledger if pew else None,
                event_store=self._event_store if pew else None,
            )
        if auto_result and auto_result.success:
            self._record_post_trade_closure(event.trace_id, intent, auto_result)

    def _record_post_trade_closure(self, trace_id: str, intent: TradeIntent, order) -> None:
        """Close the executed round trip on the canonical C08 ingress.

        The legacy seam (``trade_service``) always wrote the RECONCILIATION
        stage plus the ``strategy_outcome`` ledger row after a successful fill;
        the canonical ingress must produce the same artifacts, otherwise no
        canonical round trip can satisfy ``validate_first_strategy_round_trip``.
        Best-effort only: the writer never blocks trading on a ledger failure.
        """
        if self._decision_ledger is None and self._evaluation_ledger is None:
            return
        try:
            record_post_trade_closure(
                SimpleNamespace(
                    decision_ledger=self._decision_ledger,
                    data_dir=self._data_dir,
                ),
                correlation_id=trace_id,
                intent=intent,
                order=order,
                evaluation_ledger=self._evaluation_ledger,
            )
        except Exception:  # noqa: BLE001 - closure must never break execution
            logger.exception("post trade closure failed trace=%s", trace_id)

    def register(self, bus) -> None:
        self._bus = bus
        bus.subscribe(EventType.TRADE_INTENT, self.handle)
