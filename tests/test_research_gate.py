"""Research gate with annualized Sharpe > 1.0 (owner 2026-11-04, HG-GATE-1104): for units preregistered
from this decision on. Certification keeps 1.5 and frozen units keep the threshold they were frozen with."""
from __future__ import annotations

import numpy as np
import pytest

from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.research.period_invariant_gate import evaluate_period_invariant_gate
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.research_gate import (
    RESEARCH_SHARPE_ANNUALIZED_MIN,
    evaluate_research_gate,
    evaluate_sequential_research_gate,
)
from sigforge.layer7_evolution.research.sequential_evaluation import obrien_fleming_boundaries


def _periods(n, annual_sharpe, sd=100.0, cost=1.0, seed=3):
    x = np.random.default_rng(seed).normal(0.0, sd, n)
    x = (x - x.mean()) / x.std() * sd + annual_sharpe / np.sqrt(365) * sd  # exact mean and sd
    return [PanelTrade(symbol="portfolio", timestamp=1_700_000_000 + 86400 * i, direction=1, regime="all",
                       gross_bps=float(v) + cost, net_bps=float(v), mae_bps=None) for i, v in enumerate(x)]


def test_thresholds():
    assert RESEARCH_SHARPE_ANNUALIZED_MIN == 1.0
    assert ValidationPolicy().sharpe_annualized_min == 1.5  # certification and frozen units unchanged


def test_a_sharpe_between_1_and_1_5_passes_the_new_gate_only():
    periods = _periods(3000, 1.25)
    old = evaluate_period_invariant_gate({"U": periods}, period_hours=24, block_size=7, n_boot=300)["U"]
    new = evaluate_research_gate({"U": periods}, period_hours=24, block_size=7, n_boot=300)["U"]
    assert old["verdict"] == "FAIL" and old["criteria"]["sharpe_annualized_gt_1_5"] == "FAIL"
    assert new["verdict"] == "PASS" and new["criteria"]["sharpe_annualized_gt_1_0"] == "PASS"
    assert "sharpe_annualized_gt_1_5" not in new["criteria"]
    assert new["gate"] == "HG-GATE-1104"


def test_the_other_conditions_are_unchanged():
    weak = evaluate_research_gate({"U": _periods(3000, 0.9)}, period_hours=24, block_size=7, n_boot=300)["U"]
    assert weak["verdict"] == "FAIL" and weak["criteria"]["sharpe_annualized_gt_1_0"] == "FAIL"
    short = evaluate_research_gate({"U": _periods(40, 3.0)}, period_hours=24, block_size=7, n_boot=300)["U"]
    assert short["verdict"] == "EVIDENCE MISSING"


def test_sequential_gate_uses_1_0_and_keeps_the_boundaries():
    looks = (90, 180, 270, 365)
    bounds = obrien_fleming_boundaries(looks, 0.025)
    strong = evaluate_sequential_research_gate(_periods(365, 6.0, seed=5), looks=looks, boundaries=bounds,
                                               period_hours=24, block_size=7, n_boot=300)
    assert strong["verdict"] == "PASS" and strong["criteria"]["sharpe_annualized_gt_1_0"] == "PASS"
    waiting = evaluate_sequential_research_gate(_periods(100, 6.0)[:100], looks=looks, boundaries=bounds,
                                                period_hours=24, block_size=7, n_boot=300)
    assert waiting["verdict"] in ("PASS", "CONTINUE")
    assert set(waiting) <= {"verdict", "look", "n_periods", "next_look"} or waiting["verdict"] == "PASS"


@pytest.mark.parametrize("n", [10, 89])
def test_before_the_first_look_is_evidence_missing(n):
    looks = (90, 180)
    out = evaluate_sequential_research_gate(_periods(n, 2.0), looks=looks,
                                            boundaries=obrien_fleming_boundaries(looks, 0.025),
                                            period_hours=24, block_size=7, n_boot=100)
    assert out["verdict"] == "EVIDENCE MISSING" and out["next_look"] == 90
