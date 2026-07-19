"""M5 cognitive event helpers — register schemas then publish (L4-d)."""

from __future__ import annotations

from typing import Any

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.core.events.schema_registry import SchemaRegistry

COGNITIVE_SCHEMA_VERSION = "1"


def register_m5_cognitive_schemas(registry: SchemaRegistry) -> None:
    """Register AI cognitive event types before publish (M2 Schema Registry)."""
    for event_type in (
        EventType.AI_L3_CANDIDATE.value,
        EventType.AI_SUPERVISOR_RESULT.value,
    ):
        try:
            registry.get(event_type, COGNITIVE_SCHEMA_VERSION)
        except KeyError:
            registry.register(
                event_type,
                kind="event",
                version=COGNITIVE_SCHEMA_VERSION,
                compatibility="backward",
            )


def build_l3_candidate_event(
    *,
    correlation_id: str,
    symbol: str,
    action: str,
    governance_level: int,
) -> Event:
    return Event(
        event_type=EventType.AI_L3_CANDIDATE,
        trace_id=correlation_id,
        source="layer4_decision.runtime",
        payload={
            "symbol": symbol,
            "action": action,
            "governance_level": governance_level,
            "schema_version": COGNITIVE_SCHEMA_VERSION,
            "is_trade_intent": False,
        },
    )


def build_supervisor_result_event(
    *,
    correlation_id: str,
    symbol: str,
    accepted: bool,
    errors: list[str],
    intent_id: str | None = None,
) -> Event:
    return Event(
        event_type=EventType.AI_SUPERVISOR_RESULT,
        trace_id=correlation_id,
        source="layer4_decision.supervisor",
        payload={
            "symbol": symbol,
            "accepted": accepted,
            "errors": list(errors),
            "intent_id": intent_id,
            "schema_version": COGNITIVE_SCHEMA_VERSION,
        },
    )


async def publish_cognitive(
    bus: Any | None,
    event: Event,
    *,
    registry: SchemaRegistry | None = None,
) -> None:
    if bus is None:
        return
    if registry is not None:
        register_m5_cognitive_schemas(registry)
        check = registry.validate_event(
            type(
                "Env",
                (),
                {
                    "event_type": str(event.event_type),
                    "schema_version": COGNITIVE_SCHEMA_VERSION,
                },
            )()
        )
        if not check.ok:
            raise RuntimeError(f"cognitive event not registered: {check.message}")
    await bus.publish(event)
