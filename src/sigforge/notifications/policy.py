"""M-02 — ``NotificationPolicy``: business observation -> human-disturbance priority.

The policy is the single authority for ``P0/P1/P2/P3`` (Human-Disturbance
Priority). It decides *whether* a human should be disturbed and *how loudly*.
It does not decide transport, retry, fallback or idempotency — that is the
delivery reliability plane (M-03/M-06).

Canonical first-version rules (HG-NOTIFY-IMPLEMENT-02, D1 = A):

* ``HOLD``  -> ``P3`` (recorded, never an immediate human alert)
* ``OPEN``  -> ``P2`` (normal open signal)
* direction reversal -> ``P1`` (the only authorized first-stage escalation)
* any other state (non-signal / operational) -> the priority the producer
  declares on the event, unchanged. The canonical mapping from operational
  severity to human disturbance is **not closed yet**, so the policy refuses to
  invent one; it carries the declared baseline and can still downgrade it
  (fail-closed on missing evidence). Signal states ignore the declaration
  entirely, so a producer can never declare a reversal away.

Explicit non-rules:

* ``confidence >= min_confidence`` (0.60) never escalates to ``P1``; it remains
  the AlertCandidate / signal-candidate *admission* threshold only.
* No new alpha, trading, certification or production-eligibility threshold is
  introduced here.
* ``E3 position conflict`` / ``E4 data quality`` are NOT business rules in this
  version. They would require canonical semantics that are not closed yet.

Fail-closed: an event that would disturb a human but carries no ``evidence_ref``
is downgraded to ``P3``. Evidence is never inferred by the notification plane.
"""

from __future__ import annotations

from dataclasses import dataclass

from sigforge.notifications.event import (
    IMMEDIATE_PRIORITIES,
    OPEN_LONG,
    OPEN_SHORT,
    P1,
    P2,
    P3,
    STATE_HOLD,
    STATE_OPEN,
    NotificationEvent,
    is_open_state,
    open_direction,
)

REASON_HOLD = "hold_p3"
REASON_OPEN = "open_p2"
REASON_DIRECTION_REVERSAL = "direction_reversal_p1"
REASON_DECLARED = "declared_priority"
REASON_MISSING_EVIDENCE = "missing_evidence_fail_closed"

#: States owned by the signal vocabulary. Everything else is an operational
#: observation whose canonical human-disturbance mapping is still an open gap.
SIGNAL_STATES: frozenset[str] = frozenset({STATE_HOLD, STATE_OPEN, OPEN_LONG, OPEN_SHORT})


@dataclass(frozen=True)
class NotificationDecision:
    """Policy verdict for one event. ``human_priority`` is authoritative here."""

    event_id: str
    human_priority: str
    deliver: bool
    reason: str
    requires_human_action: bool


def _is_direction_reversal(previous_state: str | None, state: str) -> bool:
    """A reversal is an OPEN state whose direction is opposite to the previous OPEN state.

    A previous state without direction (``open``) or no previous state means the
    reversal cannot be established, so no escalation is claimed.
    """
    previous_direction = open_direction(previous_state) if previous_state else None
    current_direction = open_direction(state)
    if previous_direction is None or current_direction is None:
        return False
    return previous_direction != current_direction


@dataclass(frozen=True)
class NotificationPolicy:
    """Canonical human-disturbance policy. Stateless and deterministic."""

    name: str = "notification_policy_v1"

    def evaluate(
        self,
        event: NotificationEvent,
        *,
        previous_state: str | None = None,
    ) -> NotificationDecision:
        priority, reason = self._classify(event, previous_state=previous_state)
        requires_human_action = priority in IMMEDIATE_PRIORITIES
        return NotificationDecision(
            event_id=event.event_id,
            human_priority=priority,
            deliver=priority in IMMEDIATE_PRIORITIES,
            reason=reason,
            requires_human_action=requires_human_action,
        )

    @staticmethod
    def _classify(
        event: NotificationEvent,
        *,
        previous_state: str | None,
    ) -> tuple[str, str]:
        if event.state in SIGNAL_STATES:
            if not is_open_state(event.state):
                # HOLD is recorded at P3 only, whatever the producer declares.
                return P3, REASON_HOLD
            if not event.has_evidence:
                return P3, REASON_MISSING_EVIDENCE
            if _is_direction_reversal(previous_state, event.state):
                return P1, REASON_DIRECTION_REVERSAL
            return P2, REASON_OPEN

        declared = event.human_priority
        if declared in IMMEDIATE_PRIORITIES and not event.has_evidence:
            return P3, REASON_MISSING_EVIDENCE
        return declared, REASON_DECLARED
