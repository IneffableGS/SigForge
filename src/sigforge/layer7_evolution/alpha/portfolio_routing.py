"""AlphaScore -> portfolio allocation routing (Phase AL-1 C).

Connects ``AlphaScoreSet`` into the existing L4 ``PortfolioAdvisor`` output as
an advisory-only allocation recommendation. Consumes the correlation-based
``PortfolioAdvice`` unchanged and optionally tilts per-symbol weights by family
alpha quality. RECOMMENDATION ONLY: never modifies PortfolioEngine hard sizing,
never touches OMS/truth/safety/execution.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from sigforge.layer4_decision.portfolio_advisor import PortfolioAdvice


def _softmax(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    m = max(values.values())
    exps = {k: math.exp(v - m) for k, v in values.items()}
    total = sum(exps.values())
    if total <= 0:
        return {k: 1.0 / len(exps) for k in exps}
    return {k: v / total for k, v in exps.items()}


def _normalize(weights: dict[str, float]) -> dict[str, float]:
    total = sum(weights.values())
    if total <= 0:
        return {k: 1.0 / len(weights) for k in weights} if weights else {}
    return {k: v / total for k, v in weights.items()}


@dataclass(frozen=True)
class AllocationRecommendation:
    """Advisory allocation output from AlphaScoreSet + portfolio advisor."""

    family_weights: dict[str, float]
    symbol_weights: dict[str, float] | None = None
    recommendation_only: bool = True
    source: str = "alpha_portfolio_routing"
    detail: dict[str, Any] = field(default_factory=dict)

    def to_metadata(self) -> dict[str, Any]:
        """Convert to decision-state / Prediction.extensions metadata."""

        return {
            "allocation_recommendation": {
                "family_weights": dict(self.family_weights),
                "symbol_weights": (
                    dict(self.symbol_weights) if self.symbol_weights else None
                ),
                "recommendation_only": self.recommendation_only,
                "source": self.source,
                "detail": dict(self.detail),
            }
        }


class AlphaPortfolioRouter:
    """Pure adapter: AlphaScoreSet (+ PortfolioAdvice) -> allocation recommendation."""

    def __init__(
        self,
        *,
        alpha_tilt_strength: float = 0.25,
        min_weight: float = 0.05,
    ) -> None:
        self._tilt = float(alpha_tilt_strength)
        self._min_weight = float(min_weight)

    def recommend(
        self,
        alpha_scores: Any,
        *,
        base_advice: PortfolioAdvice | None = None,
        symbol_family_map: dict[str, str] | None = None,
    ) -> AllocationRecommendation:
        """Build an advisory allocation from alpha scores and optional advice.

        Args:
            alpha_scores: ``AlphaScoreSet`` or mapping of family -> score object
                with a ``score`` attribute.
            base_advice: correlation-based ``PortfolioAdvice`` (unchanged pass-
                through unless a ``symbol_family_map`` enables alpha tilting).
            symbol_family_map: optional symbol -> family mapping used to tilt
                the correlation weights toward higher-quality alpha families.

        Returns:
            AllocationRecommendation (advisory only).
        """

        scores = self._family_scores(alpha_scores)
        detail: dict[str, Any] = {}

        family_weights = _softmax(
            {f: s for f, s in scores.items() if s is not None}
        )
        unscored = [f for f in scores if scores[f] is None]
        if family_weights:
            floor = min(self._min_weight, 1.0 / max(len(scores), 1))
            for f in unscored:
                family_weights[f] = floor
            family_weights = _normalize(family_weights)
        elif scores:
            family_weights = _normalize({f: 1.0 for f in scores})
        detail["family_weights"] = dict(family_weights)
        detail["families_scored"] = sorted(
            f for f, s in scores.items() if s is not None
        )
        detail["families_unscored"] = sorted(unscored)

        symbol_weights: dict[str, float] | None = None
        if base_advice is not None:
            symbol_weights = dict(base_advice.symbol_weights)
            detail["alpha_tilt_applied"] = False
            if symbol_family_map and family_weights:
                boosts: dict[str, float] = {}
                for symbol, family in symbol_family_map.items():
                    if symbol in symbol_weights:
                        boosts[symbol] = family_weights.get(family, 0.0)
                if boosts:
                    tilted = {
                        s: w * (1.0 + self._tilt * boosts.get(s, 0.0))
                        for s, w in symbol_weights.items()
                    }
                    symbol_weights = _normalize(tilted)
                    detail["alpha_tilt_applied"] = True
                    detail["alpha_tilt_strength"] = self._tilt
            detail["base_advice_correlation_warning"] = (
                base_advice.correlation_warning
            )

        return AllocationRecommendation(
            family_weights=family_weights,
            symbol_weights=symbol_weights,
            detail=detail,
        )

    @staticmethod
    def _family_scores(alpha_scores: Any) -> dict[str, float | None]:
        if alpha_scores is None:
            return {}
        if hasattr(alpha_scores, "scores"):
            alpha_scores = alpha_scores.scores
        out: dict[str, float | None] = {}
        for family, score in dict(alpha_scores).items():
            value = getattr(score, "score", None)
            out[str(family)] = float(value) if value is not None else None
        return out
