from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class RiskVerdict(BaseModel):
    stage: Literal["PRE", "POST"]
    passed: bool
    reason_codes: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    constraints: dict[str, Any] = Field(default_factory=dict)


class PortfolioSizingResult(BaseModel):
    target_size_pct: Decimal | None = None
    authorized_quantity: Decimal | None = None
    notional: Decimal | None = None
    leverage_cap: int | None = Field(default=None, ge=1)
    method: str
    # WP-05: bound ExecutionQuote.quote_id for audit when execution_quote_v0 ON.
    quote_id: str | None = None


class PolicyVerdictPartial(BaseModel):
    """M1 局部裁决，禁止空证据放行。状态机 M1 不做。"""

    partial_id: str
    intent_id: str
    risk_pre: RiskVerdict | None = None
    approval_status: Literal[
        "not_required", "pending", "confirmed", "rejected", "expired"
    ] = "not_required"
    allowed: bool = False

    @model_validator(mode="after")
    def require_passing_pre_risk_for_allow(self) -> "PolicyVerdictPartial":
        if self.allowed and (self.risk_pre is None or not self.risk_pre.passed):
            raise ValueError("allowed=True requires passing risk_pre evidence")
        return self


class PolicyVerdict(BaseModel):
    """完整 Policy 形态由 M3 填满。状态机 M1 不做。"""

    verdict_id: str
    intent_id: str
    risk_pre: RiskVerdict
    sizing: PortfolioSizingResult | None = None
    risk_post: RiskVerdict | None = None
    approval_status: Literal[
        "not_required", "pending", "confirmed", "rejected", "expired"
    ] = "not_required"
    allowed: bool
