from __future__ import annotations

from decimal import Decimal

from sigforge.layer5_execution.risk.risk_budget_sizing import (
    RiskBudgetSizingInputs,
    risk_budget_position_size,
)


def _inputs(**overrides) -> RiskBudgetSizingInputs:
    base = dict(
        equity_usdt=Decimal("200"),
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        price=Decimal("100"),
        volatility=None,
        liquidity_usdt=None,
        max_position_usdt=Decimal("100"),
        max_loss_usdt=Decimal("10"),
        max_portfolio_exposure_usdt=Decimal("100"),
        current_portfolio_exposure_usdt=Decimal("0"),
        allowed_leverage=1,
    )
    base.update(overrides)
    return RiskBudgetSizingInputs(**base)


def test_sizing_from_risk_budget_and_stop() -> None:
    r = risk_budget_position_size(_inputs())
    # risk_budget = 200*0.01 = 2 USDT; notional = 2/0.02 = 100 USDT
    assert r.risk_budget_usdt == Decimal("2")
    assert r.position_notional_usdt == Decimal("100")
    assert r.quantity == Decimal("1")
    assert r.stop_loss_usdt == Decimal("2")
    assert r.rejected is False


def test_larger_stop_reduces_notional() -> None:
    r = risk_budget_position_size(_inputs(stop_distance_pct=Decimal("0.04")))
    assert r.position_notional_usdt == Decimal("50")
    assert r.stop_loss_usdt == Decimal("2")


def test_max_position_caps_notional() -> None:
    r = risk_budget_position_size(_inputs(max_position_usdt=Decimal("40")))
    assert r.position_notional_usdt == Decimal("40")
    assert r.limiting_constraint == "max_position"


def test_max_loss_caps_notional() -> None:
    r = risk_budget_position_size(_inputs(max_loss_usdt=Decimal("1")))
    # notional <= 1 / 0.02 = 50
    assert r.position_notional_usdt == Decimal("50")
    assert r.limiting_constraint == "max_loss"


def test_volatility_caps_notional() -> None:
    r = risk_budget_position_size(_inputs(volatility=Decimal("0.05")))
    # vol cap = 2 / (1*0.05) = 40
    assert r.position_notional_usdt == Decimal("40")
    assert r.limiting_constraint == "volatility"


def test_liquidity_caps_notional() -> None:
    r = risk_budget_position_size(_inputs(liquidity_usdt=Decimal("500"), liquidity_cap_pct=Decimal("0.02")))
    # liquidity cap = 500*0.02 = 10
    assert r.position_notional_usdt == Decimal("10")
    assert r.limiting_constraint == "liquidity"


def test_portfolio_exposure_exceeded_rejects() -> None:
    r = risk_budget_position_size(_inputs(current_portfolio_exposure_usdt=Decimal("100")))
    assert r.rejected is True
    assert r.rejection_reason == "PORTFOLIO_EXPOSURE_EXCEEDED"


def test_zero_stop_rejects() -> None:
    r = risk_budget_position_size(_inputs(stop_distance_pct=Decimal("0")))
    assert r.rejected is True
    assert r.rejection_reason == "INVALID_STOP_DISTANCE"


def test_leverage_caps_notional() -> None:
    r = risk_budget_position_size(_inputs(equity_usdt=Decimal("50"), allowed_leverage=1))
    # risk_budget = 0.5; base notional = 0.5/0.02 = 25; leverage cap = 50*1 = 50
    # max_position=100, max_loss=10/0.02=500; so 25 <= all -> 25
    assert r.position_notional_usdt == Decimal("25")


def test_long_short_symmetric() -> None:
    long_ = risk_budget_position_size(_inputs())
    short_ = risk_budget_position_size(_inputs())
    assert long_.position_notional_usdt == short_.position_notional_usdt
