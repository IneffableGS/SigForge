import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.persistence.event_store import SQLiteEventStore


async def test_subscribers_receive_matching_events():
    bus = InProcessEventBus()
    received: list[Event] = []

    async def handler(event: Event) -> None:
        received.append(event)

    bus.subscribe(EventType.ORDER, handler)
    await bus.publish(Event(event_type=EventType.ORDER, trace_id="t", source="l5"))
    await bus.publish(Event(event_type=EventType.ALERT, trace_id="t", source="x"))

    assert len(received) == 1
    assert received[0].event_type == "order"


async def test_multiple_handlers_all_invoked():
    bus = InProcessEventBus()
    calls: list[str] = []

    async def h1(_: Event) -> None:
        calls.append("h1")

    async def h2(_: Event) -> None:
        calls.append("h2")

    bus.subscribe(EventType.FORECAST, h1)
    bus.subscribe(EventType.FORECAST, h2)
    await bus.publish(Event(event_type=EventType.FORECAST, trace_id="t", source="l2"))

    assert sorted(calls) == ["h1", "h2"]


async def test_publish_persists_and_replays(tmp_path):
    store = SQLiteEventStore(tmp_path / "bus.db")
    bus = InProcessEventBus(store=store)

    await bus.publish(Event(event_type=EventType.MARKET_DATA, trace_id="tr", source="l1"))
    await bus.publish(Event(event_type=EventType.ORDER, trace_id="tr", source="l5"))

    replayed = await bus.replay("tr")
    assert [e.event_type for e in replayed] == ["market_data", "order"]


async def test_replay_without_store_returns_empty():
    bus = InProcessEventBus()
    assert await bus.replay("any") == []
