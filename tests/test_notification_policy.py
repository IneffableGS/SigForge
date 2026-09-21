"""M-02 — Human-Disturbance Policy canonical rules."""
from __future__ import annotations

from datetime import datetime, timezone

from sigforge.notifications.event import P1, P2, P3, NotificationEvent
from sigforge.notifications.policy import (
    REASON_DECLARED,
    REASON_DIRECTION_REVERSAL,
    REASON_HOLD,
    REASON_MISSING_EVIDENCE,
    REASON_OPEN,
    NotificationPolicy,
)

POLICY = NotificationPolicy()


def _event(state: str, *, evidence: str | None = "trace:abc", payload=None) -> NotificationEvent:
    return NotificationEvent(
        event_type="alert.signal",
        entity="symbol",
        entity_id="BTCUSDT",
        state=state,
        source="runtime",
        observed_at_utc=datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc),
        human_priority=P3,
        evidence_ref=evidence,
        payload=payload or {},
    )


def test_hold_is_p3_and_never_an_immediate_alert():
    decision = POLICY.evaluate(_event("hold"))
    assert decision.human_priority == P3
    assert decision.deliver is False
    assert decision.reason == REASON_HOLD


def test_normal_open_is_p2():
    decision = POLICY.evaluate(_event("open_long"))
    assert decision.human_priority == P2
    assert decision.deliver is True
    assert decision.reason == REASON_OPEN


def test_open_without_direction_is_p2():
    assert POLICY.evaluate(_event("open")).human_priority == P2


def test_direction_reversal_escalates_to_p1():
    decision = POLICY.evaluate(_event("open_short"), previous_state="open_long")
    assert decision.human_priority == P1
    assert decision.deliver is True
    assert decision.reason == REASON_DIRECTION_REVERSAL


def test_same_direction_is_not_a_reversal():
    decision = POLICY.evaluate(_event("open_long"), previous_state="open_long")
    assert decision.human_priority == P2
    assert decision.reason == REASON_OPEN


def test_reversal_cannot_be_claimed_without_previous_direction():
    assert POLICY.evaluate(_event("open_short")).human_priority == P2
    assert POLICY.evaluate(_event("open_short"), previous_state="open").human_priority == P2
    assert POLICY.evaluate(_event("open_short"), previous_state="hold").human_priority == P2


def test_confidence_060_is_admission_only_and_never_escalates():
    decision = POLICY.evaluate(_event("open_long", payload={"confidence": 0.95}))
    assert decision.human_priority == P2
    assert decision.reason == REASON_OPEN


def test_missing_evidence_fails_closed_to_p3():
    for state in ("open_long", "open_short"):
        decision = POLICY.evaluate(_event(state, evidence=None), previous_state="open_long")
        assert decision.human_priority == P3
        assert decision.deliver is False
        assert decision.reason == REASON_MISSING_EVIDENCE


def test_policy_is_deterministic_and_stateless():
    first = POLICY.evaluate(_event("open_short"), previous_state="open_long")
    second = POLICY.evaluate(_event("open_short"), previous_state="open_long")
    assert first == second


def test_decision_carries_event_identity():
    event = _event("open_long")
    assert POLICY.evaluate(event).event_id == event.event_id


def test_hold_ignores_a_declared_escalation():
    decision = POLICY.evaluate(_event("hold", payload={"confidence": 0.99}))
    assert decision.human_priority == P3
    assert decision.reason == REASON_HOLD


def test_operational_state_carries_the_declared_priority():
    event = _event("degraded", payload={"heartbeat_age_sec": 300})
    declared = NotificationEvent(
        event_type=event.event_type,
        entity=event.entity,
        entity_id=event.entity_id,
        state=event.state,
        source=event.source,
        observed_at_utc=event.observed_at_utc,
        human_priority=P1,
        evidence_ref="health:sigforge_heartbeat.json",
        payload=dict(event.payload),
    )
    decision = POLICY.evaluate(declared)
    assert decision.human_priority == P1
    assert decision.deliver is True
    assert decision.reason == REASON_DECLARED


def test_declared_immediate_priority_without_evidence_fails_closed():
    event = NotificationEvent(
        event_type="runtime.health",
        entity="service",
        entity_id="sigforge-runtime",
        state="degraded",
        source="scheduled",
        observed_at_utc=datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc),
        human_priority=P1,
        evidence_ref=None,
    )
    decision = POLICY.evaluate(event)
    assert (decision.human_priority, decision.deliver) == (P3, False)
    assert decision.reason == REASON_MISSING_EVIDENCE
