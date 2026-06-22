import pytest

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.persistence.event_store import SQLiteEventStore


@pytest.fixture()
def store(tmp_path):
    return SQLiteEventStore(tmp_path / "events.db")


async def test_append_then_replay_by_trace(store):
    e1 = Event(event_type=EventType.MARKET_DATA, trace_id="trace-A", source="l1")
    e2 = Event(event_type=EventType.ORDER, trace_id="trace-A", source="l5", payload={"id": 9})
    other = Event(event_type=EventType.ALERT, trace_id="trace-B", source="x")

    await store.append(e1)
    await store.append(e2)
    await store.append(other)

    replayed = await store.by_trace("trace-A")
    assert [e.event_type for e in replayed] == ["market_data", "order"]
    assert replayed[1].payload == {"id": 9}


async def test_replay_unknown_trace_returns_empty(store):
    assert await store.by_trace("nope") == []


async def test_append_is_idempotent_on_event_id(store):
    e = Event(event_type=EventType.ORDER, trace_id="t", source="l5")
    await store.append(e)
    await store.append(e)
    assert len(await store.by_trace("t")) == 1
