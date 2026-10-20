# src/sigforge/layer7_evolution/alpha/spec.py
"""ValidationSpec / SourceSpec contract (ADR-EP1 #1 / AD-1, AD-3).

The ValidationSpec is the minimal input unit of the Validation boundary:
hypothesis semantics + IC method + policy reference. AlphaHypothesis is the
contract carrier; ValidationSpec is its validation view.

Architecture Freeze: A2 v0.1 · ADR-EP1 v0.2
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Literal

from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.policy import ValidationPolicy


class IcMethod(str, Enum):
    """IC measurement semantics (ADR-EP1 AD-3). Thresholds are isolated per method."""

    CROSS_SECTIONAL_PEARSON = "cross_sectional_pearson"
    DIRECTIONAL_PEARSON = "directional_pearson"


@dataclass(frozen=True)
class SourceSpec:
    """Identifies the alpha data source and how its IC is measured.

    Exactly one of factor_id / signal_spec must be set.
    ic_method is required (no silent default per ADR-EP1 AD-3).
    """

    ic_method: IcMethod
    factor_id: str | None = None
    signal_spec: str | None = None
    horizon: str = "4h"
    window_days: int = 210

    def __post_init__(self) -> None:
        if not isinstance(self.ic_method, IcMethod):
            raise ValueError("ic_method is required")
        if self.factor_id is None and self.signal_spec is None:
            raise ValueError("SourceSpec requires factor_id or signal_spec")
        if self.factor_id is not None and self.signal_spec is not None:
            raise ValueError("SourceSpec cannot set both factor_id and signal_spec")

    @classmethod
    def for_factor(
        cls,
        factor_id: str,
        *,
        horizon: str = "4h",
        window_days: int = 210,
        ic_method: IcMethod = IcMethod.CROSS_SECTIONAL_PEARSON,
    ) -> "SourceSpec":
        """Default mapping: factor path measures cross-sectional IC."""
        return cls(ic_method=ic_method, factor_id=factor_id, horizon=horizon, window_days=window_days)

    @classmethod
    def for_signal(
        cls,
        signal_spec: str,
        *,
        horizon: str = "4h",
        window_days: int = 210,
        ic_method: IcMethod = IcMethod.DIRECTIONAL_PEARSON,
    ) -> "SourceSpec":
        """Default mapping: signal path measures directional IC."""
        return cls(ic_method=ic_method, signal_spec=signal_spec, horizon=horizon, window_days=window_days)


@dataclass(frozen=True)
class ValidationSpec:
    """Validation view of an AlphaHypothesis: hypothesis + measurement + policy."""

    hypothesis: AlphaHypothesis
    source_spec: SourceSpec
    policy: "ValidationPolicy"

    @classmethod
    def from_hypothesis(
        cls,
        hypothesis: AlphaHypothesis,
        *,
        source_spec: SourceSpec,
        policy: "ValidationPolicy",
    ) -> "ValidationSpec":
        return cls(hypothesis=hypothesis, source_spec=source_spec, policy=policy)

    @property
    def hypothesis_id(self) -> str:
        return self.hypothesis.hypothesis_id

    @property
    def expected_direction(self) -> Literal["long", "short", "neutral", "both"]:
        return self.hypothesis.expected_direction

    @property
    def falsifiable_ic_range(self) -> tuple[float, float]:
        return self.hypothesis.falsifiable_ic_range

    @property
    def invalidation_condition(self) -> str:
        return self.hypothesis.invalidation_condition

    @property
    def effective_regime(self) -> str:
        return self.hypothesis.effective_regime

