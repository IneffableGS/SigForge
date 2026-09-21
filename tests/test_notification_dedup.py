"""M-04 — dedup, persistent state, escalation, recovery."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.notifications.dedup import (
    REASON_ESCALATION,
    REASON_FIRST,
    REASON_PERSISTENT,
    REASON_RECOVERY,
    REASON_TRANSITION,
    NotificationDedupStore,
)
from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import P1, P2, P3

T0 = datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc)


def _event(state: str, *, minutes: int = 0, event_type: str = "alert.signal") -> NotificationEvent:
    return NotificationEvent(
        event_type=event_type,
        entity="symbol",
        entity_id="BTCUSDT",
        state=state,
        source="runtime",
        observed_at_utc=T0 + timedelta(minutes=minutes),
    )


def _store(tmp_path) -> NotificationDedupStore:
    return NotificationDedupStore(tmp_path / "notifications" / "dedup_state.json")


def test_first_occurrence_is_delivered(tmp_path):
    store = _store(tmp_path)
    decision = store.observe(
        _event("open_long"), human_priority=P2, deliverable=True, now=T0
    )
    assert (decision.deliver, decision.reason, decision.occurrence) == (True, REASON_FIRST, 1)


def test_persistent_state_is_not_repeated(tmp_path):
    store = _store(tmp_path)
    event = _event("open_long")
    store.observe(event, human_priority=P2, deliverable=True, now=T0)
    store.mark_notified(event, human_priority=P2, now=T0)

    for minutes in (60, 120, 180):
        decision = store.observe(
            _event("open_long", minutes=minutes),
            human_priority=P2,
            deliverable=True,
            now=T0 + timedelta(minutes=minutes),
        )
        assert (decision.deliver, decision.reason) == (False, REASON_PERSISTENT)
    assert store.snapshot()["alert.signal|symbol:BTCUSDT"]["occurrence"] == 4


def test_persistent_event_never_marks_notified(tmp_path):
    store = _store(tmp_path)
    event = _event("open_long")
    store.observe(event, human_priority=P2, deliverable=True, now=T0)
    store.observe(_event("open_long"), human_priority=P2, deliverable=True, now=T0)
    assert store.snapshot()["alert.signal|symbol:BTCUSDT"]["notified_priority"] is None


def test_impact_escalation_in_same_state_is_delivered_once(tmp_path):
    store = _store(tmp_path)
    event = _event("open_long")
    store.observe(event, human_priority=P2, deliverable=True, now=T0)
    store.mark_notified(event, human_priority=P2, now=T0)

    escalated = store.observe(event, human_priority=P1, deliverable=True, now=T0)
    assert (escalated.deliver, escalated.reason) == (True, REASON_ESCALATION)

    store.mark_notified(event, human_priority=P1, now=T0)
    again = store.observe(event, human_priority=P1, deliverable=True, now=T0)
    assert (again.deliver, again.reason) == (False, REASON_PERSISTENT)


def test_state_transition_is_delivered(tmp_path):
    store = _store(tmp_path)
    degraded = _event("degraded")
    store.observe(degraded, human_priority=P2, deliverable=True, now=T0)
    store.mark_notified(degraded, human_priority=P2, now=T0)
    decision = store.observe(
        _event("stale"), human_priority=P2, deliverable=True, now=T0
    )
    assert (decision.deliver, decision.reason) == (True, REASON_TRANSITION)


def test_recovery_is_delivered_once_even_at_p3(tmp_path):
    store = _store(tmp_path)
    failed = _event("open_short")
    store.observe(failed, human_priority=P1, deliverable=True, now=T0)
    store.mark_notified(failed, human_priority=P1, now=T0)

    recovered = _event("hold", minutes=30)
    first = store.observe(recovered, human_priority=P3, deliverable=False, now=T0)
    assert (first.deliver, first.reason, first.recovery) == (True, REASON_RECOVERY, True)

    store.mark_notified(recovered, human_priority=P3, now=T0)
    second = store.observe(
        _event("hold", minutes=60), human_priority=P3, deliverable=False, now=T0
    )
    assert (second.deliver, second.reason) == (False, REASON_PERSISTENT)


def test_undelivered_p3_occurrence_can_still_become_first_delivery(tmp_path):
    store = _store(tmp_path)
    event = _event("open_long")
    store.observe(event, human_priority=P3, deliverable=False, now=T0)
    decision = store.observe(event, human_priority=P2, deliverable=True, now=T0)
    assert (decision.deliver, decision.reason) == (True, REASON_FIRST)


def test_repeated_reversal_does_not_emit_false_recovery(tmp_path):
    store = _store(tmp_path)
    reversal = _event("open_short")
    store.observe(reversal, human_priority=P1, deliverable=True, now=T0)
    store.mark_notified(reversal, human_priority=P1, now=T0)
    # Second sweep: same direction, so the steady-state priority is P2. The human
    # must not be told the position "recovered" while it is still open short.
    decision = store.observe(
        _event("open_short", minutes=60), human_priority=P2, deliverable=True, now=T0
    )
    assert (decision.deliver, decision.reason) == (False, REASON_PERSISTENT)


def test_previous_state_is_exposed_for_policy_reversal_detection(tmp_path):
    store = _store(tmp_path)
    assert store.previous_state(_event("open_long")) is None
    store.observe(_event("open_long"), human_priority=P2, deliverable=True, now=T0)
    assert store.previous_state(_event("open_short")) == "open_long"


def test_distinct_entities_do_not_share_dedup_state(tmp_path):
    store = _store(tmp_path)
    store.observe(_event("open_long"), human_priority=P2, deliverable=True, now=T0)
    other = NotificationEvent(
        event_type="alert.signal",
        entity="symbol",
        entity_id="ETHUSDT",
        state="open_long",
        source="runtime",
        observed_at_utc=T0,
    )
    decision = store.observe(other, human_priority=P2, deliverable=True, now=T0)
    assert decision.reason == REASON_FIRST
