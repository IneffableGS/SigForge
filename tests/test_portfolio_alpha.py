import pytest

from sigforge.application.factory import build_app
from sigforge.layer2_factor.schema import FactorRow
from sigforge.layer5_execution.bridge.whitelist import build_whitelist_snapshot
from sigforge.layer7_evolution.alpha.portfolio import (
    build_portfolio_alpha_summary,
    portfolio_alpha_to_dict,
)


def _seed_live_alpha(ledger, symbol: str, alpha_bps: float, excess: float) -> None:
    ledger.append(
        trace_id="t1",
        symbol=symbol,
        kind="live_alpha",
        regime="trend",
        payload={
            "alpha_bps": alpha_bps,
            "excess_alpha_bps": excess,
            "benchmark_bps": alpha_bps - excess,
        },
    )


def test_portfolio_alpha_weighted_excess(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    ledger = sf.evaluation_ledger
    assert ledger is not None

    _seed_live_alpha(ledger, "BTC/USDT", 20.0, 5.0)
    _seed_live_alpha(ledger, "ETH/USDT", 10.0, -2.0)

    wl = build_whitelist_snapshot(
        [
            FactorRow(symbol="BTC/USDT", factors={}, composite_score=0.8),
            FactorRow(symbol="ETH/USDT", factors={}, composite_score=0.2),
        ],
        profile="live_alpha",
        timeframe="1h",
        max_positions=2,
    )

    summary = build_portfolio_alpha_summary(
        ledger,
        whitelist=wl,
        benchmark_return_bps=8.0,
        factor_panel={
            "BTC/USDT": {"return_7d": 0.3, "funding_rate": 0.01},
            "ETH/USDT": {"return_7d": 0.1, "funding_rate": 0.02},
        },
        profile_weights={"return_7d": 0.6, "funding_rate": 0.4},
    )
    payload = portfolio_alpha_to_dict(summary)

    assert summary.symbol_count == 2
    assert summary.weighting == "score"
    assert summary.mean_alpha_bps is not None
    assert summary.excess_alpha_bps is not None
    assert len(payload["factor_attribution"]) == 2
    assert payload["per_symbol"][0]["symbol"] == "BTC/USDT"


def test_portfolio_alpha_empty_ledger(tmp_path):
    sf = build_app("paper", data_dir=tmp_path / "data", with_execution=False, static_data=True)
    ledger = sf.evaluation_ledger
    assert ledger is not None
    summary = build_portfolio_alpha_summary(ledger, benchmark_return_bps=5.0)
    assert summary.symbol_count == 0
    assert summary.message
