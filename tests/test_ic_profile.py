from __future__ import annotations

import math

import pytest

from sigforge.layer2_factor.ic_profile import (
    MIN_DECAY_HORIZONS,
    MIN_PERCENTILE_SAMPLES,
    horizon_half_life,
    horizon_hours,
    value_percentiles,
)


def test_half_life_recovered_from_exponential_decay():
    ic = {f"{t}h": 0.1 * math.exp(-math.log(2) * t / 8) for t in (1, 4, 12, 24)}
    res = horizon_half_life(ic)
    assert res.reason is None
    assert res.half_life_hours is not None
    assert abs(res.half_life_hours - 8) / 8 < 0.1
    assert res.points == 4


def test_increasing_ic_is_persistent():
    res = horizon_half_life({"1h": 0.01, "4h": 0.02, "12h": 0.04})
    assert res.half_life_hours == -1.0
    assert res.reason is None


def test_two_horizons_insufficient():
    assert MIN_DECAY_HORIZONS == 3
    res = horizon_half_life({"1h": 0.1, "4h": 0.05})
    assert res.half_life_hours is None
    assert res.reason == "INSUFFICIENT_HORIZONS"


def test_zero_and_nonfinite_do_not_count():
    res = horizon_half_life({"1h": 0.1, "4h": 0.0, "12h": float("nan")})
    assert res.half_life_hours is None
    assert res.reason == "INSUFFICIENT_HORIZONS"


def test_mixed_signs():
    res = horizon_half_life({"1h": 0.1, "4h": -0.05, "12h": 0.02})
    assert res.half_life_hours is None
    assert res.reason == "SIGN_FLIP"


def test_horizon_hours():
    assert horizon_hours("1d") == 24
    assert horizon_hours("15m") == 0.25
    assert horizon_hours("4h") == 4
    with pytest.raises(ValueError):
        horizon_hours("x")


def test_percentiles():
    assert MIN_PERCENTILE_SAMPLES == 20
    p = value_percentiles([float(i) for i in range(1, 101)])
    assert p is not None
    assert p["p50"] == pytest.approx(50.5)
    assert p["p5"] == pytest.approx(5.95)
    assert p["min"] == 1 and p["max"] == 100
    assert set(p) == {"p5", "p25", "p50", "p75", "p95", "min", "max"}


def test_percentiles_insufficient_and_nonfinite():
    assert value_percentiles([float(i) for i in range(19)]) is None
    vals = [float(i) for i in range(20)] + [float("nan"), float("inf")]
    p = value_percentiles(vals)
    assert p is not None and p["max"] == 19
    assert value_percentiles([float(i) for i in range(19)] + [float("nan")]) is None
