"""Group-sequential evaluation (2026-11-04 unit amendment): O'Brien-Fleming alpha spending,
interim looks that leak nothing, early stop for efficacy or futility."""
from __future__ import annotations

import numpy as np
import pytest

from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.sequential_evaluation import (
    evaluate_sequential,
    obrien_fleming_boundaries,
)

FAST = dict(period_hours=0.01, block_size=1, n_boot=300)  # Sharpe condition never binding


def _periods(nets, cost=0.0):
    return [PanelTrade(symbol="portfolio", timestamp=1_700_000_000 + 3600 * i, direction=1, regime="all",
                       gross_bps=float(v) + cost, net_bps=float(v), mae_bps=None) for i, v in enumerate(nets)]


def test_single_look_boundary_equals_fixed_sample_z():
    assert obrien_fleming_boundaries((100,), 0.025) == pytest.approx((1.959964,), abs=1e-4)


def test_four_look_boundaries_match_reference():
    # Lan-DeMets O'Brien-Fleming, equally spaced, one-sided 0.025 (gsDesign reference values)
    assert obrien_fleming_boundaries((1, 2, 3, 4), 0.025) == pytest.approx((4.333, 2.963, 2.359, 2.014), abs=0.01)


def test_boundaries_decrease():
    c = obrien_fleming_boundaries((360, 720, 1080, 2190), 0.025 / 3)
    assert all(a > b for a, b in zip(c, c[1:]))
    assert c[-1] > 2.39  # stricter than the fixed-sample one-sided z for 0.025 / 3


def test_evidence_missing_before_the_first_look():
    out = evaluate_sequential(_periods(np.ones(49)), looks=(50, 100), boundaries=(3.0, 2.0), **FAST)
    assert out["verdict"] == "EVIDENCE MISSING"
    assert out["next_look"] == 50


def test_continue_carries_no_statistics():
    rng = np.random.default_rng(0)
    out = evaluate_sequential(_periods(rng.normal(0.2, 10, 120)), looks=(100, 200), boundaries=(4.0, 2.0), **FAST)
    assert out["verdict"] == "CONTINUE"
    assert set(out) <= {"verdict", "look", "n_periods", "next_look"}
    assert (out["look"], out["next_look"]) == (1, 200)


def test_strong_signal_passes_at_first_look():
    rng = np.random.default_rng(1)
    out = evaluate_sequential(_periods(rng.normal(5, 10, 100)), looks=(100, 200), boundaries=(4.0, 2.0), **FAST)
    assert (out["verdict"], out["look"]) == ("PASS", 1)
    assert out["z"] > 4.0


def test_negative_signal_fails_for_futility_at_second_look():
    rng = np.random.default_rng(2)
    out = evaluate_sequential(_periods(rng.normal(-1, 10, 200)), looks=(100, 200, 300),
                              boundaries=(4.0, 3.0, 2.0), **FAST)
    assert (out["verdict"], out["look"]) == ("FAIL", 2)
    assert out["reason"] == "FUTILITY"


def test_final_look_without_pass_fails():
    rng = np.random.default_rng(3)
    out = evaluate_sequential(_periods(rng.normal(0.3, 10, 200)), looks=(100, 200),
                              boundaries=(9.0, 9.0), futility_from_look=3, **FAST)
    assert (out["verdict"], out["look"], out["reason"]) == ("FAIL", 2, "FINAL_LOOK")


def test_cost_stress_blocks_a_pass():
    rng = np.random.default_rng(4)
    nets = rng.normal(5, 10, 100)
    out = evaluate_sequential(_periods(nets, cost=10.0), looks=(100,), boundaries=(2.0,), **FAST)
    assert out["verdict"] == "FAIL"
    assert out["criteria"]["net_mean_gt_0_at_2x_cost"] == "FAIL"


def test_uses_only_first_looks_k_periods():
    rng = np.random.default_rng(5)
    nets = rng.normal(0.5, 10, 300)
    a = evaluate_sequential(_periods(nets[:250]), looks=(100, 250), boundaries=(9.0, 9.0), **FAST)
    b = evaluate_sequential(_periods(nets), looks=(100, 250), boundaries=(9.0, 9.0), **FAST)
    assert a["z"] == b["z"] and a["n_periods"] == b["n_periods"] == 250


def test_duplicate_timestamps_are_rejected():
    p = _periods(np.ones(60))
    with pytest.raises(ValueError):
        evaluate_sequential(p + p[:1], looks=(50,), boundaries=(2.0,), **FAST)


def test_type_one_error_close_to_alpha():
    looks = (50, 100, 150, 200)
    bounds = obrien_fleming_boundaries(looks, 0.025)
    rng = np.random.default_rng(11)
    passes = sum(evaluate_sequential(_periods(rng.normal(0, 10, 200)), looks=looks, boundaries=bounds,
                                     **FAST)["verdict"] == "PASS" for _ in range(300))
    assert passes / 300 <= 0.05
