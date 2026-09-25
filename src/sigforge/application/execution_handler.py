from __future__ import annotations

from sigforge.contracts.intent import TradeIntent
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer5_execution.pipeline import ExecutionPipeline, ProposalResult
from sigforge.application.outcome import ensure_outcome_published
from sigforge.application.production_execution_authority import (
    ProductionExecutionAuthority,
    build_production_execution_authority,
)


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
        if (
            self._bus
            and self.last_proposal.auto_result
            and self.last_proposal.auto_result.success
        ):
            pew = self._production_event_wiring_v1
            await ensure_outcome_published(
                self._bus,
                event.trace_id,
                intent,
                self.last_proposal.auto_result,
                event_envelope_v2=self._event_envelope_v2,
                decision_ledger=self._decision_ledger if pew else None,
                event_store=self._event_store if pew else None,
            )

    def register(self, bus) -> None:
        self._bus = bus
        bus.subscribe(EventType.TRADE_INTENT, self.handle)
