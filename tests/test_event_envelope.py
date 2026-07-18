from datetime import timezone

import pytest
from pydantic import ValidationError

from sigforge.core.events.base import Event
from sigforge.core.events.envelope import EventEnvelope


def test_envelope_requires_correlation_and_schema():
    env = EventEnvelope(
        event_type="outcome_recorded",
        correlation_id="c1",
        producer="test",
        schema_version="v1",
        payload={"ok": True},
    )
    assert env.correlation_id == "c1"
    legacy = env.to_legacy_event()
    assert legacy.trace_id == "c1"
    assert legacy.source == "test"


def test_from_legacy_maps_trace_to_correlation():
    ev = Event(event_type="order", trace_id="t9", source="l5", payload={})
    env = EventEnvelope.from_legacy(ev)
    assert env.correlation_id == "t9"
    assert env.schema_version == "legacy"


def test_envelope_autofills_identity_and_utc_timestamp():
    env = EventEnvelope(
        event_type="order",
        correlation_id="c1",
        producer="oms",
        schema_version="v1",
    )
    assert env.event_id
    assert env.occurred_at.tzinfo == timezone.utc
    assert env.payload == {}


def test_envelope_preserves_all_fields_through_legacy_roundtrip():
    env = EventEnvelope(
        event_id="event-1",
        event_type="order",
        occurred_at="2026-07-18T10:00:00Z",
        correlation_id="c1",
        producer="oms",
        schema_version="v1",
        payload={"order_id": "o1"},
    )
    restored = EventEnvelope.from_legacy(env.to_legacy_event())
    assert restored.event_id == env.event_id
    assert restored.event_type == env.event_type
    assert restored.occurred_at == env.occurred_at
    assert restored.correlation_id == env.correlation_id
    assert restored.producer == env.producer
    assert restored.payload == env.payload


def test_envelope_rejects_inline_payload_with_payload_ref():
    with pytest.raises(ValidationError):
        EventEnvelope(
            event_type="outcome_recorded",
            correlation_id="c1",
            producer="test",
            schema_version="v1",
            payload={"ok": True},
            payload_ref={"contract_type": "Outcome", "contract_id": "o1"},
        )
