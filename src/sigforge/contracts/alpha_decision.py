"""AlphaDecision domain contract (Phase AL-3.1).

Decision object produced by the Alpha Decision Gateway from alpha
recommendations. Carries evidence, normalized allocation, reason codes and a
lifecycle status. The gateway and downstream layers are deterministic
validation / recommendation only: nothing here calls OMS / exchange / safety /
truth, and nothing auto-approves or auto-executes.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class AlphaDecisionStatus(str, Enum):
    DRAFT = "draft"
    VALIDATED = "validated"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


_TRANSITIONS: dict[AlphaDecisionStatus, set[AlphaDecisionStatus]] = {
    AlphaDecisionStatus.DRAFT: {
        AlphaDecisionStatus.VALIDATED,
        AlphaDecisionStatus.REJECTED,
        AlphaDecisionStatus.EXPIRED,
    },
    AlphaDecisionStatus.VALIDATED: {
        AlphaDecisionStatus.APPROVED,
        AlphaDecisionStatus.REJECTED,
        AlphaDecisionStatus.EXPIRED,
    },
    AlphaDecisionStatus.APPROVED: set(),
    AlphaDecisionStatus.REJECTED: set(),
    AlphaDecisionStatus.EXPIRED: set(),
}


def can_transition(
    current: AlphaDecisionStatus,
    target: AlphaDecisionStatus,
) -> bool:
    """True when the alpha decision lifecycle allows current -> target."""

    return target in _TRANSITIONS.get(current, set())


def transition(
    current: AlphaDecisionStatus,
    target: AlphaDecisionStatus,
) -> AlphaDecisionStatus:
    """Validate and return the target status; raises on illegal transition."""

    if not can_transition(current, target):
        raise ValueError(
            f"invalid alpha decision transition "
            f"{current.value!r} -> {target.value!r}"
        )
    return target


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


class AlphaDecision(BaseModel):
    """Validated alpha decision object (recommendation / deterministic only)."""

    decision_id: str
    strategy_id: str
    symbol: str
    direction: Literal["long", "short"] = "long"
    alpha_score: float | None = None
    regime_context: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0)
    recommended_allocation: dict[str, float] = Field(default_factory=dict)
    risk_budget: dict[str, Any] = Field(default_factory=dict)
    reason_codes: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    approval_required: bool = True
    status: AlphaDecisionStatus = AlphaDecisionStatus.DRAFT
    timestamp: datetime = Field(default_factory=_now_utc)
    valid_until: datetime | None = None

    def with_status(self, target: AlphaDecisionStatus) -> "AlphaDecision":
        """Return a copy with an allowed status transition applied."""

        transition(self.status, target)
        return self.model_copy(update={"status": target})
