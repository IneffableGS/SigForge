"""M-01 — NotificationEvent contract, identity, validation and serialization."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.notifications.event import (
    P2,
    P3,
    NotificationEvent,
)


def _event(**overrides) -> NotificationEvent:
    values = {
        "event_type": "alert.signal",
        "entity": "symbol",
        "entity_id": "BTCUSDT",
        "state": "open_long",
        "source": "runtime",
        "observed_at_utc": datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc),
        "human_priority": P2,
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
    # Priority and source describe human disturbance, not business identity.
    assert _event(human_priority=P3).event_id == base.event_id
    assert _event(source="manual").event_id == base.event_id


def test_event_carries_no_delivery_or_authority_fields():
    payload = _event().to_dict()
    for forbidden in (
        "channel",
        "attempt",
        "retry_count",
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


def test_unknown_priority_is_rejected():
    with pytest.raises(ValueError):
        _event(human_priority="SEV1")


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


def test_serialization_round_trip_preserves_payload_and_priority():
    restored = NotificationEvent.from_dict(_event().to_dict())
    assert restored.human_priority == P2
    assert restored.payload == {"confidence": 0.81}
    assert restored.source == "runtime"
