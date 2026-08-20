from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class RiskBudgetSizingInputs:
    equity_usdt: Decimal
    risk_budget_pct: Decimal
    stop_distance_pct: Decimal
    price: Decimal
    volatility: Decimal | None = None
    liquidity_usdt: Decimal | None = None
    max_position_usdt: Decimal | None = None
    max_loss_usdt: Decimal | None = None
    max_portfolio_exposure_usdt: Decimal | None = None
    current_portfolio_exposure_usdt: Decimal = Decimal("0")
    allowed_leverage: int = 1
    liquidity_cap_pct: Decimal = Decimal("0.05")
    volatility_scalar: Decimal = Decimal("1")


@dataclass(frozen=True)
class RiskBudgetSizingResult:
    risk_budget_usdt: Decimal
    position_notional_usdt: Decimal
    quantity: Decimal
    effective_leverage: Decimal
    stop_loss_usdt: Decimal
    limiting_constraint: str | None
    rejected: bool = False
    rejection_reason: str | None = None


def risk_budget_position_size(inputs: RiskBudgetSizingInputs) -> RiskBudgetSizingResult:
    """Risk-budget sizing:

    risk_budget = equity * risk_budget_pct
    base_notional = risk_budget / stop_distance  (a stop-out loses risk_budget)
    final_notional = min(base_notional, volatility/liquidity/position/loss/
                         exposure/leverage caps)

    UNKNOWN/zero inputs fail closed. LONG and SHORT use the same notional.
    """
    if inputs.equity_usdt <= 0:
        return RiskBudgetSizingResult(
            Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
            None, True, "INSUFFICIENT_EQUITY",
        )
    if inputs.risk_budget_pct <= 0:
        return RiskBudgetSizingResult(
            Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
            None, True, "INVALID_RISK_BUDGET",
        )
    if inputs.stop_distance_pct <= 0:
        return RiskBudgetSizingResult(
            Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
            None, True, "INVALID_STOP_DISTANCE",
        )
    if inputs.price <= 0:
        return RiskBudgetSizingResult(
            Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
            None, True, "INVALID_PRICE",
        )

    risk_budget = inputs.equity_usdt * inputs.risk_budget_pct
    notional = risk_budget / inputs.stop_distance_pct
    constraint = "risk_budget"

    def cap(value: Decimal, name: str) -> None:
        nonlocal notional, constraint
        if value is not None and value > 0 and value < notional:
            notional = value
            constraint = name

    if inputs.volatility is not None and inputs.volatility > 0:
        vol_cap = risk_budget / (inputs.volatility_scalar * inputs.volatility)
        cap(vol_cap, "volatility")

    if inputs.liquidity_usdt is not None and inputs.liquidity_usdt > 0:
        cap(inputs.liquidity_usdt * inputs.liquidity_cap_pct, "liquidity")

    cap(inputs.max_position_usdt, "max_position")

    if inputs.max_loss_usdt is not None and inputs.max_loss_usdt > 0:
        cap(inputs.max_loss_usdt / inputs.stop_distance_pct, "max_loss")

    if inputs.max_portfolio_exposure_usdt is not None:
        remaining = inputs.max_portfolio_exposure_usdt - inputs.current_portfolio_exposure_usdt
        if remaining <= 0:
            return RiskBudgetSizingResult(
                risk_budget, Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
                "portfolio_exposure", True, "PORTFOLIO_EXPOSURE_EXCEEDED",
            )
        cap(remaining, "portfolio_exposure")

    lev_cap = inputs.equity_usdt * Decimal(inputs.allowed_leverage)
    cap(lev_cap, "leverage")

    if notional <= 0:
        return RiskBudgetSizingResult(
            risk_budget, Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"),
            constraint, True, "POSITION_TOO_SMALL",
        )

    quantity = notional / inputs.price
    effective_leverage = notional / inputs.equity_usdt
    stop_loss = notional * inputs.stop_distance_pct
    return RiskBudgetSizingResult(
        risk_budget_usdt=risk_budget,
        position_notional_usdt=notional,
        quantity=quantity,
        effective_leverage=effective_leverage,
        stop_loss_usdt=stop_loss,
        limiting_constraint=constraint,
    )
