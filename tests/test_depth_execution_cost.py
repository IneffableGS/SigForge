"""OI-06 extension: average price impact of sweeping a cumulative depth curve."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "research" / "depth_execution_cost.py"


def _load():
    spec = importlib.util.spec_from_file_location("depth_execution_cost_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_average_impact_on_a_linear_curve():
    mod = _load()
    curve = [(0.0, 0.0), (0.2, 1_000.0), (1.0, 5_000.0), (2.0, 10_000.0)]
    # inside the first segment pct grows linearly with notional: mean = half of the end pct
    assert mod.average_impact_pct(curve, 500.0) == pytest.approx(0.05)
    assert mod.average_impact_pct(curve, 1_000.0) == pytest.approx(0.1)
    # across segments: (0.1*1000 + (0.2+0.6)/2*2000) / 3000
    assert mod.average_impact_pct(curve, 3_000.0) == pytest.approx((100 + 800) / 3000)
    assert mod.average_impact_pct(curve, 20_000.0) is None
    assert mod.average_impact_pct(curve, 0.0) == 0.0


def test_estimate_round_trip_adds_spread_fees_and_both_sides():
    mod = _load()
    curve = [(0.0, 0.0), (0.2, 1_000.0), (1.0, 5_000.0), (2.0, 10_000.0)]
    out = mod.estimate("X", [(curve, curve)], half_spread=1.0, notional=500.0, taker_bps=5.0)
    # 2 x (1 + 5) + 2 x 0.05 % = 12 + 10 bps
    assert out["round_trip_bps_median"] == pytest.approx(22.0)
    assert mod.estimate("X", [(curve, curve)], 1.0, 50_000.0, 5.0)["beyond_2pct"] == 1
