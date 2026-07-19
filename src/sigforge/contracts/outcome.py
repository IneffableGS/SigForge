from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel

from sigforge.contracts.outcome_lifecycle import (
    OutcomeLifecycleState,
    can_transition,
)

__all__ = [
    "Outcome",
    "OutcomeLifecycleState",
    "can_transition",
]


class Outcome(BaseModel):
    """多维结果合同。审计生命周期见 OutcomeLifecycleState（flag 门控）。"""

    outcome_id: str
    correlation_id: str | None = None
    intent_id: str | None = None
    order_id: str | None = None
    prediction_ref: str | None = None
    pnl_usdt: Decimal | None = None
    pnl_pct: Decimal | None = None
    success: bool | None = None
    message: str = ""
    market_regime: str = ""
    prediction_accuracy: float | None = None
    alpha_quality: float | None = None
    risk_decision_quality: float | None = None
    execution_quality: float | None = None
    lifecycle: OutcomeLifecycleState | None = None
