from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.hypotheses import (
    builtin_hypotheses,
)
from sigforge.layer7_evolution.research.validation import (
    default_trading_cost_bps,
    load_funding_aligned,
    load_sol_bars,
    run_hypothesis_validation,
)


def _bars(n: int, slope: float = 0.0) -> list[OHLCVBar]:
    bars = []
    price = 100.0
    for i in range(n):
        price += slope
        bars.append(
            OHLCVBar(
                timestamp=i * 3600_000,
                open=price,
                high=price * 1.001,
                low=price * 0.999,
                close=price,
                volume=1000.0,
            )
        )
    return bars


def _always_long(bars, aux, index: int) -> int:
    return 1


@pytest.mark.skipif(
    not Path("data/production_alpha/sol_usdt/raw/klines_1h.csv").exists(),
    reason="requires local SOL bars dataset (gitignored; absent in fresh CI checkout)",
)
def test_load_sol_bars_real_dataset() -> None:
    bars = load_sol_bars()
    assert len(bars) > 40000
    ts = [b.timestamp for b in bars]
    assert ts == sorted(ts)
    assert all(b.close > 0 for b in bars)


@pytest.mark.skipif(
    not Path("data/production_alpha/sol_usdt/raw/klines_1h.csv").exists(),
    reason="requires local SOL bars dataset (gitignored; absent in fresh CI checkout)",
)
def test_load_funding_aligned_matches_bars() -> None:
    bars = load_sol_bars()
    funding = load_funding_aligned(bars)
    assert len(funding) == len(bars)


def test_default_cost_is_positive_and_horizon_monotonic() -> None:
    c6 = default_trading_cost_bps(6)
    c12 = default_trading_cost_bps(12)
    assert c6 > 0
    assert c12 > c6


def test_run_hypothesis_validation_reports_uncertified_for_flat_market() -> None:
    hypothesis, _ = builtin_hypotheses()[0]  # momentum, both directions
    evidence = run_hypothesis_validation(
        hypothesis=hypothesis,
        signal_fn=_always_long,
        bars=_bars(500, slope=0.0),
        aux={},
        cost_bps=default_trading_cost_bps(hypothesis.prediction_horizon),
    )
    assert evidence.sample_count > 0
    assert evidence.net_ci_low_bps is not None
    assert evidence.certified is False
    assert any(r.startswith("CI_BELOW_THRESHOLD") or r == "NEGATIVE_NET_EDGE" for r in evidence.certification_reasons)


def test_mask_fail_closed_when_all_trades_blocked() -> None:
    hypothesis, _ = builtin_hypotheses()[0]
    evidence = run_hypothesis_validation(
        hypothesis=hypothesis,
        signal_fn=_always_long,
        bars=_bars(500, slope=1.0),
        aux={},
        cost_bps=default_trading_cost_bps(hypothesis.prediction_horizon),
        mask=[0] * 500,
    )
    assert evidence.oos_result.sample_count == 0
    assert evidence.net_ci_low_bps is None
    assert evidence.certified is False
