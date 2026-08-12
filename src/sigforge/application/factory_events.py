"""SigForge app assembly ? event bus / ledger wiring (D020 behavior-neutral split)."""

from __future__ import annotations

from sigforge.core.config.settings import SigForgeSettings
from sigforge.core.event_bus.compat import to_envelope
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.core.events.command_bus import InProcessCommandBus
from sigforge.core.events.schema_registry import SchemaRegistry
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.event_store import SQLiteEventStore

_SPINE_REGISTRY_TYPES = (
    EventType.TRADE_INTENT,
    EventType.TRADE_INTENT_SUBMITTED,
    EventType.OUTCOME,
    EventType.OUTCOME_RECORDED,
    EventType.PREDICTION_PUBLISHED,
    EventType.FORECAST,
)


def _build_event_bus(
    event_store: SQLiteEventStore,
    settings: SigForgeSettings,
) -> InProcessEventBus:
    registry: SchemaRegistry | None = None
    strict = settings.event.schema_registry_strict
    if strict:
        registry = SchemaRegistry()
        for event_type in _SPINE_REGISTRY_TYPES:
            for version in ("v1", "legacy"):
                registry.register(
                    str(event_type),
                    kind="event",
                    version=version,
                    compatibility="backward",
                )
    return InProcessEventBus(
        store=event_store,
        registry=registry,
        strict_registry=strict,
    )


def _wire_ledger_projector(
    bus: InProcessEventBus,
    ledger: DecisionLedger,
    settings: SigForgeSettings,
) -> DecisionLedgerProjector | None:
    if not settings.event.ledger_projector_v1:
        return None
    projector = DecisionLedgerProjector(ledger)

    async def _on_event(event) -> None:
        await projector.project(to_envelope(event))

    for event_type in projector.interested_types:
        bus.subscribe(event_type, _on_event)
    return projector


def _maybe_command_bus(
    settings: SigForgeSettings,
    bus: InProcessEventBus,
) -> InProcessCommandBus | None:
    if not settings.event.command_bus_v1:
        return None
    registry = SchemaRegistry() if settings.event.schema_registry_strict else None
    return InProcessCommandBus(registry=registry, event_bus=bus)
