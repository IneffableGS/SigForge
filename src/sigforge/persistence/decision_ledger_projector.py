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

    def project_sync(self, event: EventEnvelope) -> ProjectResult:
        """Synchronous project path for sync callers (e.g. ExecutionPipeline)."""
        stage = _STAGE_BY_EVENT_TYPE.get(event.event_type)
        if stage is None:
            return ProjectResult(status="skipped")

        if self._ledger.has_event_id(event.event_id):
            return ProjectResult(status="skipped")

        if self._ledger.has_stage(event.correlation_id, stage):
            return ProjectResult(status="skipped")

        ref_id = _extract_ref_id(event.payload, stage=stage)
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

    async def project(self, event: EventEnvelope) -> ProjectResult:
        return self.project_sync(event)


# Stage-aware primary keys for audit display (Obs-L1 / WP-H2).
# Explicit ref_id in payload still wins within each stage's key list.
_REF_KEYS_BY_STAGE: dict[str, tuple[str, ...]] = {
    "ORDER_COMMAND": ("ref_id", "command_id"),
    "POLICY_VERDICT": ("ref_id", "verdict_id"),
    "TRADE_INTENT": ("ref_id", "intent_id"),
    "OUTCOME": ("ref_id", "outcome_id", "order_id"),
    "PREDICTION": ("ref_id", "prediction_id"),
}

_FALLBACK_REF_KEYS: tuple[str, ...] = (
    "ref_id",
    "intent_id",
    "prediction_id",
    "outcome_id",
    "order_id",
    "command_id",
    "verdict_id",
)


def _extract_ref_id(payload: dict[str, Any], *, stage: str) -> str | None:
    """Resolve ledger ref_id with stage-aware preference (no new Contract fields)."""
    keys = _REF_KEYS_BY_STAGE.get(stage, _FALLBACK_REF_KEYS)
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
    return None
