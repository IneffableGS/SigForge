"""Regime-aware Alpha Routing (Adaptive Alpha B).

Maps the current market regime + per-family AlphaScore regime performance into
a per-family weighting recommendation consumable as a bandit prior. Output is
RECOMMENDATION ONLY: never auto-trades, never writes OMS/truth/safety.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RegimeAlphaRoutingConfig:
    min_evidence: int = 10  # regime_samples required per family to be eligible
    fallback_uniform: bool = True
    temperature: float = 1.0


@dataclass(frozen=True)
class AlphaRoutingRecommendation:
    regime: str
    family_weights: dict[str, float]
    evidence: dict[str, int] = field(default_factory=dict)
    recommendation_only: bool = True
    source: str = "regime_alpha_routing"

    def to_bandit_prior(self) -> dict[str, float]:
        """Bandit-compatible prior (family -> weight)."""

        return dict(self.family_weights)


def _softmax(values: dict[str, float], temperature: float) -> dict[str, float]:
    scaled = {k: v / temperature for k, v in values.items()}
    m = max(scaled.values(), default=0.0)
    exps = {k: math.exp(v - m) for k, v in scaled.items()}
    total = sum(exps.values())
    if total <= 0:
        return {k: 1.0 / len(exps) for k in exps}
    return {k: v / total for k, v in exps.items()}


def route_alpha_by_regime(
    *,
    regime: str,
    alpha_scores: dict[str, Any],
    config: RegimeAlphaRoutingConfig | None = None,
) -> AlphaRoutingRecommendation:
    """Weight alpha families by their performance in ``regime`` (recommendation)."""

    config = config or RegimeAlphaRoutingConfig()
    evidence: dict[str, int] = {}
    scores: dict[str, float] = {}
    for family, score in alpha_scores.items():
        regime_samples = int(
            (score.regime_samples or {}).get(regime, 0)
        )
        regime_score = (score.regime_scores or {}).get(regime)
        evidence[family] = regime_samples
        if regime_score is not None:
            scores[family] = float(regime_score)

    eligible = {
        f: s for f, s in scores.items() if evidence[f] >= config.min_evidence
    }
    if eligible:
        weights = {f: 0.0 for f in alpha_scores}
        weights.update(_softmax(eligible, config.temperature))
        return AlphaRoutingRecommendation(
            regime=regime,
            family_weights=weights,
            evidence=evidence,
        )
    if config.fallback_uniform and alpha_scores:
        uniform = {f: 1.0 / len(alpha_scores) for f in alpha_scores}
        return AlphaRoutingRecommendation(
            regime=regime,
            family_weights=uniform,
            evidence=evidence,
        )
    return AlphaRoutingRecommendation(
        regime=regime,
        family_weights={},
        evidence=evidence,
    )
