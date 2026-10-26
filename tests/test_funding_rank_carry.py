from __future__ import annotations

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.funding_rank_carry import (
    rank_buckets,
    run_funding_carry_cell,
)


def _bars_for_symbol(base: float, slope: float, n: int) -> list[OHLCVBar]:
    bars = []
    price = base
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


def test_rank_buckets_picks_negative_long_positive_short() -> None:
    cross = {"A": 0.0005, "B": -0.0004, "C": 0.0001, "D": -0.0002}
    long_syms, short_syms = rank_buckets(cross, k=1)
    assert long_syms == ["B"]
    assert short_syms == ["A"]


def test_run_funding_carry_cell_on_synthetic_panel() -> None:
    # 4 symbols, K=1. Symbol with most-negative funding rises (long profits);
    # symbol with most-positive funding falls (short profits).
    n = 300
    bars_by_symbol = {
        "A/USDT": _bars_for_symbol(100.0, 0.0, n),     # most positive funding
        "B/USDT": _bars_for_symbol(100.0, 0.05, n),     # most negative funding, rises
        "C/USDT": _bars_for_symbol(100.0, 0.0, n),
        "D/USDT": _bars_for_symbol(100.0, 0.0, n),
    }
    # funding: A most positive, B most negative, C/D middle, constant over time.
    funding_by_symbol = {
        "A/USDT": [0.0010] * n,
        "B/USDT": [-0.0010] * n,
        "C/USDT": [0.0001] * n,
        "D/USDT": [-0.0001] * n,
    }
    cell = run_funding_carry_cell(
        horizon=6,
        k=1,
        bars_by_symbol=bars_by_symbol,
        funding_by_symbol=funding_by_symbol,
        bar_hours=4,
        base_cost_bps=18.1,
        block_timestamps=6,
    )
    oos = cell["oos"]
    assert oos["portfolio"]["sample_count"] > 0
    # Portfolio gross must be positive because both legs profit.
    assert oos["portfolio"]["gross_alpha_bps"] > 0
    assert oos["long"]["gross_alpha_bps"] > 0
    assert oos["short"]["gross_alpha_bps"] > 0
    assert cell["certified"] is False
    assert "SPREAD_UNKNOWN_FAIL_CLOSED" in cell["certification_reasons"]


def test_unknown_funding_skips_rebalance_fail_closed() -> None:
    n = 300
    bars_by_symbol = {s: _bars_for_symbol(100.0, 0.0, n) for s in ("A/USDT", "B/USDT", "C/USDT", "D/USDT")}
    funding_by_symbol = {
        "A/USDT": [0.0010] * n,
        "B/USDT": [-0.0010] * n,
        "C/USDT": [0.0001] * n,
        "D/USDT": [None] * n,  # UNKNOWN funding -> every rebalance skipped
    }
    cell = run_funding_carry_cell(
        horizon=6,
        k=1,
        bars_by_symbol=bars_by_symbol,
        funding_by_symbol=funding_by_symbol,
        bar_hours=4,
        base_cost_bps=18.1,
        block_timestamps=6,
    )
    assert cell["oos"]["portfolio"]["sample_count"] == 0
    assert cell["certified"] is False
