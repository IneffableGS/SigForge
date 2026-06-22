from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.core.observability.metrics import Metrics
from sigforge.core.observability.trace import new_trace_id
from sigforge.persistence.event_store import SQLiteEventStore


async def test_foundation_end_to_end(tmp_path):
    trace_id = new_trace_id()
    store = SQLiteEventStore(tmp_path / "e2e.db")
    bus = InProcessEventBus(store=store)
    metrics = Metrics(namespace="qf_e2e")
    seen: list[str] = []

    async def on_order(event: Event) -> None:
        seen.append(event.event_type)
        metrics.inc("orders_total", {"result": "ok"})

    bus.subscribe(EventType.ORDER, on_order)

    await bus.publish(
        Event(event_type=EventType.MARKET_DATA, trace_id=trace_id, source="l1")
    )
    await bus.publish(
        Event(event_type=EventType.ORDER, trace_id=trace_id, source="l5", payload={"id": 1})
    )

    # subscriber fired only for the order event
    assert seen == ["order"]

    # full decision chain is replayable by trace id
    chain = await bus.replay(trace_id)
    assert [e.event_type for e in chain] == ["market_data", "order"]

    # metrics recorded the order
    assert "qf_e2e_orders_total" in metrics.render().decode()
