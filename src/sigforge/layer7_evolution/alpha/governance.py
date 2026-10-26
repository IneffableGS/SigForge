# src/sigforge/layer7_evolution/alpha/governance.py
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from sigforge.layer7_evolution.alpha.canonical import canonical_ic_value
from sigforge.layer7_evolution.alpha.policy import IcMethod, ValidationPolicy
from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard
from sigforge.layer7_evolution.alpha.spec import ValidationSpec

# spec 4.2 thresholds (crypto conservative). Single source: ValidationPolicy.
# Changing these requires a new ADR.
_DEFAULT_POLICY = ValidationPolicy()
IC_MEAN_MIN = _DEFAULT_POLICY.ic_mean_min_for(IcMethod.CROSS_SECTIONAL_PEARSON)
IC_IR_MIN = _DEFAULT_POLICY.ic_ir_min_for(IcMethod.CROSS_SECTIONAL_PEARSON)
SHARPE_MIN = _DEFAULT_POLICY.sharpe_min
MAX_DD_MAX = _DEFAULT_POLICY.max_dd_max
CALMAR_MIN = _DEFAULT_POLICY.calmar_min


@dataclass
class GateVerdict:
    status: str                      # "passed" | "killed" | "backlog"
    failed_checks: list[str] = field(default_factory=list)
    missing_metrics: list[str] = field(default_factory=list)
    # ADR-EP1 AD-2 (I6): semantic judgment behind the status mapping.
    # falsified -> killed / validated -> passed / insufficient_evidence -> backlog.
    judgment: Literal["falsified", "validated", "insufficient_evidence"] | None = None


def evaluate_gate(card: AlphaScorecard, *, min_sample_n: int = 200) -> GateVerdict:
    """LEGACY direction-blind gate (pre-EP1 contract, dual-path principle).

    Kept byte-for-byte behavior-compatible for parity baselines and the
    test-mode orderbook path. New validation code must use
    evaluate_hypothesis_gate (ValidationSpec-driven, canonical domain).

    - Insufficient sample or any None metric -> backlog (cannot judge yet).
    - Threshold breach on a present metric -> killed.
    - All thresholds satisfied -> passed.
    """
    missing: list[str] = []
    failed: list[str] = []

    if card.sample_n < min_sample_n:
        failed.append("sample_n")

    checks = {
        "ic_mean": (card.ic_mean, lambda v: v > IC_MEAN_MIN),
        "ic_ir": (card.ic_ir, lambda v: v > IC_IR_MIN),
        "sharpe": (card.sharpe, lambda v: v > SHARPE_MIN),
        "max_dd": (card.max_dd, lambda v: v < MAX_DD_MAX),
        "calmar": (card.calmar, lambda v: v > CALMAR_MIN),
    }

    breached: list[str] = []
    for name, (value, ok) in checks.items():
        if value is None:
            missing.append(name)
        elif not ok(value):
            breached.append(name)

    # backlog: cannot judge (missing metric or too few samples), no hard breach
    if (missing or "sample_n" in failed) and not breached:
        combined = missing + (["sample_n"] if "sample_n" in failed else [])
        return GateVerdict(status="backlog", failed_checks=combined, missing_metrics=missing)

    if breached:
        return GateVerdict(status="killed", failed_checks=breached, missing_metrics=missing)

    return GateVerdict(status="passed", failed_checks=[], missing_metrics=[])


def evaluate_hypothesis_gate(
    card: AlphaScorecard,
    spec: ValidationSpec,
    *,
    min_sample_n: int | None = None,
) -> GateVerdict:
    """Spec-driven hypothesis gate (ADR-EP1 AD-2 / I6).

    Judges whether the HYPOTHESIS is falsified / validated / insufficiently
    evidenced, in the canonical (direction-normalized) domain:

    - sample_n < judgment threshold or any judge metric missing
      -> insufficient_evidence -> backlog
    - normalized IC inside falsifiable_ic_range (noise band)
      -> falsified -> killed
    - normalized IC outside the range on the WRONG side
      -> falsified -> killed
    - normalized IC outside the range on the CORRECT side: thresholds decide
      -> any breach -> falsified -> killed; all pass -> validated -> passed

    Canonical normalization (canonical_ic_value) never mutates the raw IC
    evidence carried on the scorecard (ic_series). stability/decay remain
    outside the gate verdict (decay monitor owns them).
    """
    policy = spec.policy
    if min_sample_n is None:
        min_sample_n = policy.judgment_min_samples
    direction = spec.expected_direction
    lo, hi = spec.falsifiable_ic_range
    method = spec.source_spec.ic_method

    # HG-OI02-1026: risk-adjusted checks use annualized Sharpe / Calmar on
    # non-overlapping samples. The per-period values (still on the scorecard)
    # changed meaning with the sampling frequency; an UNKNOWN annualization is
    # missing evidence (backlog), never a pass.
    if policy.risk_metric_basis == "annualized":
        sharpe_check = ("sharpe_annualized", card.sharpe_annualized, policy.sharpe_annualized_min)
        calmar_check = ("calmar_annualized", card.calmar_annualized, policy.calmar_annualized_min)
    else:  # per_period: validations judged before HG-OI02-1026
        sharpe_check = ("sharpe", card.sharpe, policy.sharpe_min)
        calmar_check = ("calmar", card.calmar, policy.calmar_min)
    missing = [
        name
        for name, value in (
            ("ic_mean", card.ic_mean),
            ("ic_ir", card.ic_ir),
            (sharpe_check[0], sharpe_check[1]),
            ("max_dd", card.max_dd),
            (calmar_check[0], calmar_check[1]),
        )
        if value is None
    ]
    insufficient = (["sample_n"] if card.sample_n < min_sample_n else []) + missing
    if insufficient:
        return GateVerdict(
            status="backlog",
            failed_checks=insufficient,
            missing_metrics=missing,
            judgment="insufficient_evidence",
        )

    # canonical domain (raw IC evidence untouched)
    norm_ic_mean = canonical_ic_value(card.ic_mean, direction)
    norm_ic_ir = canonical_ic_value(card.ic_ir, direction) if card.ic_ir is not None else None

    failed: list[str] = []
    if norm_ic_mean is not None:
        if lo <= norm_ic_mean <= hi:
            failed.append("falsifiable_ic_range")   # noise band: edge indistinguishable from 0
        elif norm_ic_mean < lo:
            failed.append("falsifiable_ic_range")   # outside band, wrong direction

    checks = {
        "ic_mean": (norm_ic_mean, lambda v: v > policy.ic_mean_min_for(method)),
        "ic_ir": (norm_ic_ir, lambda v: v > policy.ic_ir_min_for(method)),
        sharpe_check[0]: (sharpe_check[1], lambda v: v > sharpe_check[2]),
        "max_dd": (card.max_dd, lambda v: v < policy.max_dd_max),
        calmar_check[0]: (calmar_check[1], lambda v: v > calmar_check[2]),
    }
    for name, (value, ok) in checks.items():
        if value is not None and not ok(value):
            failed.append(name)

    if failed:
        return GateVerdict(status="killed", failed_checks=failed, missing_metrics=[], judgment="falsified")
    return GateVerdict(status="passed", failed_checks=[], missing_metrics=[], judgment="validated")