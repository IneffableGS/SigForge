"""Group-sequential evaluation of a preregistered unit (分阶段评估; 2026-11-04 unit amendment).

A unit declares its looks (period counts) and a one-sided significance level before any
data is seen. Look ``k`` uses exactly the first ``looks[k]`` periods, so a look's result
never changes as more data arrives. The boundaries come from Lan-DeMets O'Brien-Fleming
alpha spending, ``alpha(t) = 2 - 2 * Phi(Phi^-1(1 - alpha / 2) / sqrt(t))`` with
``t = looks[k] / looks[-1]``: very strict early, close to the fixed-sample critical value
at the last look, overall type I error ``alpha``.

At each reached look the statistic is ``z = mean net / sd of the time-block bootstrap means``.
The unit PASSES at the first look where ``z >= boundary`` and the period-invariant
conditions also hold (n >= 50, mean > 0 at 2x cost, annualized Sharpe > 1.5). It FAILS for
futility at a look >= ``futility_from_look`` when ``z <= 0`` (non-binding: the boundaries
ignore it), and at the last look when it has not passed. Otherwise the result is
``CONTINUE`` and carries **no statistics**, so an interim look cannot inform anyone's
decisions about the unit.
"""
from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from typing import Any

import numpy as np
from scipy.optimize import brentq
from scipy.stats import multivariate_normal, norm

from sigforge.contracts.risk_metrics import sharpe
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import time_block_bootstrap_means
from sigforge.layer7_evolution.research.period_invariant_gate import (
    COST_STRESS_MULTIPLIER,
    HOURS_PER_YEAR,
    MIN_PERIODS,
    SHARPE_ANNUALIZED_MIN,
)
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
EVIDENCE_MISSING, CONTINUE = "EVIDENCE MISSING", "CONTINUE"


def _spent(t: float, alpha: float) -> float:
    return float(2.0 - 2.0 * norm.cdf(norm.ppf(1.0 - alpha / 2.0) / np.sqrt(t)))


def _joint_below(upper: Sequence[float], corr: np.ndarray) -> float:
    """P(Z_1 < u_1, ..., Z_k < u_k) for the look statistics (Genz integration, fixed seed)."""
    k = len(upper)
    if k == 1:
        return float(norm.cdf(upper[0]))
    mvn = multivariate_normal(mean=np.zeros(k), cov=corr[:k, :k], seed=0, maxpts=200_000 * k,
                              abseps=1e-7, releps=1e-7)
    return float(mvn.cdf(np.array(upper, dtype=float)))


@lru_cache(maxsize=64)
def _boundaries(looks: tuple[int, ...], alpha: float) -> tuple[float, ...]:
    t = np.array(looks, dtype=float) / float(looks[-1])
    corr = np.sqrt(np.minimum.outer(t, t) / np.maximum.outer(t, t))
    out: list[float] = []
    no_cross_before = 1.0  # P(Z_1 < c_1, ..., Z_{k-1} < c_{k-1})
    for k in range(len(looks)):
        target = _spent(t[k], alpha) - (_spent(t[k - 1], alpha) if k else 0.0)
        if k == 0:
            c = float(norm.ppf(1.0 - target))
        else:
            c = float(brentq(lambda ck: no_cross_before - _joint_below(out + [ck], corr) - target,
                             0.0, 12.0, xtol=1e-6))
        out.append(c)
        no_cross_before = _joint_below(out, corr)
    return tuple(out)


def obrien_fleming_boundaries(looks: Sequence[int], one_sided_alpha: float) -> tuple[float, ...]:
    """Upper z boundaries for the declared looks (strictly increasing period counts)."""
    looks = tuple(int(n) for n in looks)
    if not looks or any(b <= a for a, b in zip(looks, looks[1:])) or looks[0] <= 0:
        raise ValueError("looks must be positive and strictly increasing")
    if not 0.0 < one_sided_alpha < 0.5:
        raise ValueError("one_sided_alpha must be in (0, 0.5)")
    return _boundaries(looks, float(one_sided_alpha))


def _look_statistics(periods: Sequence[PanelTrade], *, period_hours: float, block_size: int, seed: int,
                     n_boot: int) -> dict[str, Any]:
    nets = [p.net_bps for p in periods]
    mean, means = time_block_bootstrap_means(periods, block_size=block_size, seed=seed, n_boot=n_boot)
    se = None if means is None else float(np.std(means))
    z = None if mean is None or not se else mean / se
    costs = [p.gross_bps - p.net_bps for p in periods]
    stressed = None if mean is None else mean - (COST_STRESS_MULTIPLIER - 1) * sum(costs) / len(costs)
    annual = sharpe(nets, periods_per_year=HOURS_PER_YEAR / period_hours) if period_hours > 0 else None
    return {"n_periods": len(nets), "net_mean_bps": mean, "z": z, "stressed_net_mean_bps": stressed,
            "sharpe_annualized": annual}


def evaluate_sequential(
    periods: Sequence[PanelTrade],
    *,
    looks: Sequence[int],
    boundaries: Sequence[float],
    period_hours: float,
    block_size: int,
    futility_from_look: int = 2,
    seed: int = 0,
    n_boot: int = 2000,
) -> dict[str, Any]:
    """Verdict of the latest reached look (see the module docstring)."""
    if len(looks) != len(boundaries) or not looks:
        raise ValueError("one boundary per look is required")
    ordered = sorted(periods, key=lambda p: p.timestamp)
    stamps = [p.timestamp for p in ordered]
    if len(set(stamps)) != len(stamps):
        raise ValueError("one portfolio period per timestamp is required")
    n = len(ordered)
    if n < looks[0]:
        return {"verdict": EVIDENCE_MISSING, "look": 0, "n_periods": n, "next_look": int(looks[0])}
    last = len(looks) - 1
    for k, (size, bound) in enumerate(zip(looks, boundaries)):
        if n < size:
            return {"verdict": CONTINUE, "look": k, "n_periods": n, "next_look": int(size)}
        s = _look_statistics(ordered[:size], period_hours=period_hours, block_size=block_size, seed=seed,
                             n_boot=n_boot)
        z = s["z"]
        criteria = {
            "n_ge_50": PASS if s["n_periods"] >= MIN_PERIODS else FAIL,
            "z_ge_boundary": UNKNOWN if z is None else (PASS if z >= bound else FAIL),
            "net_mean_gt_0_at_2x_cost": UNKNOWN if s["stressed_net_mean_bps"] is None else (
                PASS if s["stressed_net_mean_bps"] > 0 else FAIL),
            "sharpe_annualized_gt_1_5": UNKNOWN if s["sharpe_annualized"] is None else (
                PASS if s["sharpe_annualized"] > SHARPE_ANNUALIZED_MIN else FAIL),
        }
        result = {**s, "look": k + 1, "looks": [int(v) for v in looks], "boundary": float(bound),
                  "criteria": criteria}
        if all(v == PASS for v in criteria.values()):
            return {**result, "verdict": PASS, "reason": "EFFICACY"}
        if k == last:
            if UNKNOWN in criteria.values():
                return {**result, "verdict": EVIDENCE_MISSING, "reason": "UNDEFINED_STATISTIC"}
            return {**result, "verdict": FAIL, "reason": "FINAL_LOOK"}
        if k + 1 >= futility_from_look and z is not None and z <= 0:
            return {**result, "verdict": FAIL, "reason": "FUTILITY"}
    raise AssertionError("unreachable: the last look always returns")
