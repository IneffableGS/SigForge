"""Two-stage evaluation (owner-approved 2026-11-04, CHG-2026-11-015): a one-shot historical
holdout judged by the period-invariant gate, then a fixed forward confirmation combined with
it by a pre-weighted inverse-normal test."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.two_stage_evaluation import (
    CRITICAL_Z,
    FORWARD_DAYS,
    HOLDOUT_WEIGHT_SQ,
    INTERIM_DAYS,
    combined_z,
    evaluate_forward_stage,
    evaluate_holdout_stage,
)

START = datetime(2026, 11, 10, tzinfo=timezone.utc)
DAY = dict(period_hours=24.0, block_size=5, n_boot=300)


def _nets(n, mean, sd=100.0, seed=1):
    x = np.random.default_rng(seed).normal(0.0, sd, n)
    return x - x.mean() + mean  # exact sample mean


def _periods(nets, *, start=datetime(2021, 1, 1, tzinfo=timezone.utc), cost=2.0):
    t0 = int(start.timestamp())
    return [PanelTrade(symbol="portfolio", timestamp=t0 + 86400 * i, direction=1, regime="all",
                       gross_bps=float(v) + cost, net_bps=float(v), mae_bps=None) for i, v in enumerate(nets)]


def _advanced(mean=30.0, n=400):
    out = evaluate_holdout_stage({"U": _periods(_nets(n, mean))}, **DAY)["U"]
    assert out["verdict"] == "ADVANCE"
    return out


def _forward(holdout, nets, as_of_days, **kw):
    return evaluate_forward_stage(holdout, _periods(nets, start=START), forward_start=START,
                                  as_of=START + timedelta(days=as_of_days), **DAY, **kw)


def test_defaults_are_the_approved_values():
    assert (HOLDOUT_WEIGHT_SQ, FORWARD_DAYS, INTERIM_DAYS) == (0.4, 120, 60)
    assert CRITICAL_Z == pytest.approx(1.959964, abs=1e-5)


def test_combined_z_uses_the_fixed_weights():
    assert combined_z(2.0, 1.0) == pytest.approx(math.sqrt(0.4) * 2.0 + math.sqrt(0.6) * 1.0)


def test_holdout_pass_only_advances_it_is_never_a_research_pass():
    out = _advanced()
    assert out["stage"] == "holdout"
    assert out["z"] > 3 and out["sharpe_annualized"] > 1.5
    assert out["criteria"]["sharpe_annualized_gt_1_5"] == "PASS"


def test_holdout_without_effect_fails_and_short_holdout_is_evidence_missing():
    assert evaluate_holdout_stage({"U": _periods(_nets(400, 0.0))}, **DAY)["U"]["verdict"] == "FAIL"
    assert evaluate_holdout_stage({"U": _periods(_nets(49, 30.0))}, **DAY)["U"]["verdict"] == "EVIDENCE MISSING"


def test_forward_stage_requires_an_advanced_holdout():
    failed = evaluate_holdout_stage({"U": _periods(_nets(400, 0.0))}, **DAY)["U"]
    with pytest.raises(ValueError, match="ADVANCE"):
        _forward(failed, _nets(120, 30.0), 121)


def test_before_the_interim_look_the_result_carries_no_statistics():
    out = _forward(_advanced(), _nets(30, -50.0), 30)
    assert out["verdict"] == "CONTINUE"
    assert set(out) <= {"unit_id", "verdict", "stage", "n_periods", "next_look_at"}


def test_interim_look_stops_for_futility_on_a_negative_mean():
    out = _forward(_advanced(), _nets(60, -5.0), 61.5)
    assert (out["verdict"], out["reason"]) == ("FAIL", "FUTILITY")


def test_interim_look_with_a_positive_mean_continues_without_statistics():
    out = _forward(_advanced(), _nets(60, 5.0), 61.5)
    assert out["verdict"] == "CONTINUE"
    assert set(out) <= {"unit_id", "verdict", "stage", "n_periods", "next_look_at"}


def test_strong_forward_confirmation_passes():
    out = _forward(_advanced(), _nets(120, 20.0), 121.5)
    assert out["verdict"] == "PASS"
    assert out["combined_z"] == pytest.approx(combined_z(out["holdout_z"], out["z"]))
    assert all(v == "PASS" for v in out["criteria"].values())


def test_decayed_forward_sharpe_fails_even_when_the_combined_z_passes():
    out = _forward(_advanced(), _nets(120, 8.0), 121.5)
    assert out["verdict"] == "FAIL"
    assert out["criteria"]["combined_z_ge_critical"] == "PASS"
    assert out["criteria"]["forward_z_gt_0"] == "PASS"
    assert out["criteria"]["forward_sharpe_ge_half_holdout"] == "FAIL"


def test_result_does_not_depend_on_when_the_runner_ran():
    holdout = _advanced()
    # negative first 60 days, strong afterwards: the interim rule applies at the final run too
    nets = np.concatenate([_nets(60, -5.0), _nets(60, 60.0, seed=2)])
    assert _forward(holdout, nets, 200)["reason"] == "FUTILITY"
    # periods after the declared window are ignored
    base = _forward(holdout, _nets(120, 20.0), 121.5)
    longer = _forward(holdout, np.concatenate([_nets(120, 20.0), _nets(80, -90.0, seed=3)]), 300)
    assert longer == base


def test_final_look_waits_for_the_last_holding_period_to_close():
    assert _forward(_advanced(), _nets(120, 20.0), 120.5)["verdict"] == "CONTINUE"


def test_forward_window_with_fewer_than_50_periods_is_rejected():
    with pytest.raises(ValueError, match="50"):
        evaluate_forward_stage(_advanced(), [], forward_start=START, as_of=START, period_hours=24 * 7,
                               block_size=2, n_boot=100)


def test_missing_forward_data_is_evidence_missing_not_fail():
    out = _forward(_advanced(), _nets(40, 20.0), 121.5)
    assert out["verdict"] == "EVIDENCE MISSING"


def test_combination_rejects_at_the_nominal_rate_under_no_effect():
    """Type I error of the combined test: both stages drawn with zero mean net return."""
    reps, hits = 400, 0
    fast = dict(period_hours=24.0, block_size=5, n_boot=200)
    for r in range(reps):
        h = evaluate_holdout_stage({"U": _periods(np.random.default_rng(10_000 + r).normal(0, 100, 400))},
                                   **fast)["U"]
        f = evaluate_forward_stage({**h, "verdict": "ADVANCE"},
                                   _periods(np.random.default_rng(20_000 + r).normal(0, 100, 120), start=START),
                                   forward_start=START, as_of=START + timedelta(days=200), **fast)
        hits += f.get("combined_z") is not None and f["combined_z"] >= CRITICAL_Z
    assert 3 / reps <= hits / reps <= 20 / reps  # nominal 0.025 -> about 10 of 400
