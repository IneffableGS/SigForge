from __future__ import annotations

from typing import Literal
from uuid import uuid4

from sigforge.contracts.execution import RiskCheckResult
from sigforge.contracts.policy import PolicyVerdictPartial, RiskVerdict

ApprovalStatus = Literal[
    "not_required", "pending", "confirmed", "rejected", "expired"
]
_ALLOWING_APPROVAL_STATUSES = {"not_required", "confirmed"}


def build_policy_partial(
    intent_id: str,
    risk_pre: RiskCheckResult | RiskVerdict | None,
    approval_status: ApprovalStatus = "not_required",
) -> PolicyVerdictPartial:
    """Build a partial policy verdict without permitting evidence-free approval."""
    if isinstance(risk_pre, RiskCheckResult):
        from sigforge.contracts.adapters.risk_to_verdict import to_risk_verdict

        risk_verdict = to_risk_verdict(risk_pre)
    else:
        risk_verdict = risk_pre

    allowed = bool(
        risk_verdict is not None
        and risk_verdict.stage == "PRE"
        and risk_verdict.passed
        and approval_status in _ALLOWING_APPROVAL_STATUSES
    )
    return PolicyVerdictPartial(
        partial_id=str(uuid4()),
        intent_id=intent_id,
        risk_pre=risk_verdict,
        approval_status=approval_status,
        allowed=allowed,
    )
