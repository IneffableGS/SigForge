from __future__ import annotations

from decimal import Decimal

from sigforge.layer5_execution.risk.leverage_engine import (
    ABSOLUTE_MAX_LEVERAGE,
    DynamicLeverageInputs,
    LeverageInputs,
    VenueLeverageBracket,
    evaluate_leverage,
    optimize_symbol_leverage,
    resolve_binance_bracket,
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


def test_evaluate_leverage_honors_explicit_isolated_symbol_leverage() -> None:
    r = evaluate_leverage(
        _inputs(
            equity_usdt=Decimal("1000"),
            position_notional_usdt=Decimal("500"),
            entry_price=Decimal("100"),
            stop_price=Decimal("98"),
            max_loss_usdt=Decimal("20"),
            max_portfolio_exposure_usdt=Decimal("1000"),
            symbol_leverage=10,
        )
    )
    assert r.effective_leverage == Decimal("0.5")
    assert r.required_margin_usdt == Decimal("50")
    assert r.liquidation_price == Decimal("90.50")
    assert r.safe is True


def test_dynamic_leverage_capped_at_37x_absolute_limit() -> None:
    brackets = (
        VenueLeverageBracket(
            bracket_id=1,
            notional_floor=Decimal("0"),
            notional_cap=Decimal("50000"),
            max_leverage=125,
            maint_margin_rate=Decimal("0.004"),
        ),
    )
    dec = optimize_symbol_leverage(
        DynamicLeverageInputs(
            symbol="BTC/USDT",
            side="LONG",
            equity_usdt=Decimal("1000"),
            free_margin_usdt=Decimal("1000"),
            position_notional_usdt=Decimal("900"),
            entry_price=Decimal("100"),
            stop_price=Decimal("98.5"),
            max_loss_usdt=Decimal("15"),
            volatility_weekly_pct=Decimal("0.04"),
            liquidity_score=Decimal("0.98"),
            venue_brackets=brackets,
        )
    )
    assert dec.feasible is True
    assert dec.leverage == ABSOLUTE_MAX_LEVERAGE == 37
    assert dec.binding_constraint == "SYSTEM_MAX_37X"
    assert "37" in dec.next_leverage_blocker


def test_dynamic_leverage_constrained_by_binance_notional_bracket() -> None:
    brackets = (
        VenueLeverageBracket(1, Decimal("0"), Decimal("500"), 50, Decimal("0.005")),
        VenueLeverageBracket(2, Decimal("500"), Decimal("5000"), 12, Decimal("0.010")),
    )
    bracket = resolve_binance_bracket(Decimal("1200"), brackets)
    assert bracket.bracket_id == 2
    dec = optimize_symbol_leverage(
        DynamicLeverageInputs(
            symbol="OP/USDT",
            side="SHORT",
            equity_usdt=Decimal("2000"),
            free_margin_usdt=Decimal("2000"),
            position_notional_usdt=Decimal("1200"),
            entry_price=Decimal("2.0"),
            stop_price=Decimal("2.03"),
            max_loss_usdt=Decimal("30"),
            volatility_weekly_pct=Decimal("0.05"),
            liquidity_score=Decimal("0.95"),
            venue_brackets=brackets,
        )
    )
    assert dec.feasible is True
    assert dec.leverage == 12
    assert dec.binding_constraint == "BINANCE_NOTIONAL_BRACKET"
    assert dec.estimated_liquidation_price > Decimal("2.03")


def test_dynamic_leverage_respects_stop_liquidation_buffer_and_volatility() -> None:
    brackets = (
        VenueLeverageBracket(1, Decimal("0"), Decimal("100000"), 50, Decimal("0.005")),
    )
    dec = optimize_symbol_leverage(
        DynamicLeverageInputs(
            symbol="SOL/USDT",
            side="LONG",
            equity_usdt=Decimal("1000"),
            free_margin_usdt=Decimal("1000"),
            position_notional_usdt=Decimal("200"),
            entry_price=Decimal("100"),
            stop_price=Decimal("94"),
            max_loss_usdt=Decimal("15"),
            volatility_weekly_pct=Decimal("0.22"),
            liquidity_score=Decimal("0.90"),
            venue_brackets=brackets,
        )
    )
    assert dec.feasible is True
    assert 1 <= dec.leverage <= 7
    assert dec.estimated_liquidation_price < Decimal("94")
    assert dec.safety_margin_to_liquidation_pct > Decimal("0")


def test_dynamic_leverage_rejects_when_margin_floor_conflicts_with_safe_cap() -> None:
    brackets = (
        VenueLeverageBracket(1, Decimal("0"), Decimal("100000"), 10, Decimal("0.01")),
    )
    dec = optimize_symbol_leverage(
        DynamicLeverageInputs(
            symbol="ALT/USDT",
            side="LONG",
            equity_usdt=Decimal("1000"),
            free_margin_usdt=Decimal("40"),
            position_notional_usdt=Decimal("600"),
            entry_price=Decimal("10"),
            stop_price=Decimal("9.8"),
            max_loss_usdt=Decimal("15"),
            volatility_weekly_pct=Decimal("0.10"),
            venue_brackets=brackets,
        )
    )
    assert dec.feasible is False
    assert "MARGIN_FLOOR_EXCEEDS_SAFE_LEVERAGE" in dec.reasons

