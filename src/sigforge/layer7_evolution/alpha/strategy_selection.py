"""Strategy Selection Engine (Phase AL-2 B).

Consumes ``AlphaScoreSet`` + bandit prior + regime context and produces a
``StrategySelection`` recommendation. RECOMMENDATION ONLY: never auto-trades,
never writes OMS/truth/safety, never mutates bandit policy state.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any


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
class StrategySelection:
    """Advisory strategy selection output."""

    selected: list[str]
    weights: dict[str, float]
    regime: str = ""
    evidence: dict[str, dict[str, Any]] = field(default_factory=dict)
    rationale: str = ""
    recommendation_only: bool = True
    source: str = "strategy_selection_engine"

    def to_metadata(self) -> dict[str, Any]:
        return {
            "strategy_selection": {
                "selected": list(self.selected),
                "weights": dict(self.weights),
                "regime": self.regime,
                "evidence": {
                    k: dict(v) for k, v in self.evidence.items()
                },
                "rationale": self.rationale,
                "recommendation_only": self.recommendation_only,
                "source": self.source,
            }
        }


class StrategySelectionEngine:
    """Pure selector over alpha scores, bandit prior and regime context."""

    def select(
        self,
        alpha_scores: Any,
        *,
        bandit_prior: Any = None,
        regime: Any = "",
        registry: Any | None = None,
        top_k: int | None = None,
    ) -> StrategySelection:
        """Build a strategy-selection recommendation.

        Args:
            alpha_scores: ``AlphaScoreSet`` or mapping of family -> AlphaScore.
            bandit_prior: ``StrategyRecommendation`` (or mapping family -> weight);
                takes precedence over alpha-score softmax when present.
            regime: regime label or ``AlphaRoutingRecommendation`` (evidence only).
            registry: optional ``StrategyRegistry``; deprecated families are
                excluded from the candidate set.
            top_k: optional cap on the number of selected families.

        Returns:
            StrategySelection (advisory only).
        """

        scores = self._family_scores(alpha_scores)
        prior_weights = self._prior_weights(bandit_prior)
        regime_label, regime_evidence = self._regime_context(regime)

        candidates = set(scores) | set(prior_weights)
        if registry is not None:
            eligible = {
                c.family
                for c in registry.list()
                if c.status != "deprecated"
            }
            candidates &= eligible or candidates

        evidence: dict[str, dict[str, Any]] = {}
        for family in sorted(candidates):
            score = scores.get(family)
            entry: dict[str, Any] = {
                "alpha_score": (
                    float(score.score) if score is not None and score.score is not None else None
                ),
                "ic": (
                    float(score.ic) if score is not None and score.ic is not None else None
                ),
                "stability": (
                    float(score.stability)
                    if score is not None and score.stability is not None
                    else None
                ),
                "samples": int(score.samples) if score is not None else 0,
                "bandit_weight": prior_weights.get(family),
            }
            evidence[family] = entry

        if not candidates:
            return StrategySelection(
                selected=[],
                weights={},
                regime=regime_label,
                evidence=evidence,
                rationale="No candidate strategies available",
            )

        if prior_weights:
            weights = {
                f: prior_weights.get(f, 0.0) for f in candidates
            }
            weight_source = "bandit_prior"
        else:
            weights = _softmax(
                {
                    f: float(scores[f].score)
                    for f in candidates
                    if scores.get(f) is not None
                    and scores[f].score is not None
                }
            )
            weight_source = "alpha_score_fallback"
            if not weights:
                weights = {f: 1.0 / len(candidates) for f in candidates}

        weights = _normalize(weights)
        ranked = sorted(
            weights,
            key=lambda f: (weights[f], evidence[f]["samples"]),
            reverse=True,
        )
        if top_k is not None and top_k > 0:
            ranked = ranked[:top_k]
        selected_weights = _normalize({f: weights[f] for f in ranked})
        return StrategySelection(
            selected=ranked,
            weights=selected_weights,
            regime=regime_label,
            evidence=evidence,
            rationale=(
                f"Selected {len(ranked)} strateg(y/ies) "
                f"by {weight_source}"
                + (f" in regime {regime_label}" if regime_label else "")
            ),
        )

    @staticmethod
    def _family_scores(alpha_scores: Any) -> dict[str, Any]:
        if alpha_scores is None:
            return {}
        if hasattr(alpha_scores, "scores"):
            alpha_scores = alpha_scores.scores
        return {str(k): v for k, v in dict(alpha_scores).items()}

    @staticmethod
    def _prior_weights(bandit_prior: Any) -> dict[str, float]:
        if bandit_prior is None:
            return {}
        weights = getattr(bandit_prior, "family_weights", None)
        if weights is None and isinstance(bandit_prior, dict):
            weights = bandit_prior
        return {str(k): float(v) for k, v in dict(weights or {}).items()}

    @staticmethod
    def _regime_context(regime: Any) -> tuple[str, dict[str, Any]]:
        if regime is None:
            return "", {}
        if isinstance(regime, str):
            return regime, {}
        label = str(getattr(regime, "regime", "") or "")
        evidence = {
            "regime_family_weights": dict(
                getattr(regime, "family_weights", {}) or {}
            )
        }
        return label, evidence
