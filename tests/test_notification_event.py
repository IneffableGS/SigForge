"""M-01 — NotificationEvent contract, identity, validation and serialization."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.notifications.event import SEVERITY_HINTS, NotificationEvent


def _event(**overrides) -> NotificationEvent:
    values = {
        "event_type": "alert.signal",
        "entity": "symbol",
        "entity_id": "BTCUSDT",
        "state": "open_long",
        "source": "runtime",
        "observed_at_utc": datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc),
        "severity_hint": "WARNING",
        "evidence_ref": "trace:abc123",
        "payload": {"confidence": 0.81},
    }
    values.update(overrides)
    return NotificationEvent(**values)


def test_event_id_is_stable_and_rebuildable():
    first = _event()
    second = _event()
    assert first.event_id == second.event_id
    assert NotificationEvent.from_dict(first.to_dict()).event_id == first.event_id


def test_event_id_covers_identity_fields_only():
    base = _event()
    assert _event(state="open_short").event_id != base.event_id
    assert _event(entity_id="ETHUSDT").event_id != base.event_id
    assert _event(event_type="alert.other").event_id != base.event_id
    assert (
        _event(observed_at_utc=base.observed_at_utc + timedelta(minutes=1)).event_id
        != base.event_id
    )
    # Severity hint and source describe observations, not business identity.
    assert _event(severity_hint="CRITICAL").event_id == base.event_id
    assert _event(source="manual").event_id == base.event_id


def test_event_carries_no_delivery_or_authority_fields():
    payload = _event().to_dict()
    for forbidden in (
        "channel",
        "attempt",
        "retry_count",
        # D3: the producer-facing event carries no human-disturbance priority.
        "human_priority",
        "priority",
        "authorized",
        "certified",
        "tradable",
        "eligible",
        "production_eligible",
        "approved_for_execution",
    ):
        assert forbidden not in payload


def test_naive_timestamp_is_normalized_to_utc():
    event = _event(observed_at_utc=datetime(2026, 9, 21, 3, 0))
    assert event.observed_at_utc.tzinfo is timezone.utc


def test_aware_timestamp_is_converted_to_utc():
    shanghai = timezone(timedelta(hours=8))
    event = _event(observed_at_utc=datetime(2026, 9, 21, 11, 0, tzinfo=shanghai))
    assert event.observed_at_utc.hour == 3
    assert event.event_id == _event().event_id


@pytest.mark.parametrize(
    "field",
    ["event_type", "entity", "entity_id", "state"],
)
def test_blank_identity_fields_are_rejected(field):
    with pytest.raises(ValueError):
        _event(**{field: "   "})


def test_unknown_source_is_rejected():
    with pytest.raises(ValueError):
        _event(source="teleport")


def test_producer_cannot_set_a_human_priority_on_the_event():
    with pytest.raises(TypeError):
        _event(human_priority="P0")


@pytest.mark.parametrize("hint", ["SEV1", "P0", "p1", "critical"])
def test_unknown_or_p_level_like_severity_hints_are_rejected(hint):
    with pytest.raises(ValueError):
        _event(severity_hint=hint)


@pytest.mark.parametrize("hint", SEVERITY_HINTS)
def test_declared_severity_hint_vocabulary_is_accepted(hint):
    assert _event(severity_hint=hint).severity_hint == hint


def test_severity_hint_is_optional():
    assert _event(severity_hint=None).severity_hint is None


def test_invalid_schema_version_is_rejected():
    with pytest.raises(ValueError):
        _event(schema_version=0)


@pytest.mark.parametrize("evidence", [None, "", "   "])
def test_missing_evidence_is_visible_but_not_inferred(evidence):
    event = _event(evidence_ref=evidence)
    assert event.has_evidence is False
    assert event.to_dict()["evidence_ref"] == evidence


def test_dedup_key_groups_repeated_occurrences_of_one_entity():
    first = _event()
    later = _event(observed_at_utc=datetime(2026, 9, 21, 4, 0, tzinfo=timezone.utc))
    assert first.event_id != later.event_id
    assert first.dedup_key == later.dedup_key


def test_serialization_round_trip_preserves_payload_and_severity_hint():
    restored = NotificationEvent.from_dict(_event().to_dict())
    assert restored.severity_hint == "WARNING"
    assert restored.payload == {"confidence": 0.81}
    assert restored.source == "runtime"
