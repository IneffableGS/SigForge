import sqlite3

import pytest

from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.event_store import EventQuery, SQLiteEventStore


@pytest.mark.asyncio
async def test_append_assigns_sequence_per_aggregate(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    e1 = EventEnvelope(
        event_type="order_accepted",
        correlation_id="c",
        producer="oms",
        schema_version="v1",
        aggregate_type="Order",
        aggregate_id="o1",
        payload={},
    )
    await store.append(e1)
    e2 = e1.model_copy(update={"event_id": "x2"})  # 新 id
    await store.append(e2)
    assert (await store.last_sequence("Order", "o1")) == 2


@pytest.mark.asyncio
async def test_by_trace_reads_correlation_alias(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    await store.append(
        EventEnvelope(
            event_type="market_data",
            correlation_id="tr",
            producer="l1",
            schema_version="v1",
            payload={},
        )
    )
    rows = await store.by_trace("tr")
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_read_by_correlation_returns_envelopes(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    first = EventEnvelope(
        event_id="e1",
        event_type="order_accepted",
        correlation_id="corr-1",
        producer="oms",
        schema_version="v1",
        payload={"index": 1},
    )
    second = first.model_copy(
        update={
            "event_id": "e2",
            "event_type": "order_routed",
            "payload": {"index": 2},
        }
    )
    await store.append(first)
    await store.append(second)

    rows = await store.read(EventQuery(correlation_id="corr-1"))

    assert [row.event_id for row in rows] == ["e1", "e2"]
    assert all(isinstance(row, EventEnvelope) for row in rows)


@pytest.mark.asyncio
async def test_read_accepts_trace_id_alias(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    await store.append(
        EventEnvelope(
            event_id="e1",
            event_type="order_accepted",
            correlation_id="trace-1",
            producer="oms",
            schema_version="v1",
            payload={},
        )
    )

    rows = await store.read(EventQuery(trace_id="trace-1"))

    assert [row.event_id for row in rows] == ["e1"]


@pytest.mark.asyncio
async def test_read_by_aggregate_returns_sequence_order(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    first = EventEnvelope(
        event_id="e1",
        event_type="order_accepted",
        correlation_id="corr-1",
        producer="oms",
        schema_version="v1",
        aggregate_type="Order",
        aggregate_id="o1",
        payload={},
    )
    await store.append(first)
    await store.append(first.model_copy(update={"event_id": "e2"}))

    rows = await store.read(EventQuery(aggregate_type="Order", aggregate_id="o1"))

    assert [row.sequence for row in rows] == [1, 2]
    assert [row.event_id for row in rows] == ["e1", "e2"]


@pytest.mark.asyncio
async def test_read_filters_after_sequence(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    first = EventEnvelope(
        event_id="e1",
        event_type="order_accepted",
        correlation_id="corr-1",
        producer="oms",
        schema_version="v1",
        aggregate_type="Order",
        aggregate_id="o1",
        payload={},
    )
    await store.append(first)
    await store.append(first.model_copy(update={"event_id": "e2"}))

    rows = await store.read(
        EventQuery(aggregate_type="Order", aggregate_id="o1", after_sequence=1)
    )

    assert [row.sequence for row in rows] == [2]


@pytest.mark.asyncio
async def test_last_sequence_returns_none_for_unknown_aggregate(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    assert await store.last_sequence("Order", "missing") is None


@pytest.mark.asyncio
async def test_append_rejects_non_next_sequence(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    event = EventEnvelope(
        event_type="order_accepted",
        correlation_id="c",
        producer="oms",
        schema_version="v1",
        aggregate_type="Order",
        aggregate_id="o1",
        sequence=2,
        payload={},
    )

    with pytest.raises(ValueError, match="sequence must be 1"):
        await store.append(event)


@pytest.mark.asyncio
async def test_existing_legacy_database_is_migrated(tmp_path):
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE event_store (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                trace_id TEXT NOT NULL,
                source TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )

    store = SQLiteEventStore(db_path)
    await store.append(
        EventEnvelope(
            event_type="order_accepted",
            correlation_id="legacy-compatible",
            producer="oms",
            schema_version="v1",
            aggregate_type="Order",
            aggregate_id="o1",
            payload={},
        )
    )

    assert len(await store.by_trace("legacy-compatible")) == 1
    assert await store.last_sequence("Order", "o1") == 1
