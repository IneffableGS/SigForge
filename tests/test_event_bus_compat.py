import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.base import Event
from sigforge.core.events.envelope import EventEnvelope
from sigforge.core.events.schema_registry import SchemaRegistry, SchemaValidationError


async def test_publish_rejects_when_registry_strict_and_unregistered():
    reg = SchemaRegistry()  # empty
    bus = InProcessEventBus(store=None, registry=reg, strict_registry=True)
    with pytest.raises(SchemaValidationError):
        await bus.publish(
            EventEnvelope(
                event_type="nope",
                correlation_id="c",
                producer="t",
                schema_version="v1",
                payload={},
            )
        )


async def test_legacy_event_still_delivers_to_subscribers():
    bus = InProcessEventBus()
    got = []

    async def h(e):
        got.append(e)

    bus.subscribe("order", h)
    await bus.publish(Event(event_type="order", trace_id="t", source="l5"))
    assert len(got) == 1
    assert isinstance(got[0], Event)
    assert got[0].trace_id == "t"


async def test_envelope_publish_delivers_legacy_event_to_subscribers():
    bus = InProcessEventBus()
    got = []

    async def h(e):
        got.append(e)

    bus.subscribe("order", h)
    await bus.publish(
        EventEnvelope(
            event_type="order",
            correlation_id="corr-1",
            producer="oms",
            schema_version="v1",
            payload={"x": 1},
        )
    )
    assert len(got) == 1
    assert isinstance(got[0], Event)
    assert got[0].trace_id == "corr-1"
    assert got[0].source == "oms"
    assert got[0].payload == {"x": 1}


async def test_strict_false_empty_registry_allows_envelope_publish():
    reg = SchemaRegistry()
    bus = InProcessEventBus(store=None, registry=reg, strict_registry=False)
    got = []

    async def h(e):
        got.append(e)

    bus.subscribe("nope", h)
    await bus.publish(
        EventEnvelope(
            event_type="nope",
            correlation_id="c",
            producer="t",
            schema_version="v1",
            payload={},
        )
    )
    assert len(got) == 1


async def test_registered_type_strict_publishes_successfully():
    reg = SchemaRegistry()
    reg.register("order", kind="event", version="v1", compatibility="none")
    bus = InProcessEventBus(store=None, registry=reg, strict_registry=True)
    got = []

    async def h(e):
        got.append(e)

    bus.subscribe("order", h)
    await bus.publish(
        EventEnvelope(
            event_type="order",
            correlation_id="c",
            producer="t",
            schema_version="v1",
            payload={},
        )
    )
    assert len(got) == 1
    assert isinstance(got[0], Event)


async def test_strict_reject_does_not_notify_handlers():
    reg = SchemaRegistry()
    bus = InProcessEventBus(store=None, registry=reg, strict_registry=True)
    got = []

    async def h(e):
        got.append(e)

    bus.subscribe("nope", h)
    with pytest.raises(SchemaValidationError):
        await bus.publish(
            EventEnvelope(
                event_type="nope",
                correlation_id="c",
                producer="t",
                schema_version="v1",
                payload={},
            )
        )
    assert got == []
