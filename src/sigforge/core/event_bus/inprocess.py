from __future__ import annotations

from collections import defaultdict

from sigforge.core.event_bus.compat import to_envelope, to_legacy
from sigforge.core.event_bus.protocol import EventHandler
from sigforge.core.events.base import Event
from sigforge.core.events.envelope import EventEnvelope
from sigforge.core.events.schema_registry import SchemaRegistry, SchemaValidationError


class _EventStoreLike:
    async def append(self, event: Event | EventEnvelope) -> None: ...

    async def by_trace(self, trace_id: str) -> list[Event]: ...


class InProcessEventBus:
    """Single-process async EventBus. Optional store enables replay/audit."""

    def __init__(
        self,
        store: _EventStoreLike | None = None,
        registry: SchemaRegistry | None = None,
        *,
        strict_registry: bool = False,
    ) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)
        self._store = store
        self._registry = registry
        self._strict_registry = strict_registry

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        self._handlers[str(event_type)].append(handler)

    async def publish(self, event: Event | EventEnvelope) -> None:
        envelope = to_envelope(event)
        if self._strict_registry and self._registry is not None:
            result = self._registry.validate_event(envelope)
            if not result.ok:
                raise SchemaValidationError(result.message or "schema validation failed")
        if self._store is not None:
            await self._store.append(envelope)
        legacy = to_legacy(envelope)
        for handler in list(self._handlers.get(str(envelope.event_type), [])):
            await handler(legacy)

    async def replay(self, trace_id: str) -> list[Event]:
        if self._store is None:
            return []
        return await self._store.by_trace(trace_id)
