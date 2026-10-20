# src/sigforge/layer7_evolution/alpha/policy.py
"""ValidationPolicy (ADR-EP1 #4 / AD-4).

Single point of definition for validation thresholds, replacing module-level
magic constants (governance.py IC_MEAN_MIN etc.). Policy is DATA, not a
framework: a frozen dataclass with defaults + boundary validation, consumed by
gate / scorecard / decay monitor. Versioned (threshold changes require an ADR,
per the existing "Changing these requires a new ADR" convention).

Architecture Freeze: A2 v0.1 · ADR-EP1 v0.2
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from sigforge.layer7_evolution.alpha.spec import IcMethod


@dataclass(frozen=True)
class ValidationPolicy:
    """Validation thresholds, grouped by semantic layer.

    - computation_min_samples: math feasibility floor (e.g. Pearson needs >= 3)
    - judgment_min_samples: statistical confidence for a gate verdict
    - window_min_samples / decay_window_days: decay-monitor window
    - IC thresholds are isolated per IcMethod (ADR-EP1 AD-3)
    """

    computation_min_samples: int = 3
    judgment_min_samples: int = 200
    window_min_samples: int = 10
    decay_window_days: int = 30

    ic_mean_min: Mapping[IcMethod, float] = field(
        default_factory=lambda: {
            IcMethod.CROSS_SECTIONAL_PEARSON: 0.02,
            IcMethod.DIRECTIONAL_PEARSON: 0.02,
        }
    )
    ic_ir_min: Mapping[IcMethod, float] = field(
        default_factory=lambda: {
            IcMethod.CROSS_SECTIONAL_PEARSON: 0.3,
            IcMethod.DIRECTIONAL_PEARSON: 0.3,
        }
    )
    sharpe_min: float = 1.0
    max_dd_max: float = 0.20
    calmar_min: float = 0.5

    def __post_init__(self) -> None:
        if self.computation_min_samples < 1:
            raise ValueError("computation_min_samples must be >= 1")
        if self.judgment_min_samples < 1:
            raise ValueError("judgment_min_samples must be >= 1")
        if self.window_min_samples < 1:
            raise ValueError("window_min_samples must be >= 1")
        if not self.ic_mean_min or not self.ic_ir_min:
            raise ValueError("IC thresholds must be non-empty")

    def ic_mean_min_for(self, method: IcMethod) -> float:
        return self.ic_mean_min.get(method, 0.02)

    def ic_ir_min_for(self, method: IcMethod) -> float:
        return self.ic_ir_min.get(method, 0.3)
