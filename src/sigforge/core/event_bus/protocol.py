from __future__ import annotations

from typing import Awaitable, Callable, Protocol, runtime_checkable

from sigforge.core.events.base import Event

EventHandler = Callable[[Event], Awaitable[None]]


@runtime_checkable
class EventBus(Protocol):
    async def publish(self, event: Event) -> None: ...

    def subscribe(self, event_type: str, handler: EventHandler) -> None: ...

    async def replay(self, trace_id: str) -> list[Event]: ...
