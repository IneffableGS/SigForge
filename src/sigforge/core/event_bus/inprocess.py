from __future__ import annotations

from collections import defaultdict

from sigforge.core.event_bus.protocol import EventHandler
from sigforge.core.events.base import Event


class _EventStoreLike:
    async def append(self, event: Event) -> None: ...

    async def by_trace(self, trace_id: str) -> list[Event]: ...


class InProcessEventBus:
    """Single-process async EventBus. Optional store enables replay/audit."""

    def __init__(self, store: _EventStoreLike | None = None) -> None:
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)
        self._store = store

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        self._handlers[str(event_type)].append(handler)

    async def publish(self, event: Event) -> None:
        if self._store is not None:
            await self._store.append(event)
        for handler in list(self._handlers.get(str(event.event_type), [])):
            await handler(event)

    async def replay(self, trace_id: str) -> list[Event]:
        if self._store is None:
            return []
        return await self._store.by_trace(trace_id)
