from __future__ import annotations

from decimal import Decimal

from sigforge.layer7_evolution.alpha.trade_attribution import (
    TradeAttributionInputs,
    compute_trade_attribution,
)


def _inputs(**overrides) -> TradeAttributionInputs:
    base = dict(
        strategy_id="s1",
        candidate_id="cand-1",
        evidence_id="ev-1",
        model_version="v1",
        feature_version="v1",
        regime="trending",
        horizon=6,
        direction="long",
        entry_price=Decimal("100"),
        exit_price=Decimal("102"),
        quantity=Decimal("1"),
        entry_fee_usdt=Decimal("0.05"),
        exit_fee_usdt=Decimal("0.05"),
        funding_usdt=Decimal("0"),
        slippage_bps=Decimal("0"),
        expected_gross_edge_bps=Decimal("40"),
        is_operational=False,
    )
    base.update(overrides)
    return TradeAttributionInputs(**base)


def test_long_gross_and_net_pnl() -> None:
    a = compute_trade_attribution(_inputs())
    assert a.gross_pnl_usdt == Decimal("2")
    assert a.fee_usdt == Decimal("0.10")
    assert a.total_cost_usdt == Decimal("0.10")
    assert a.net_pnl_usdt == Decimal("1.90")
    assert a.gross_alpha_bps == Decimal("200")  # 2/100 = 200 bps
    assert a.is_strategy_alpha is True


def test_short_pnl_is_symmetric() -> None:
    a = compute_trade_attribution(_inputs(direction="short", entry_price=Decimal("102"), exit_price=Decimal("100")))
    assert a.gross_pnl_usdt == Decimal("2")


def test_unknown_fee_makes_cost_and_net_unknown() -> None:
    a = compute_trade_attribution(_inputs(entry_fee_usdt=None, exit_fee_usdt=None))
    assert a.total_cost_usdt is None
    assert a.net_pnl_usdt is None
    assert a.net_alpha_bps is None


def test_operational_trade_is_not_strategy_alpha() -> None:
    a = compute_trade_attribution(_inputs(is_operational=True))
    assert a.is_strategy_alpha is False


def test_funding_is_included_in_cost() -> None:
    a = compute_trade_attribution(
        _inputs(funding_usdt=Decimal("0.03"), slippage_bps=Decimal("0"))
    )
    assert a.total_cost_usdt == Decimal("0.13")


def test_unknown_slippage_makes_total_cost_unknown() -> None:
    # fee and funding are known, but slippage is UNKNOWN: total cost must stay
    # UNKNOWN (never a partial sum, never zero).
    a = compute_trade_attribution(_inputs(slippage_bps=None))
    assert a.slippage_bps is None
    assert a.total_cost_usdt is None
    assert a.net_pnl_usdt is None
