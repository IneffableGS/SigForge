"""M-02 — Human-Disturbance Policy canonical rules."""
from __future__ import annotations

from datetime import datetime, timezone

from sigforge.notifications.event import NotificationEvent
from sigforge.notifications.policy import (
    P1,
    P2,
    P3,
    REASON_DIRECTION_REVERSAL,
    REASON_HOLD,
    REASON_MISSING_EVIDENCE,
    REASON_OPEN,
    REASON_UNMAPPED_STATE,
    NotificationPolicy,
)

POLICY = NotificationPolicy()


def _event(
    state: str,
    *,
    evidence: str | None = "trace:abc",
    payload=None,
    severity_hint: str | None = None,
) -> NotificationEvent:
    return NotificationEvent(
        event_type="alert.signal",
        entity="symbol",
        entity_id="BTCUSDT",
        state=state,
        source="runtime",
        observed_at_utc=datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc),
        severity_hint=severity_hint,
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
    decision = POLICY.evaluate(
        _event("hold", payload={"confidence": 0.99}, severity_hint="CRITICAL")
    )
    assert decision.human_priority == P3
    assert decision.reason == REASON_HOLD


def _operational_event(*, hint: str | None, evidence: str | None) -> NotificationEvent:
    return NotificationEvent(
        event_type="runtime.health",
        entity="service",
        entity_id="sigforge-runtime",
        state="degraded",
        source="scheduled",
        observed_at_utc=datetime(2026, 9, 21, 3, 0, tzinfo=timezone.utc),
        severity_hint=hint,
        evidence_ref=evidence,
    )


def test_non_signal_state_fails_closed_because_the_mapping_is_not_closed():
    decision = POLICY.evaluate(_operational_event(hint=None, evidence="health:hb.json"))
    assert (decision.human_priority, decision.deliver) == (P3, False)
    assert decision.reason == REASON_UNMAPPED_STATE


def test_severity_hint_cannot_escalate_a_non_signal_state():
    for hint in ("INFO", "NOTICE", "WARNING", "CRITICAL"):
        decision = POLICY.evaluate(_operational_event(hint=hint, evidence="health:hb.json"))
        assert (decision.human_priority, decision.deliver) == (P3, False)
        assert decision.reason == REASON_UNMAPPED_STATE


def test_payload_human_priority_cannot_override_hold():
    decision = POLICY.evaluate(_event("hold", payload={"human_priority": "P0"}))
    assert (decision.human_priority, decision.reason) == (P3, REASON_HOLD)


def test_payload_human_priority_cannot_override_normal_open():
    decision = POLICY.evaluate(_event("open_long", payload={"human_priority": "P0"}))
    assert (decision.human_priority, decision.reason) == (P2, REASON_OPEN)


def test_severity_hint_cannot_override_hold_or_open():
    assert POLICY.evaluate(_event("hold", severity_hint="CRITICAL")).human_priority == P3
    assert POLICY.evaluate(_event("open_long", severity_hint="CRITICAL")).human_priority == P2
    assert (
        POLICY.evaluate(
            _event("open_short", severity_hint="CRITICAL"), previous_state="open_long"
        ).human_priority
        == P1
    )


def test_policy_output_owns_human_priority():
    decision = POLICY.evaluate(_event("open_long", severity_hint="INFO"))
    assert decision.human_priority == P2
    # The decision is the only carrier of the P-level; the event has none.
    assert not hasattr(_event("open_long"), "human_priority")
