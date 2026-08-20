from __future__ import annotations

from decimal import Decimal

from sigforge.layer7_evolution.alpha.canonical_cost import (
    LegExecution,
    TradingCost,
    expected_round_trip_cost,
    funding_cost_bps,
    net_edge_bps,
    realized_round_trip_cost,
)


def _complete_cost() -> TradingCost:
    return TradingCost(
        fee_bps=Decimal("10"),
        spread_bps=Decimal("2"),
        slippage_bps=Decimal("4"),
        impact_bps=Decimal("1"),
        funding_bps=Decimal("0"),
        precision_bps=Decimal("1"),
    )


def test_complete_cost_total_is_sum() -> None:
    cost = _complete_cost()
    assert cost.total_bps == Decimal("18")
    assert cost.is_complete() is True


def test_unknown_component_makes_total_unknown() -> None:
    cost = TradingCost(
        fee_bps=Decimal("10"),
        spread_bps=None,
        slippage_bps=Decimal("4"),
        impact_bps=Decimal("1"),
        funding_bps=Decimal("0"),
        precision_bps=Decimal("1"),
    )
    assert cost.total_bps is None
    assert cost.is_complete() is False


def test_net_edge_unknown_when_cost_unknown() -> None:
    cost = TradingCost(
        fee_bps=Decimal("10"), spread_bps=None, slippage_bps=None,
        impact_bps=None, funding_bps=None, precision_bps=None,
    )
    assert net_edge_bps(Decimal("30"), cost) is None


def test_net_edge_subtracts_total_cost() -> None:
    cost = _complete_cost()
    assert net_edge_bps(Decimal("30"), cost) == Decimal("12")


def test_funding_long_pays_short_receives() -> None:
    rate = Decimal("0.0001")  # 1 bp per settlement
    long_cost = funding_cost_bps(rate, Decimal("1"), "long")
    short_cost = funding_cost_bps(rate, Decimal("1"), "short")
    assert long_cost == Decimal("1")
    assert short_cost == Decimal("-1")


def test_funding_unknown_rate_is_unknown() -> None:
    assert funding_cost_bps(None, Decimal("1"), "long") is None


def test_one_leg_fee_is_doubled_for_round_trip() -> None:
    cost = expected_round_trip_cost(
        one_leg_fee_bps=Decimal("5"),
        one_leg_spread_bps=Decimal("1"),
        one_leg_slippage_bps=Decimal("2"),
        one_leg_impact_bps=Decimal("0"),
        funding_bps=Decimal("0"),
        precision_bps=Decimal("1"),
    )
    assert cost.fee_bps == Decimal("10")
    assert cost.spread_bps == Decimal("2")
    assert cost.slippage_bps == Decimal("4")
    assert cost.total_bps == Decimal("17")


def test_realized_slippage_from_benchmark() -> None:
    leg = LegExecution(
        fill_price=Decimal("101"),
        benchmark_price=Decimal("100"),
        fee_usdt=Decimal("1"),
        notional_usdt=Decimal("1000"),
    )
    assert leg.slippage_bps() == Decimal("100")  # 1% = 100 bps
    assert leg.fee_bps() == Decimal("10")  # 1/1000 = 10 bps


def test_realized_cost_without_benchmark_has_unknown_slippage() -> None:
    entry = LegExecution(
        fill_price=Decimal("100"), benchmark_price=None,
        fee_usdt=Decimal("1"), notional_usdt=Decimal("1000"),
    )
    exit_ = LegExecution(
        fill_price=Decimal("101"), benchmark_price=None,
        fee_usdt=Decimal("1"), notional_usdt=Decimal("1000"),
    )
    cost = realized_round_trip_cost(entry, exit_, funding_bps=Decimal("0"), precision_bps=Decimal("1"))
    assert cost.slippage_bps is None
    assert cost.total_bps is None
