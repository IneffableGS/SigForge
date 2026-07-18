"""Decision Ledger projector — maps spine events into ledger stages (M2 §7.3)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Any

from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.decision_ledger import DecisionLedger

_STAGE_BY_EVENT_TYPE: dict[str, str] = {
    "trade_intent": "TRADE_INTENT",
    "trade_intent_submitted": "TRADE_INTENT",
    "outcome": "OUTCOME",
    "outcome_recorded": "OUTCOME",
    "prediction_published": "PREDICTION",
    "forecast": "PREDICTION",
    # M3 S2 policy spine stages
    "risk_pre_passed": "RISK_PRE",
    "risk_pre_rejected": "RISK_PRE",
    "portfolio_sized": "PORTFOLIO",
    "risk_post_passed": "RISK_POST",
    "risk_post_rejected": "RISK_POST",
    "approval_approved": "APPROVAL",
    "approval_denied": "APPROVAL",
    "policy_verdict_recorded": "POLICY_VERDICT",
    "order_command_issued": "ORDER_COMMAND",
}


@dataclass(frozen=True, slots=True)
class ProjectResult:
    status: str  # applied | skipped | retryable_fail | poison


class DecisionLedgerProjector:
    """Derive DecisionLedger rows from domain EventEnvelopes (idempotent on event_id)."""

    name = "decision_ledger"
    interested_types = list(_STAGE_BY_EVENT_TYPE)

    def __init__(self, ledger: DecisionLedger) -> None:
        self._ledger = ledger

    async def project(self, event: EventEnvelope) -> ProjectResult:
        stage = _STAGE_BY_EVENT_TYPE.get(event.event_type)
        if stage is None:
            return ProjectResult(status="skipped")

        if self._ledger.has_event_id(event.event_id):
            return ProjectResult(status="skipped")

        if self._ledger.has_stage(event.correlation_id, stage):
            return ProjectResult(status="skipped")

        ref_id = _extract_ref_id(event.payload)
        try:
            self._ledger.append(
                correlation_id=event.correlation_id,
                stage=stage,
                payload=dict(event.payload),
                ref_id=ref_id,
                event_id=event.event_id,
            )
        except sqlite3.IntegrityError:
            return ProjectResult(status="skipped")
        return ProjectResult(status="applied")


def _extract_ref_id(payload: dict[str, Any]) -> str | None:
    for key in ("ref_id", "intent_id", "prediction_id", "outcome_id", "order_id"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return None
