"""M-02 — ``NotificationPolicy``: business observation -> human-disturbance priority.

The policy is the single authority for ``P0/P1/P2/P3`` (Human-Disturbance
Priority). It decides *whether* a human should be disturbed and *how loudly*.
It does not decide transport, retry, fallback or idempotency — that is the
delivery reliability plane (M-03/M-06).

Priority ownership (D3 = Policy-Owned Priority, HG-NOTIFY-DECISION-02)::

    Producer -> event facts + state + evidence + severity_hint
                                  |
                                  v
                     NotificationPolicy  ->  human_priority

No other field decides the P-level. ``event.severity_hint`` is a producer hint
about the observed business/operational state, ``payload["human_priority"]`` is
inert payload, and neither is an escalation input. ``severity_hint`` is carried
for audit and for a future canonical mapping; v1 gives it no power to raise a
priority, because operational severity -> human disturbance is not a closed
canonical mapping yet.

Canonical first-version rules (HG-NOTIFY-IMPLEMENT-02, D1 = A):

* ``HOLD``  -> ``P3`` (recorded, never an immediate human alert)
* ``OPEN``  -> ``P2`` (normal open signal)
* direction reversal -> ``P1`` (the only authorized first-stage escalation)
* any other state (non-signal / operational) -> ``P3``. The canonical mapping
  from operational severity to human disturbance is **not closed yet**, so the
  policy fails closed instead of inventing operational rules or accepting the
  producer's own level. ``severity_hint`` is recorded but cannot escalate.
* owner decision HG-NOTIFY-DIGEST-1104 (2026-11-04, "精简 ... 形成一封邮件"),
  replacing HG-NOTIFY-EMAIL-1026: ``data.source_health`` transitions are
  recorded as ``P3`` and reported in the daily report, never e-mailed one by
  one; the daily report itself (``report.daily``, state ``issued``) is ``P2``,
  evidence (the rendered report file) required.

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
    OPEN_LONG,
    OPEN_SHORT,
    STATE_HOLD,
    STATE_OPEN,
    NotificationEvent,
    is_open_state,
    open_direction,
)

# Human-Disturbance Priority. Owned here and nowhere else. Lower rank = a human
# is disturbed more. NOT SEV1/SEV2/SEV3, and not interchangeable with them.
P0 = "P0"
P1 = "P1"
P2 = "P2"
P3 = "P3"
HUMAN_PRIORITIES: tuple[str, ...] = (P0, P1, P2, P3)
PRIORITY_RANK: dict[str, int] = {priority: rank for rank, priority in enumerate(HUMAN_PRIORITIES)}

#: Priorities that interrupt a human immediately. ``P3`` is recorded but is not
#: an immediate human alert.
IMMEDIATE_PRIORITIES: frozenset[str] = frozenset({P0, P1, P2})


def rank(priority: str) -> int:
    """Return the human-disturbance rank (0 = P0, most disturbing)."""
    try:
        return PRIORITY_RANK[priority]
    except KeyError as exc:  # pragma: no cover - guarded by callers
        raise ValueError(f"unknown human priority: {priority!r}") from exc


REASON_HOLD = "hold_p3"
REASON_OPEN = "open_p2"
REASON_DIRECTION_REVERSAL = "direction_reversal_p1"
REASON_MISSING_EVIDENCE = "missing_evidence_fail_closed"
REASON_UNMAPPED_STATE = "unmapped_non_signal_state_p3"
REASON_DATA_SOURCE_HEALTH = "data_source_health_in_daily_report_p3"
REASON_DAILY_REPORT = "daily_report_p2"

#: The only operational event with a closed human-disturbance mapping
#: (HG-NOTIFY-EMAIL-1026): external data source status transitions.
DATA_SOURCE_HEALTH_EVENT = "data.source_health"
DATA_SOURCE_HEALTH_STATES: frozenset[str] = frozenset({"down", "degraded", "healthy"})
#: The one scheduled digest a human receives (HG-NOTIFY-DIGEST-1104).
DAILY_REPORT_EVENT = "report.daily"
DAILY_REPORT_STATE = "issued"
#: Experimental trader alerts (EXPERIMENTAL-LIVE-2026-11-04): a stop, an order failure or a monitor
#: failure on real or demo positions interrupts the owner immediately (P0), evidence required.
EXPERIMENTAL_LIVE_EVENT = "experimental_live.alert"
#: HG-EXEC-INFRA-1105 / HG-UNATTENDED-1105: an unattended rebalance that failed or was blocked, the
#: -20 USDT warning line (reductions only) and the two-failure circuit breaker are P0 as well.
#: CHG-2026-11-031: the event-risk guard closed a contract named by an exit announcement.
#: CHG-2026-11-055: exit orders not placed, the scope expired (everything closed), S4 stopped / failed /
#: disabled were sent but unmapped (P3, never e-mailed) until 2026-11-06.
#: CHG-2026-11-064 (HG-EXP-KILL-1110 decision 5): the backend Kill Switch stopped new risk, or cannot be read.
EXPERIMENTAL_LIVE_STATES: frozenset[str] = frozenset({"stopped", "order_failed", "monitor_failed",
                                                      "rebalance_failed", "warning_line", "unattended_disabled",
                                                      "event_exit", "sleeve_stopped", "exit_orders_failed",
                                                      "scope_expired", "s4_stopped", "s4_failed", "s4_disabled",
                                                      "kill_switch_blocked", "kill_switch_unknown"})
REASON_EXPERIMENTAL_LIVE = "experimental_live_alert_p0"
#: CHG-2026-11-055: notices that need the owner but are not emergencies, sent at once (P2): the scope expiry
#: reminders, a strategy held back from an environment, and the monitor reaching the venue again after an outage.
#: CHG-2026-11-064: the backend Kill Switch back to normal (new risk resumes).
EXPERIMENTAL_LIVE_NOTICE_STATES: frozenset[str] = frozenset({"scope_expiring", "sleeve_gated", "monitor_recovered",
                                                             "kill_switch_cleared"})
REASON_EXPERIMENTAL_NOTICE = "experimental_live_notice_p2"
#: HG-UNATTENDED-1105 decision 4: a summary after every unattended mainnet rebalance, sent at once (P2).
EXPERIMENTAL_LIVE_SUMMARY_EVENT = "experimental_live.summary"
EXPERIMENTAL_LIVE_SUMMARY_STATE = "rebalance_done"
REASON_EXPERIMENTAL_SUMMARY = "experimental_live_summary_p2"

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
                # D1: HOLD -> P3, regardless of severity_hint or payload.
                return P3, REASON_HOLD
            if not event.has_evidence:
                return P3, REASON_MISSING_EVIDENCE
            if _is_direction_reversal(previous_state, event.state):
                return P1, REASON_DIRECTION_REVERSAL
            return P2, REASON_OPEN

        if event.event_type == DATA_SOURCE_HEALTH_EVENT and event.state in DATA_SOURCE_HEALTH_STATES:
            # HG-NOTIFY-DIGEST-1104: recorded, summarized in the daily report, not e-mailed one by one.
            return P3, REASON_DATA_SOURCE_HEALTH

        if event.event_type == EXPERIMENTAL_LIVE_EVENT and event.state in EXPERIMENTAL_LIVE_STATES:
            if not event.has_evidence:
                return P3, REASON_MISSING_EVIDENCE
            return P0, REASON_EXPERIMENTAL_LIVE

        if event.event_type == EXPERIMENTAL_LIVE_EVENT and event.state in EXPERIMENTAL_LIVE_NOTICE_STATES:
            if not event.has_evidence:
                return P3, REASON_MISSING_EVIDENCE
            return P2, REASON_EXPERIMENTAL_NOTICE

        if event.event_type == EXPERIMENTAL_LIVE_SUMMARY_EVENT and event.state == EXPERIMENTAL_LIVE_SUMMARY_STATE:
            if not event.has_evidence:
                return P3, REASON_MISSING_EVIDENCE
            return P2, REASON_EXPERIMENTAL_SUMMARY

        if event.event_type == DAILY_REPORT_EVENT and event.state == DAILY_REPORT_STATE:
            if not event.has_evidence:
                return P3, REASON_MISSING_EVIDENCE
            return P2, REASON_DAILY_REPORT

        # Non-signal / operational state: canonical mapping NOT CLOSED. Fail
        # closed rather than let the producer own the human-disturbance level.
        return P3, REASON_UNMAPPED_STATE
