import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.event_store import EventQuery, SQLiteEventStore

JST = timezone(timedelta(hours=9))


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
async def test_read_time_range_filters_by_utc_not_lexicographic_iso(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    early_jst = datetime(2026, 7, 18, 9, 0, 0, tzinfo=JST)
    later_utc = datetime(2026, 7, 18, 1, 0, 0, tzinfo=timezone.utc)
    assert early_jst < later_utc
    assert early_jst.isoformat() > later_utc.isoformat()

    await store.append(
        EventEnvelope(
            event_id="early-jst",
            event_type="market_data",
            occurred_at=early_jst,
            correlation_id="corr-time",
            producer="l1",
            schema_version="v1",
            payload={"slot": "early"},
        )
    )
    await store.append(
        EventEnvelope(
            event_id="later-utc",
            event_type="market_data",
            occurred_at=later_utc,
            correlation_id="corr-time",
            producer="l1",
            schema_version="v1",
            payload={"slot": "later"},
        )
    )

    start = datetime(2026, 7, 17, 23, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 7, 18, 0, 30, 0, tzinfo=timezone.utc)
    rows = await store.read(
        EventQuery(correlation_id="corr-time", time_range=(start, end))
    )

    assert [row.event_id for row in rows] == ["early-jst"]


@pytest.mark.asyncio
async def test_read_time_range_orders_by_utc_when_offsets_differ(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    early_jst = datetime(2026, 7, 18, 9, 0, 0, tzinfo=JST)
    later_utc = datetime(2026, 7, 18, 1, 0, 0, tzinfo=timezone.utc)

    await store.append(
        EventEnvelope(
            event_id="later-utc",
            event_type="market_data",
            occurred_at=later_utc,
            correlation_id="corr-order",
            producer="l1",
            schema_version="v1",
            payload={},
        )
    )
    await store.append(
        EventEnvelope(
            event_id="early-jst",
            event_type="market_data",
            occurred_at=early_jst,
            correlation_id="corr-order",
            producer="l1",
            schema_version="v1",
            payload={},
        )
    )

    start = datetime(2026, 7, 17, 22, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 7, 18, 2, 0, 0, tzinfo=timezone.utc)
    rows = await store.read(
        EventQuery(correlation_id="corr-order", time_range=(start, end))
    )

    assert [row.event_id for row in rows] == ["early-jst", "later-utc"]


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
