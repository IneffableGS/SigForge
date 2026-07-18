from __future__ import annotations

from typing import Literal
from uuid import uuid4

from sigforge.contracts.policy import PolicyVerdict, PortfolioSizingResult, RiskVerdict

ApprovalStatus = Literal[
    "not_required", "pending", "confirmed", "rejected", "expired"
]
_ALLOWING_APPROVAL_STATUSES = {"not_required", "confirmed"}


def build_policy_verdict(
    intent_id: str,
    *,
    risk_pre: RiskVerdict,
    sizing: PortfolioSizingResult | None,
    risk_post: RiskVerdict | None,
    approval_status: ApprovalStatus,
) -> PolicyVerdict:
    """Build a full policy verdict without permitting evidence-free approval.

    ``allowed`` requires passing ``risk_pre``, passing ``risk_post`` when present,
    and an allowing approval status. Never returns evidence-free ``True``.
    """
    allowed = bool(
        risk_pre.passed
        and (risk_post is None or risk_post.passed)
        and approval_status in _ALLOWING_APPROVAL_STATUSES
    )
    return PolicyVerdict(
        verdict_id=str(uuid4()),
        intent_id=intent_id,
        risk_pre=risk_pre,
        sizing=sizing,
        risk_post=risk_post,
        approval_status=approval_status,
        allowed=allowed,
    )
