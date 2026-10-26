from __future__ import annotations

import math

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.regime_mean_reversion import build_regime_mr_hypotheses
from sigforge.layer7_evolution.research.regime_threshold_calibration import (
    calibrate_regime_thresholds,
    run_threshold_calibration_cell,
)


def _bars(n: int, *, vol: float = 0.02) -> list[OHLCVBar]:
    bars = []
    price = 100.0
    for i in range(n):
        shock = math.sin(i / 3.0) * price * vol
        close = price + shock
        bars.append(
            OHLCVBar(
                timestamp=1780000000000 + i * 3600_000,
                open=price,
                high=max(price, close) * 1.001,
                low=min(price, close) * 0.999,
                close=close,
                volume=1000.0,
            )
        )
        price = close
    return bars


def test_calibrate_regime_thresholds_returns_floats() -> None:
    bars = _bars(300, vol=0.02)
    vol_thr, trend_thr = calibrate_regime_thresholds(bars)
    assert vol_thr > 0
    assert trend_thr > 0
    assert vol_thr != 0.035 or trend_thr != 0.02  # data-derived, not the default


def test_calibration_is_data_dependent() -> None:
    calm = calibrate_regime_thresholds(_bars(300, vol=0.005))
    wild = calibrate_regime_thresholds(_bars(300, vol=0.05))
    assert wild[0] > calm[0]  # higher-vol IS -> higher calibrated vol threshold


def test_run_wave2d_cell_reports_baseline_vs_calibrated() -> None:
    hyp = [h for h in build_regime_mr_hypotheses(horizon=6, symbols=("A/USDT",), timeframe="1h", research_window="2026/2026") if h.hypothesis_id == "W2A-MR-RANG-L"][0]
    bars = _bars(500, vol=0.02)
    funding = [0.0001] * len(bars)
    baseline = run_threshold_calibration_cell(
        hypothesis=hyp, bars_by_symbol={"A/USDT": bars}, funding_by_symbol={"A/USDT": funding}, bar_hours=1,
        thresholds=(0.035, 0.02), base_cost_bps=18.1, block_timestamps=24,
    )
    calibrated = run_threshold_calibration_cell(
        hypothesis=hyp, bars_by_symbol={"A/USDT": bars}, funding_by_symbol={"A/USDT": funding}, bar_hours=1,
        thresholds=calibrate_regime_thresholds(bars), base_cost_bps=18.1, block_timestamps=24,
    )
    for cell in (baseline, calibrated):
        assert cell["certified"] is False
        assert cell["venue_cost_verified"] is False
        assert "regime_distribution" in cell["oos"]
        assert "cost_stressed_oos" in cell
        assert "degraded_oos" in cell
