# src/sigforge/layer7_evolution/alpha/governance.py
from __future__ import annotations

from dataclasses import dataclass, field

from sigforge.layer7_evolution.alpha.scorecard import AlphaScorecard

# spec 4.2 thresholds (crypto conservative). Changing these requires a new ADR.
IC_MEAN_MIN = 0.02
IC_IR_MIN = 0.3
SHARPE_MIN = 1.0
MAX_DD_MAX = 0.20
CALMAR_MIN = 0.5


@dataclass
class GateVerdict:
    status: str                      # "passed" | "killed" | "backlog"
    failed_checks: list[str] = field(default_factory=list)
    missing_metrics: list[str] = field(default_factory=list)


def evaluate_gate(card: AlphaScorecard, *, min_sample_n: int = 200) -> GateVerdict:
    """Read-only gate judgement over an AlphaScorecard. Never computes metrics itself.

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