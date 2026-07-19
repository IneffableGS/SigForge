"""Outcome helpers — Application/Control plane publish (PEW-1).

Pipeline/OMS must never call ensure_outcome_published.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer7_evolution.schema import TradeOutcome


class EnsureOutcomeStatus(str, Enum):
    PUBLISHED = "published"
    ALREADY_PUBLISHED = "already_published"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class EnsureOutcomeResult:
    status: EnsureOutcomeStatus


class _BusLike(Protocol):
    async def publish(self, event: Any) -> None: ...


class _LedgerLike(Protocol):
    def get_chain(self, correlation_id: str) -> list[dict]: ...


class _StoreLike(Protocol):
    async def read(self, query: Any) -> list[Any]: ...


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


def _outcome_payload(
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
) -> dict[str, Any]:
    """Bus payload: TradeOutcome fields + correlation/intent/order ids for PEW-1 idempotency."""
    payload = build_outcome(trace_id, intent, order, regime=regime).model_dump(mode="json")
    payload["correlation_id"] = trace_id
    payload["intent_id"] = intent.intent_id
    if order.order_id is not None:
        payload["order_id"] = order.order_id
    return payload


def _ledger_has_outcome(
    ledger: _LedgerLike,
    correlation_id: str,
    order_id: str,
) -> bool:
    for row in ledger.get_chain(correlation_id):
        if row.get("stage") != "OUTCOME":
            continue
        payload = row.get("payload") or {}
        if payload.get("order_id") == order_id:
            return True
    return False


async def _store_has_outcome(
    store: _StoreLike,
    correlation_id: str,
    order_id: str,
) -> bool:
    from sigforge.persistence.event_store import EventQuery

    rows = await store.read(
        EventQuery(
            correlation_id=correlation_id,
            event_types=("outcome", "outcome_recorded"),
        )
    )
    for row in rows:
        if (row.payload or {}).get("order_id") == order_id:
            return True
    return False


async def ensure_outcome_published(
    bus: _BusLike,
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    event_envelope_v2: bool = False,
    decision_ledger: _LedgerLike | None = None,
    event_store: _StoreLike | None = None,
    source: str = "layer5_execution.outcome",
) -> EnsureOutcomeResult:
    """Publish OUTCOME once per (correlation_id, order_id) when ledger/store given."""
    if not order.success:
        return EnsureOutcomeResult(status=EnsureOutcomeStatus.SKIPPED)

    order_id = order.order_id
    if order_id and (decision_ledger is not None or event_store is not None):
        if decision_ledger is not None and _ledger_has_outcome(
            decision_ledger, trace_id, order_id
        ):
            return EnsureOutcomeResult(status=EnsureOutcomeStatus.ALREADY_PUBLISHED)
        if event_store is not None and await _store_has_outcome(
            event_store, trace_id, order_id
        ):
            return EnsureOutcomeResult(status=EnsureOutcomeStatus.ALREADY_PUBLISHED)

    payload = _outcome_payload(trace_id, intent, order, regime=regime)
    await bus.publish(
        Event(
            event_type=EventType.OUTCOME,
            trace_id=trace_id,
            source=source,
            payload=payload,
        )
    )
    if event_envelope_v2:
        await bus.publish(
            Event(
                event_type=EventType.OUTCOME_RECORDED,
                trace_id=trace_id,
                source=source,
                payload=payload,
            )
        )
    return EnsureOutcomeResult(status=EnsureOutcomeStatus.PUBLISHED)


async def publish_outcome(
    bus,
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    event_envelope_v2: bool = False,
) -> None:
    """Legacy wrapper — delegates to ensure without idempotency sources."""
    await ensure_outcome_published(
        bus,
        trace_id,
        intent,
        order,
        regime=regime,
        event_envelope_v2=event_envelope_v2,
    )
