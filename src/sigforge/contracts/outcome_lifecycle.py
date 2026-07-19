"""Outcome audit lifecycle states (WP-02).

Fill truth remains OMS/Repository; this enum tracks EventStore/Ledger audit only.
"""

from __future__ import annotations

from enum import StrEnum


class OutcomeLifecycleState(StrEnum):
    PENDING = "pending"
    RECORDED = "recorded"
    FAILED_AUDIT = "failed_audit"
    COMPENSATED = "compensated"


_ALLOWED: dict[OutcomeLifecycleState, frozenset[OutcomeLifecycleState]] = {
    OutcomeLifecycleState.PENDING: frozenset(
        {
            OutcomeLifecycleState.RECORDED,
            OutcomeLifecycleState.FAILED_AUDIT,
        }
    ),
    OutcomeLifecycleState.FAILED_AUDIT: frozenset(
        {OutcomeLifecycleState.COMPENSATED}
    ),
    OutcomeLifecycleState.COMPENSATED: frozenset(
        {OutcomeLifecycleState.RECORDED}
    ),
    OutcomeLifecycleState.RECORDED: frozenset(),
}


def can_transition(
    current: OutcomeLifecycleState, target: OutcomeLifecycleState
) -> bool:
    return target in _ALLOWED.get(current, frozenset())
