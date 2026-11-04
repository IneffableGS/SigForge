"""Period-invariant research gate for units preregistered after HG-GATE-1103.

Judges the single evaluation of a preregistered unit (or of the units one
preregistration froze together, a *family*) on its non-overlapping holding periods,
one portfolio ``PanelTrade`` per period: ``net_bps`` after the cost actually traded,
``gross_bps - net_bps`` that cost. All criteria are free of the period length:

- ``n_ge_50``                   at least 50 periods (protected sample floor);
- ``net_ci_low_gt_0``           two-sided 95% time block bootstrap interval of the mean
                                net return (``time_block_bootstrap_mean_ci``) lies above 0;
- ``net_mean_gt_0_at_2x_cost``  the mean stays positive with the cost doubled;
- ``holm``                      for a family of k > 1 units, the bootstrap p-value survives
                                Holm's step-down at 5% (``NOT_REQUIRED`` for k = 1);
- ``sharpe_annualized_gt_1_5``  annualized Sharpe of the period returns above
                                ``ValidationPolicy.sharpe_annualized_min`` (HG-OI02-1026).

It replaces "net CI-low >= 22 bps per period" for new units only: units frozen
before HG-GATE-1103, certification and the production path keep 22 bps. Fewer
than 50 periods, or any UNKNOWN criterion, is ``EVIDENCE MISSING``, never a pass.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from sigforge.contracts.risk_metrics import sharpe
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import time_block_bootstrap_means
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

MIN_PERIODS = 50
FAMILY_ALPHA = 0.05
COST_STRESS_MULTIPLIER = 2.0
HOURS_PER_YEAR = 365 * 24
SHARPE_ANNUALIZED_MIN = ValidationPolicy().sharpe_annualized_min

PASS, FAIL, UNKNOWN, NOT_REQUIRED = "PASS", "FAIL", "UNKNOWN", "NOT_REQUIRED"


def _unit_statistics(periods: Sequence[PanelTrade], *, period_hours: float | None, block_size: int,
                     seed: int, n_boot: int) -> dict[str, Any]:
    stamps = [p.timestamp for p in periods]
    if len(set(stamps)) != len(stamps):
        raise ValueError("one portfolio period per timestamp is required")
    nets = [p.net_bps for p in periods]
    stats: dict[str, Any] = {"n_periods": len(nets), "period_hours": period_hours}
    mean, means = time_block_bootstrap_means(periods, block_size=block_size, seed=seed, n_boot=n_boot)
    if means is None:
        stats.update(net_mean_bps=mean, net_ci_low_bps=mean, net_ci_high_bps=mean, p_value=None)
    else:
        below, above = float(np.mean(means <= 0)), float(np.mean(means >= 0))
        stats.update(net_mean_bps=mean, net_ci_low_bps=float(np.percentile(means, 2.5)),
                     net_ci_high_bps=float(np.percentile(means, 97.5)), p_value=min(1.0, 2 * min(below, above)))
    costs = [p.gross_bps - p.net_bps for p in periods]
    stats["stressed_net_mean_bps"] = (
        None if mean is None else mean - (COST_STRESS_MULTIPLIER - 1) * sum(costs) / len(costs))
    stats["sharpe_annualized"] = (
        sharpe(nets, periods_per_year=HOURS_PER_YEAR / period_hours) if period_hours and period_hours > 0 else None)
    return stats


def _check(value: float | None, ok: bool) -> str:
    return UNKNOWN if value is None else (PASS if ok else FAIL)


def evaluate_period_invariant_gate(
    family: Mapping[str, Sequence[PanelTrade]],
    *,
    period_hours: float | None,
    block_size: int,
    seed: int = 0,
    n_boot: int = 2000,
) -> dict[str, dict[str, Any]]:
    """Verdict per unit of a family frozen together (a single unit is a family of one)."""
    if not family:
        raise ValueError("the family needs at least one unit")
    stats = {uid: _unit_statistics(periods, period_hours=period_hours, block_size=block_size, seed=seed,
                                   n_boot=n_boot)
             for uid, periods in family.items()}
    k = len(stats)
    holm: dict[str, tuple[str, float | None]] = {uid: (NOT_REQUIRED, None) for uid in stats}
    if k > 1:
        # Holm step-down over the whole declared family; an untestable unit keeps p = 1.
        order = sorted(stats, key=lambda u: 1.0 if stats[u]["p_value"] is None else stats[u]["p_value"])
        rejecting = True
        for rank, uid in enumerate(order):
            level = FAMILY_ALPHA / (k - rank)
            p = stats[uid]["p_value"]
            rejecting = rejecting and p is not None and p <= level
            holm[uid] = (PASS if rejecting else FAIL, level)

    results: dict[str, dict[str, Any]] = {}
    for uid, s in stats.items():
        criteria = {
            "n_ge_50": PASS if s["n_periods"] >= MIN_PERIODS else FAIL,
            "net_ci_low_gt_0": _check(s["net_ci_low_bps"], (s["net_ci_low_bps"] or 0.0) > 0),
            "net_mean_gt_0_at_2x_cost": _check(s["stressed_net_mean_bps"], (s["stressed_net_mean_bps"] or 0.0) > 0),
            "holm": holm[uid][0],
            "sharpe_annualized_gt_1_5": _check(s["sharpe_annualized"],
                                               (s["sharpe_annualized"] or 0.0) > SHARPE_ANNUALIZED_MIN),
        }
        if criteria["n_ge_50"] == FAIL or UNKNOWN in criteria.values():
            verdict = "EVIDENCE MISSING"
        elif all(v in (PASS, NOT_REQUIRED) for v in criteria.values()):
            verdict = "PASS"
        else:
            verdict = "FAIL"
        results[uid] = {"unit_id": uid, **s, "family_size": k, "holm_alpha": holm[uid][1],
                        "criteria": criteria, "verdict": verdict}
    return results
