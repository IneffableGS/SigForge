"""ClaimPolicy v1 - independent Alpha Validity claim plane (ADR-0514 / EP1 Phase 11 I1).

ClaimPolicy defines the statistical thresholds for a Claim Gate verdict. It is
an INDEPENDENT claim plane (CPOL-V1): it never imports or modifies the
existing validation policy object (alpha/policy.py) and carries no
per-ic_method thresholds. Any threshold change requires an ADR.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ClaimPolicy:
    """Frozen claim-plane thresholds (ADR-0514 Decision Closure Record #2)."""

    sample_n_min: int = 200
    ic_ir_min: float = 0.30
    hit_rate_min: float = 0.52
    stability_min: float = 0.60
    ci_level: float = 0.95
    ci_lower_bound_min: float = 0.0
    min_oos_cycles: int = 3
    bootstrap_r: int = 5000
    version: str = "claim_policy_v1"

    def __post_init__(self) -> None:
        if self.sample_n_min < 1:
            raise ValueError("sample_n_min must be >= 1")
        if self.ic_ir_min < 0:
            raise ValueError("ic_ir_min must be >= 0")
        if self.hit_rate_min < 0:
            raise ValueError("hit_rate_min must be >= 0")
        if self.stability_min < 0:
            raise ValueError("stability_min must be >= 0")
        if self.min_oos_cycles < 3:
            raise ValueError("min_oos_cycles must be >= 3")
        if not (0.0 < self.ci_level < 1.0):
            raise ValueError("ci_level must be in (0, 1)")
        if self.bootstrap_r < 1:
            raise ValueError("bootstrap_r must be >= 1")
