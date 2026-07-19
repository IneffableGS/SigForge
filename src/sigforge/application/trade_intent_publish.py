"""PEW-0: single entry for TRADE_INTENT bus publish (Application/Control plane).

Pipeline must never call this — Intent production stays outside ExecutionPipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol


class EnsureTradeIntentStatus(str, Enum):
    PUBLISHED = "published"
    ALREADY_PUBLISHED = "already_published"


@dataclass(frozen=True, slots=True)
class EnsureTradeIntentResult:
    status: EnsureTradeIntentStatus


class _BusLike(Protocol):
    async def publish(self, event: Any) -> None: ...


class _LedgerLike(Protocol):
    def has_stage(self, correlation_id: str, stage: str) -> bool: ...


class _StoreLike(Protocol):
    async def read(self, query: Any) -> list[Any]: ...


async def ensure_trade_intent_published(
    bus: _BusLike,
    intent: Any,
    *,
    trace_id: str,
    event_envelope_v2: bool = False,
    decision_ledger: _LedgerLike | None = None,
    event_store: _StoreLike | None = None,
    source: str = "layer4_decision.supervisor",
) -> EnsureTradeIntentResult:
    """Publish TRADE_INTENT once per correlation (idempotent when ledger/store given).

    Idempotency key = Event.trace_id (= ``trace_id``), matching legacy publish
    and DecisionLedgerProjector correlation mapping.
    """
    from sigforge.core.events.base import Event
    from sigforge.core.events.catalog import EventType
    from sigforge.persistence.event_store import EventQuery

    idem_key = trace_id

    if decision_ledger is not None and decision_ledger.has_stage(idem_key, "TRADE_INTENT"):
        return EnsureTradeIntentResult(status=EnsureTradeIntentStatus.ALREADY_PUBLISHED)

    if event_store is not None:
        existing = await event_store.read(
            EventQuery(
                correlation_id=idem_key,
                event_types=("trade_intent", "trade_intent_submitted"),
            )
        )
        if existing:
            return EnsureTradeIntentResult(status=EnsureTradeIntentStatus.ALREADY_PUBLISHED)

    payload = intent.model_dump(mode="json")
    await bus.publish(
        Event(
            event_type=EventType.TRADE_INTENT,
            trace_id=trace_id,
            source=source,
            payload=payload,
        )
    )
    if event_envelope_v2:
        await bus.publish(
            Event(
                event_type=EventType.TRADE_INTENT_SUBMITTED,
                trace_id=trace_id,
                source=source,
                payload=payload,
            )
        )
    return EnsureTradeIntentResult(status=EnsureTradeIntentStatus.PUBLISHED)
