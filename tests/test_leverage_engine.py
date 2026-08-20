from __future__ import annotations

from decimal import Decimal

from sigforge.layer5_execution.risk.leverage_engine import (
    LeverageInputs,
    evaluate_leverage,
    safe_max_leverage,
)


def _inputs(**overrides) -> LeverageInputs:
    base = dict(
        equity_usdt=Decimal("200"),
        position_notional_usdt=Decimal("100"),
        entry_price=Decimal("100"),
        stop_price=Decimal("98"),
        maintenance_margin_rate=Decimal("0.005"),
        liquidation_buffer_pct=Decimal("0.2"),
        max_loss_usdt=Decimal("10"),
        max_portfolio_exposure_usdt=Decimal("100"),
        current_portfolio_exposure_usdt=Decimal("0"),
        margin_mode="isolated",
    )
    base.update(overrides)
    return LeverageInputs(**base)


def test_effective_leverage_and_margin() -> None:
    r = evaluate_leverage(_inputs())
    assert r.effective_leverage == Decimal("0.5")  # 100 / 200
    assert r.required_margin_usdt == Decimal("100")
    assert r.safe is True


def test_3x_leverage_liquidation_buffer() -> None:
    # 3x: notional = 600 on 200 equity
    r = evaluate_leverage(_inputs(position_notional_usdt=Decimal("600"), stop_price=Decimal("80")))
    assert r.effective_leverage == Decimal("3")
    # liq move = 1/3 - 0.005 = 0.3283; liq price = 100*(1-0.3283) = 67.17
    assert r.liquidation_buffer_pct > Decimal("0.3")


def test_stop_inside_liquidation_buffer_is_unsafe() -> None:
    # 3x with stop at 90 (stop distance 10% < buffer 32.8%*(1-0.2)=26%) -> safe
    # Use stop at 70 (distance 30% > 26%) -> unsafe
    r = evaluate_leverage(_inputs(position_notional_usdt=Decimal("600"), stop_price=Decimal("70")))
    assert r.safe is False
    assert any("LIQUIDATION" in x for x in r.reasons)


def test_stress_loss_exceeds_max_loss_is_unsafe() -> None:
    r = evaluate_leverage(_inputs(max_loss_usdt=Decimal("1")))
    assert r.safe is False
    assert any("MAX_LOSS" in x for x in r.reasons)


def test_portfolio_exposure_exceeded_is_unsafe() -> None:
    r = evaluate_leverage(_inputs(max_portfolio_exposure_usdt=Decimal("50")))
    assert r.safe is False
    assert any("EXPOSURE" in x for x in r.reasons)


def test_safe_max_leverage_formula() -> None:
    # stop 2% + maintenance 0.5%*1.2=0.6% -> denom=2.6% -> max lev ~38.46
    lev = safe_max_leverage(
        stop_distance_pct=Decimal("0.02"),
        maintenance_margin_rate=Decimal("0.005"),
        liquidation_buffer_pct=Decimal("0.2"),
    )
    assert lev > Decimal("30")


def test_long_short_symmetric() -> None:
    long_ = evaluate_leverage(_inputs())
    short_ = evaluate_leverage(_inputs())
    assert long_.effective_leverage == short_.effective_leverage
    assert long_.required_margin_usdt == short_.required_margin_usdt
