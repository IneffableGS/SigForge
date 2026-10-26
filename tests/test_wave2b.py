from __future__ import annotations

import math

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.regime_mean_reversion import (
    PanelTrade,
    build_regime_mr_hypotheses,
)
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import (
    scenario_base_cost_bps,
    time_block_bootstrap_mean_ci,
    run_cost_sensitivity_cell,
)


def _bars(n: int, slope: float = 0.0) -> list[OHLCVBar]:
    bars = []
    price = 100.0
    for i in range(n):
        price += slope
        bars.append(
            OHLCVBar(
                timestamp=1780000000000 + i * 4 * 3600_000,
                open=price,
                high=price * 1.001,
                low=price * 0.999,
                close=price,
                volume=1000.0,
            )
        )
    return bars


def _ranging_extreme_bars(n: int) -> list[OHLCVBar]:
    """Flat, then a shallow <0.6% decline (RSI ~0), then flat.

    Under the canonical 20-bar momentum regime definition the |20-bar return|
    stays below 0.02 (ranging) while RSI(14) is extreme at the trough.
    """
    closes = [100.0] * 181
    closes.extend(100.0 - 0.6 * (k + 1) / 14.0 for k in range(14))  # -> 99.4
    closes.extend([99.4] * (n - len(closes)))
    bars = []
    prev = closes[0]
    for i, close in enumerate(closes[:n]):
        bars.append(
            OHLCVBar(
                timestamp=1780000000000 + i * 4 * 3600_000,
                open=prev,
                high=max(prev, close) * 1.001,
                low=min(prev, close) * 0.999,
                close=close,
                volume=1000.0,
            )
        )
        prev = close
    return bars


def _trades(net_values: list[float]) -> list[PanelTrade]:
    return [
        PanelTrade(
            symbol="A",
            timestamp=i,
            direction=1,
            regime="ranging",
            gross_bps=v,
            net_bps=v,
            mae_bps=1.0,
        )
        for i, v in enumerate(net_values)
    ]


def test_block_bootstrap_keeps_variance_when_block_adapts() -> None:
    trades = _trades([1.0, 2.0, 3.0])
    low, mean, high = time_block_bootstrap_mean_ci(trades, block_size=10, seed=0)
    assert mean == 2.0
    assert low <= mean <= high
    assert low < high  # adaptive block keeps variance instead of degenerating


def test_single_timestamp_is_degenerate() -> None:
    trades = _trades([5.0])
    low, mean, high = time_block_bootstrap_mean_ci(trades, block_size=6, seed=0)
    assert (low, mean, high) == (5.0, 5.0, 5.0)


def test_block_bootstrap_ci_contains_mean() -> None:
    trades = _trades([float(i) for i in range(1, 31)])
    low, mean, high = time_block_bootstrap_mean_ci(trades, block_size=4, seed=1)
    assert low <= mean <= high
    assert mean == 15.5


def test_scenario_cost_increases_with_spread() -> None:
    c_low = scenario_base_cost_bps(0.5)
    c_high = scenario_base_cost_bps(8.0)
    assert c_low < c_high
    assert c_low == 2 * (5 + 0.5 + 2) + 0.1
    assert c_high == 2 * (5 + 8.0 + 2) + 0.1


def test_run_wave2b_cell_never_certifies_and_higher_spread_lowers_net() -> None:
    hyp = [h for h in build_regime_mr_hypotheses(horizon=6, symbols=("A/USDT",), timeframe="4h", research_window="2026/2026") if h.hypothesis_id == "W2A-MR-RANG-L"][0]
    bars = _ranging_extreme_bars(300)
    funding = [0.0001] * 300
    low_spread = run_cost_sensitivity_cell(
        hypothesis=hyp,
        bars_by_symbol={"A/USDT": bars},
        funding_by_symbol={"A/USDT": funding},
        bar_hours=4,
        one_leg_spread_bps=0.5,
        block_size=6,
    )
    high_spread = run_cost_sensitivity_cell(
        hypothesis=hyp,
        bars_by_symbol={"A/USDT": bars},
        funding_by_symbol={"A/USDT": funding},
        bar_hours=4,
        one_leg_spread_bps=8.0,
        block_size=6,
    )
    assert low_spread["certified"] is False
    assert "SPREAD_UNKNOWN_FAIL_CLOSED" in low_spread["certification_reasons"]
    assert low_spread["venue_cost_verified"] is False
    assert low_spread["oos"]["sample_count"] > 0
    assert high_spread["oos"]["net_edge_bps"] is not None
    assert high_spread["oos"]["net_edge_bps"] < low_spread["oos"]["net_edge_bps"]


def test_run_wave2b_cell_fails_closed_on_unknown_funding() -> None:
    hyp = [h for h in build_regime_mr_hypotheses(horizon=6, symbols=("A/USDT",), timeframe="4h", research_window="2026/2026") if h.hypothesis_id == "W2A-MR-RANG-L"][0]
    bars = _bars(300, slope=0.0)
    funding = [None] * 300  # UNKNOWN funding -> fail closed
    cell = run_cost_sensitivity_cell(
        hypothesis=hyp,
        bars_by_symbol={"A/USDT": bars},
        funding_by_symbol={"A/USDT": funding},
        bar_hours=4,
        one_leg_spread_bps=2.0,
        block_size=6,
    )
    assert cell["oos"]["sample_count"] == 0
    assert cell["certified"] is False
