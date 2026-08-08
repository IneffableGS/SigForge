"""Alpha -> Bandit prior adapter (Phase AL-1 B).

Maps AlphaScore composite scores and (optionally) a regime-routing
recommendation into a normalized per-family bandit prior. Recommendation only:
never auto-trades, never writes OMS/truth/safety.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BanditPriorConfig:
    weight_alpha_score: float = 0.7
    weight_regime: float = 0.3


@dataclass(frozen=True)
class StrategyRecommendation:
    family_weights: dict[str, float]
    source: str = "alpha_bandit_adapter"
    recommendation_only: bool = True
    detail: dict[str, Any] = field(default_factory=dict)

    def to_bandit_prior(self) -> dict[str, float]:
        return dict(self.family_weights)


def _softmax(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    m = max(values.values())
    exps = {k: math.exp(v - m) for k, v in values.items()}
    total = sum(exps.values())
    if total <= 0:
        return {k: 1.0 / len(exps) for k in exps}
    return {k: v / total for k, v in exps.items()}


class BanditPriorAdapter:
    """Pure adapter: AlphaScore (+ regime routing) -> bandit prior weights."""

    def __init__(self, config: BanditPriorConfig | None = None) -> None:
        self._config = config or BanditPriorConfig()

    def from_alpha_scores(
        self,
        alpha_scores: dict[str, Any],
        regime_routing: Any | None = None,
    ) -> StrategyRecommendation:
        """Combine per-family composite scores and regime recommendation."""

        score_weights = _softmax(
            {
                f: float(score.score)
                for f, score in alpha_scores.items()
                if getattr(score, "score", None) is not None
            }
        )
        if not score_weights:
            score_weights = {f: 1.0 / len(alpha_scores) for f in alpha_scores}

        regime_weights: dict[str, float] = {}
        if regime_routing is not None:
            regime_weights = dict(getattr(regime_routing, "family_weights", {}) or {})

        combined: dict[str, float] = {}
        for family in alpha_scores:
            combined[family] = (
                self._config.weight_alpha_score * score_weights.get(family, 0.0)
                + self._config.weight_regime * regime_weights.get(family, 0.0)
            )
        total = sum(combined.values())
        if total > 0:
            combined = {k: v / total for k, v in combined.items()}
        else:
            combined = {k: 1.0 / len(combined) for k in combined}

        return StrategyRecommendation(
            family_weights=combined,
            source="alpha_bandit_adapter",
            detail={
                "score_weights": score_weights,
                "regime_weights": regime_weights,
            },
        )
