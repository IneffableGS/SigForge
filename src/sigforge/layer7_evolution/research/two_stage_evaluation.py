"""Two-stage evaluation: one-shot historical holdout + forward confirmation (两段式评估;
owner-approved 2026-11-04, ``docs/governance/2026-11-04-two-stage-evaluation-proposal.md``,
CHG-2026-11-015).

A preregistration may choose this instead of the forward-only group-sequential evaluation.

**Holdout stage.** The construction is evaluated once on a historical window that the data
usage registry (``data_usage.holdout_conflicts``) shows this project never used for the
signal's data family and symbols. The verdict is the period-invariant research gate's
(``evaluate_period_invariant_gate``: n >= 50, net CI-low > 0, mean > 0 at 2x cost, Holm over
the frozen family, annualized Sharpe > 1.5), renamed: its PASS is ``ADVANCE`` - the right to
start the forward stage, **never** a research-gate PASS.

**Forward stage.** Decisions in ``[forward_start, forward_start + forward_days)`` count
(default 120 days, declared before the stage starts); later periods are ignored, so the result
never changes once reached. One interim look after ``interim_days`` (default 60) judges
futility only: a mean net return <= 0 over the interim decisions FAILS the unit. Before the
final look the result is ``CONTINUE`` and carries **no statistics**. The interim rule is also
applied when the first run happens after the final look, so the verdict does not depend on when
the runner ran. A look is due once its last holding period has closed (``+ period_hours``).

At the final look the unit PASSES - a research-gate PASS, with Claim / qualification /
certification unchanged after it - only if all hold:

- ``n_ge_50``: at least 50 forward periods (protected floor; fewer is EVIDENCE MISSING);
- ``combined_z_ge_critical``: ``sqrt(w1) * z_holdout + sqrt(1 - w1) * z_forward >= 1.96``
  (inverse-normal combination, one-sided 0.025, ``w1 = 0.4`` fixed in advance);
- ``forward_z_gt_0``: the forward stage alone points the same way;
- ``forward_sharpe_ge_half_holdout``: forward annualized Sharpe >= half the holdout's
  (decay no worse than McLean & Pontiff's post-publication ~58%);
- ``forward_net_mean_gt_0_at_2x_cost``.

``z`` is the group-sequential evaluation's statistic (mean net / sd of the time-block bootstrap
means). The two stages use disjoint data, so under no effect the combined z is standard normal
and the combination's type I error is 0.025 per unit; family-wise control comes from the holdout
stage's Holm step-down, which a unit must pass before its forward stage starts.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

from scipy.stats import norm

from sigforge.layer7_evolution.research.period_invariant_gate import MIN_PERIODS, evaluate_period_invariant_gate
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.sequential_evaluation import _look_statistics  # the canonical z

HOLDOUT_WEIGHT_SQ = 0.4
ONE_SIDED_ALPHA = 0.025
CRITICAL_Z = float(norm.ppf(1.0 - ONE_SIDED_ALPHA))
FORWARD_DAYS = 120
INTERIM_DAYS = 60
SHARPE_RETENTION_MIN = 0.5

PASS, FAIL, UNKNOWN = "PASS", "FAIL", "UNKNOWN"
ADVANCE, CONTINUE, EVIDENCE_MISSING = "ADVANCE", "CONTINUE", "EVIDENCE MISSING"


def combined_z(z_holdout: float, z_forward: float, *, holdout_weight_sq: float = HOLDOUT_WEIGHT_SQ) -> float:
    if not 0.0 < holdout_weight_sq < 1.0:
        raise ValueError("holdout_weight_sq must be in (0, 1)")
    return math.sqrt(holdout_weight_sq) * z_holdout + math.sqrt(1.0 - holdout_weight_sq) * z_forward


def evaluate_holdout_stage(
    family: Mapping[str, Sequence[PanelTrade]],
    *,
    period_hours: float,
    block_size: int,
    seed: int = 0,
    n_boot: int = 2000,
) -> dict[str, dict[str, Any]]:
    """Holdout verdict per unit of a family frozen together: ADVANCE / FAIL / EVIDENCE MISSING."""
    gate = evaluate_period_invariant_gate(family, period_hours=period_hours, block_size=block_size, seed=seed,
                                          n_boot=n_boot)
    out: dict[str, dict[str, Any]] = {}
    for uid, result in gate.items():
        ordered = sorted(family[uid], key=lambda p: p.timestamp)
        z = _look_statistics(ordered, period_hours=period_hours, block_size=block_size, seed=seed,
                             n_boot=n_boot)["z"] if ordered else None
        verdict = ADVANCE if result["verdict"] == PASS else result["verdict"]
        out[uid] = {**result, "stage": "holdout", "z": z, "verdict": verdict}
    return out


def _epoch(at: datetime) -> int:
    if at.tzinfo is None:
        raise ValueError("timezone-aware datetimes are required")
    return int(at.timestamp())


def evaluate_forward_stage(
    holdout: Mapping[str, Any],
    periods: Sequence[PanelTrade],
    *,
    forward_start: datetime,
    as_of: datetime,
    period_hours: float,
    block_size: int,
    forward_days: int = FORWARD_DAYS,
    interim_days: int = INTERIM_DAYS,
    holdout_weight_sq: float = HOLDOUT_WEIGHT_SQ,
    seed: int = 0,
    n_boot: int = 2000,
) -> dict[str, Any]:
    """Forward verdict of a unit whose holdout stage ADVANCED (see the module docstring)."""
    if holdout.get("verdict") != ADVANCE:
        raise ValueError(f"the forward stage needs a holdout verdict of ADVANCE, got {holdout.get('verdict')!r}")
    if period_hours <= 0 or not 0 < interim_days < forward_days:
        raise ValueError("need period_hours > 0 and 0 < interim_days < forward_days")
    if forward_days * 24 / period_hours < MIN_PERIODS:
        raise ValueError(f"a {forward_days}-day forward stage of {period_hours}h periods has fewer than "
                         f"{MIN_PERIODS} periods")
    combined_z(0.0, 0.0, holdout_weight_sq=holdout_weight_sq)  # validates the weight

    start = _epoch(forward_start)
    interim_end = start + interim_days * 86400
    final_end = start + forward_days * 86400
    hold = int(period_hours * 3600)
    window = sorted((p for p in periods if start <= p.timestamp < final_end), key=lambda p: p.timestamp)
    stamps = [p.timestamp for p in window]
    if len(set(stamps)) != len(stamps):
        raise ValueError("one portfolio period per timestamp is required")
    now = _epoch(as_of)
    base = {"unit_id": holdout.get("unit_id"), "stage": "forward"}

    def _continue(next_at: int) -> dict[str, Any]:
        upto = interim_end if next_at == interim_end + hold else final_end
        return {**base, "verdict": CONTINUE, "n_periods": sum(1 for t in stamps if t < min(upto, now)),
                "next_look_at": datetime.fromtimestamp(next_at, tz=forward_start.tzinfo).isoformat()}

    if now < interim_end + hold:
        return _continue(interim_end + hold)
    interim = [p.net_bps for p in window if p.timestamp < interim_end]
    if interim and sum(interim) / len(interim) <= 0:
        return {**base, "verdict": FAIL, "reason": "FUTILITY", "interim_days": interim_days,
                "interim_n_periods": len(interim), "interim_net_mean_bps": sum(interim) / len(interim)}
    if now < final_end + hold:
        return _continue(final_end + hold)

    s = _look_statistics(window, period_hours=period_hours, block_size=block_size, seed=seed, n_boot=n_boot) \
        if window else {"n_periods": 0, "net_mean_bps": None, "z": None, "stressed_net_mean_bps": None,
                        "sharpe_annualized": None}
    z1, sharpe1, z2, sharpe2 = holdout.get("z"), holdout.get("sharpe_annualized"), s["z"], s["sharpe_annualized"]
    zc = None if z1 is None or z2 is None else combined_z(z1, z2, holdout_weight_sq=holdout_weight_sq)

    def _check(value: float | None, ok: bool) -> str:
        return UNKNOWN if value is None else (PASS if ok else FAIL)

    criteria = {
        "n_ge_50": PASS if s["n_periods"] >= MIN_PERIODS else FAIL,
        "combined_z_ge_critical": _check(zc, zc is not None and zc >= CRITICAL_Z),
        "forward_z_gt_0": _check(z2, z2 is not None and z2 > 0),
        "forward_sharpe_ge_half_holdout": _check(
            None if sharpe1 is None or sharpe2 is None else sharpe2,
            sharpe1 is not None and sharpe2 is not None and sharpe2 >= SHARPE_RETENTION_MIN * sharpe1),
        "forward_net_mean_gt_0_at_2x_cost": _check(s["stressed_net_mean_bps"],
                                                   (s["stressed_net_mean_bps"] or 0.0) > 0),
    }
    if criteria["n_ge_50"] == FAIL or UNKNOWN in criteria.values():
        verdict, reason = EVIDENCE_MISSING, "INSUFFICIENT_FORWARD_DATA"
    elif all(v == PASS for v in criteria.values()):
        verdict, reason = PASS, "CONFIRMED"
    else:
        verdict, reason = FAIL, "NOT_CONFIRMED"
    return {**base, **s, "verdict": verdict, "reason": reason, "criteria": criteria,
            "holdout_z": z1, "holdout_sharpe_annualized": sharpe1, "combined_z": zc, "critical_z": CRITICAL_Z,
            "holdout_weight_sq": holdout_weight_sq, "forward_days": forward_days, "interim_days": interim_days,
            "forward_start": forward_start.isoformat(),
            "forward_end": (forward_start + timedelta(days=forward_days)).isoformat()}
