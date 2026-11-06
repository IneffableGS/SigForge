"""Research gate, annualized Sharpe > 1.0 (owner 2026-11-04, HG-GATE-1104;研究门槛 Sharpe 下限 1.0).

For units preregistered from this decision on. The period-invariant gate's other conditions are
unchanged - n >= 50, two-sided 95% time-block bootstrap CI-low of the mean net return > 0, mean
> 0 at 2x cost, Holm over the frozen family - only the Sharpe floor moves from 1.5 to 1.0.

Why (docs/governance/2026-11-04-research-gate-sharpe-decision.md): 1.5 was set as a filter next to
the 22 bps CI floor (HG-OI02-1026); once HG-GATE-1103 replaced that floor with CI-low > 0, a point
estimate of the Sharpe became the main magnitude test, with a standard error of about
sqrt((1 + SR^2 / 2) / T) - roughly 1.7 after one year - and multiple testing is already handled by
Holm here and by the DSR in certification. Certification keeps 1.5
(``ValidationPolicy.sharpe_annualized_min``) and units frozen before this decision keep the
threshold they were frozen with (their locks cover ``period_invariant_gate`` and
``sequential_evaluation``, which are not modified).
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sigforge.layer7_evolution.research.period_invariant_gate import (
    MIN_PERIODS,
    evaluate_period_invariant_gate,
)
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.sequential_evaluation import _look_statistics  # the canonical z

GATE_ID = "HG-GATE-1104"
RESEARCH_SHARPE_ANNUALIZED_MIN = 1.0
SHARPE_KEY = "sharpe_annualized_gt_1_0"
PASS, FAIL, UNKNOWN, NOT_REQUIRED = "PASS", "FAIL", "UNKNOWN", "NOT_REQUIRED"
EVIDENCE_MISSING, CONTINUE = "EVIDENCE MISSING", "CONTINUE"


def _sharpe_check(value: float | None) -> str:
    return UNKNOWN if value is None else (PASS if value > RESEARCH_SHARPE_ANNUALIZED_MIN else FAIL)


def evaluate_research_gate(
    family: Mapping[str, Sequence[PanelTrade]],
    *,
    period_hours: float | None,
    block_size: int,
    seed: int = 0,
    n_boot: int = 2000,
) -> dict[str, dict[str, Any]]:
    """``evaluate_period_invariant_gate`` with the Sharpe floor at 1.0 (same statistics, same Holm)."""
    base = evaluate_period_invariant_gate(family, period_hours=period_hours, block_size=block_size, seed=seed,
                                          n_boot=n_boot)
    out: dict[str, dict[str, Any]] = {}
    for uid, result in base.items():
        criteria = {k: v for k, v in result["criteria"].items() if k != "sharpe_annualized_gt_1_5"}
        criteria[SHARPE_KEY] = _sharpe_check(result.get("sharpe_annualized"))
        if criteria["n_ge_50"] == FAIL or UNKNOWN in criteria.values():
            verdict = EVIDENCE_MISSING
        elif all(v in (PASS, NOT_REQUIRED) for v in criteria.values()):
            verdict = PASS
        else:
            verdict = FAIL
        out[uid] = {**result, "criteria": criteria, "verdict": verdict, "gate": GATE_ID}
    return out


def evaluate_sequential_research_gate(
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
    """``sequential_evaluation.evaluate_sequential`` with the Sharpe floor at 1.0.

    Look ``k`` uses exactly the first ``looks[k]`` periods; PASS at the first look where z reaches
    its boundary and n >= 50, mean > 0 at 2x cost and annualized Sharpe > 1.0 hold; FAIL for
    futility from ``futility_from_look`` when z <= 0, and at the last look otherwise. Before a
    look is reached the result is CONTINUE and carries no statistics.
    """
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
            SHARPE_KEY: _sharpe_check(s["sharpe_annualized"]),
        }
        result = {**s, "look": k + 1, "looks": [int(v) for v in looks], "boundary": float(bound),
                  "criteria": criteria, "gate": GATE_ID}
        if all(v == PASS for v in criteria.values()):
            return {**result, "verdict": PASS, "reason": "EFFICACY"}
        if k == last:
            if UNKNOWN in criteria.values():
                return {**result, "verdict": EVIDENCE_MISSING, "reason": "UNDEFINED_STATISTIC"}
            return {**result, "verdict": FAIL, "reason": "FINAL_LOOK"}
        if k + 1 >= futility_from_look and z is not None and z <= 0:
            return {**result, "verdict": FAIL, "reason": "FUTILITY"}
    raise AssertionError("unreachable: the last look always returns")
