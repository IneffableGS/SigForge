from __future__ import annotations

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer7_evolution.schema import TradeOutcome


def intent_side(intent: TradeIntent) -> str:
    if intent.intent_type in (IntentType.OPEN_SHORT,):
        return "short"
    return "long"


def build_outcome(
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
) -> TradeOutcome:
    return TradeOutcome(
        trace_id=trace_id,
        symbol=intent.symbol,
        success=order.success,
        side=intent_side(intent),
        pnl_pct=0.0,
        agent_votes=intent.agent_votes,
        regime=regime,
        message=order.message,
    )


async def publish_outcome(
    bus,
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    event_envelope_v2: bool = False,
) -> None:
    outcome = build_outcome(trace_id, intent, order, regime=regime)
    payload = outcome.model_dump(mode="json")
    await bus.publish(
        Event(
            event_type=EventType.OUTCOME,
            trace_id=trace_id,
            source="layer5_execution.outcome",
            payload=payload,
        )
    )
    if event_envelope_v2:
        # Dual-publish past-tense spine type; legacy OUTCOME subscribers keep working.
        await bus.publish(
            Event(
                event_type=EventType.OUTCOME_RECORDED,
                trace_id=trace_id,
                source="layer5_execution.outcome",
                payload=payload,
            )
        )
