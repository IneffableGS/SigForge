from datetime import datetime, timezone

from sigforge.core.events.base import Event


def test_event_autofills_id_and_timestamp():
    event = Event(event_type="demo", trace_id="t1", source="unit")
    assert event.event_id
    assert event.trace_id == "t1"
    assert event.source == "unit"
    assert event.payload == {}
    assert event.timestamp.tzinfo == timezone.utc


def test_event_ids_are_unique():
    a = Event(event_type="demo", trace_id="t", source="u")
    b = Event(event_type="demo", trace_id="t", source="u")
    assert a.event_id != b.event_id


def test_event_roundtrip_serialization():
    event = Event(event_type="demo", trace_id="t1", source="u", payload={"k": 1})
    restored = Event.model_validate(event.model_dump())
    assert restored.payload == {"k": 1}
    assert isinstance(restored.timestamp, datetime)


from sigforge.core.events.catalog import EventType


def test_event_type_catalog_has_core_types():
    assert EventType.MARKET_DATA == "market_data"
    assert EventType.FORECAST == "forecast"
    assert EventType.RESEARCH == "research"
    assert EventType.TRADE_INTENT == "trade_intent"
    assert EventType.ORDER == "order"
    assert EventType.OUTCOME == "outcome"
    assert EventType.REFLECTION == "reflection"
    assert EventType.ALERT == "alert"


def test_event_type_is_str_enum():
    event = Event(event_type=EventType.ORDER, trace_id="t", source="l5")
    assert event.event_type == "order"
