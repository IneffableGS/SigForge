"""Period-invariant research gate for new preregistered units (HG-GATE-1103)."""

from __future__ import annotations

import random

import pytest

from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import time_block_bootstrap_mean_ci
from sigforge.layer7_evolution.research.period_invariant_gate import evaluate_period_invariant_gate
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

HOUR = 3600


def _periods(nets: list[float], *, cost: float = 1.0, period_hours: float = 24.0) -> list[PanelTrade]:
    return [PanelTrade(symbol="portfolio", timestamp=int(i * period_hours * HOUR), direction=1, regime="all",
                       gross_bps=n + cost, net_bps=n, mae_bps=None)
            for i, n in enumerate(nets)]


def _normal(n: int, mean: float, sd: float, seed: int) -> list[float]:
    rng = random.Random(seed)
    return [rng.gauss(mean, sd) for _ in range(n)]


def _one(periods, **kw):
    return evaluate_period_invariant_gate({"U": periods}, block_size=kw.pop("block_size", 5), **kw)["U"]


def test_a_strong_unit_passes_and_reports_the_repo_bootstrap_interval() -> None:
    periods = _periods(_normal(200, 30.0, 60.0, seed=1))
    result = _one(periods, period_hours=24.0)
    assert result["verdict"] == "PASS"
    assert result["criteria"] == {"n_ge_50": "PASS", "net_ci_low_gt_0": "PASS", "net_mean_gt_0_at_2x_cost": "PASS",
                                  "holm": "NOT_REQUIRED", "sharpe_annualized_gt_1_5": "PASS"}
    low, mean, high = time_block_bootstrap_mean_ci(periods, block_size=5, seed=0, n_boot=2000)
    assert (result["net_ci_low_bps"], result["net_mean_bps"], result["net_ci_high_bps"]) == (low, mean, high)
    assert result["p_value"] < 0.05


def test_fewer_than_fifty_periods_is_evidence_missing() -> None:
    result = _one(_periods(_normal(49, 30.0, 10.0, seed=2)), period_hours=24.0)
    assert result["verdict"] == "EVIDENCE MISSING" and result["criteria"]["n_ge_50"] == "FAIL"


def test_a_positive_but_noisy_mean_fails_the_interval() -> None:
    result = _one(_periods(_normal(60, 5.0, 300.0, seed=5)), period_hours=24.0)
    assert result["net_mean_bps"] > 0
    assert result["criteria"]["net_ci_low_gt_0"] == "FAIL" and result["verdict"] == "FAIL"


def test_doubling_the_cost_must_leave_the_mean_positive() -> None:
    nets = _normal(200, 30.0, 60.0, seed=1)
    result = _one(_periods(nets, cost=40.0), period_hours=24.0)  # mean net ~30 < extra cost 40
    assert result["criteria"]["net_ci_low_gt_0"] == "PASS"
    assert result["stressed_net_mean_bps"] == pytest.approx(result["net_mean_bps"] - 40.0)
    assert result["criteria"]["net_mean_gt_0_at_2x_cost"] == "FAIL" and result["verdict"] == "FAIL"


def test_a_significant_but_low_sharpe_unit_fails_the_annualized_sharpe() -> None:
    result = _one(_periods(_normal(2000, 3.0, 60.0, seed=4)), period_hours=24.0)  # ~0.95 annualized
    assert result["criteria"]["net_ci_low_gt_0"] == "PASS"
    assert result["sharpe_annualized"] < 1.5
    assert result["criteria"]["sharpe_annualized_gt_1_5"] == "FAIL" and result["verdict"] == "FAIL"


def test_an_unknown_holding_period_is_never_a_pass() -> None:
    result = _one(_periods(_normal(200, 30.0, 60.0, seed=1)), period_hours=None)
    assert result["criteria"]["sharpe_annualized_gt_1_5"] == "UNKNOWN"
    assert result["verdict"] == "EVIDENCE MISSING"


def test_the_same_annual_economics_get_the_same_verdict_at_any_period_length() -> None:
    # Two years of a strategy earning 30%/yr at 10%/yr volatility (Sharpe 3), net of a cost of
    # 30% of the mean per period. The per-period 22 bps rule would reject the 4h version
    # (mean ~1.4 bps per period) and accept the weekly one; this gate treats them alike.
    for per_year, hours in ((2190, 4.0), (52, 168.0)):
        mean, sd = 3000.0 / per_year, 1000.0 / per_year ** 0.5
        nets = _normal(2 * per_year, mean, sd, seed=per_year)
        result = _one(_periods(nets, cost=0.3 * mean, period_hours=hours), period_hours=hours, block_size=4)
        assert result["verdict"] == "PASS", (hours, result)
        assert result["sharpe_annualized"] == pytest.approx(3.0, abs=0.8)


def test_a_family_frozen_together_is_holm_corrected() -> None:
    strong = _periods(_normal(120, 40.0, 60.0, seed=5))
    marginal = _periods(_normal(120, 6.0, 60.0, seed=4))
    null = _periods(_normal(120, 0.0, 60.0, seed=7))
    family = evaluate_period_invariant_gate({"A": strong, "B": marginal, "C": null}, period_hours=24.0, block_size=5)
    b = family["B"]
    assert 0.025 < b["p_value"] < 0.05  # precondition: significant alone, not after Holm at rank 2
    assert b["criteria"]["net_ci_low_gt_0"] == "PASS"
    assert b["criteria"]["holm"] == "FAIL" and b["verdict"] == "FAIL"
    assert family["A"]["criteria"]["holm"] == "PASS" and family["A"]["holm_alpha"] == pytest.approx(0.05 / 3)
    assert family["C"]["criteria"]["holm"] == "FAIL"


def test_periods_must_be_one_portfolio_return_per_timestamp() -> None:
    periods = _periods(_normal(60, 30.0, 60.0, seed=1))
    with pytest.raises(ValueError):
        _one(periods + periods[:1], period_hours=24.0)
    with pytest.raises(ValueError):
        evaluate_period_invariant_gate({}, period_hours=24.0, block_size=5)
