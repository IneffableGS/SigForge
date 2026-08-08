"""Phase AL-2 B: Strategy Selection Engine tests."""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.evaluation import AlphaScore, AlphaScoreSet
from sigforge.layer7_evolution.alpha.regime_routing import (
    AlphaRoutingRecommendation,
)
from sigforge.layer7_evolution.alpha.strategy_registry import StrategyRegistry
from sigforge.layer7_evolution.alpha.strategy_selection import (
    StrategySelection,
    StrategySelectionEngine,
)
from sigforge.layer7_evolution.bandit.prior import StrategyRecommendation


def _score(score: float, *, ic: float | None = None, samples: int = 20) -> AlphaScore:
    return AlphaScore(kind="shadow_alpha", samples=samples, score=score, ic=ic)


def _scores(**scores: float) -> AlphaScoreSet:
    return AlphaScoreSet(
        scores={name: _score(value) for name, value in scores.items()}
    )


def test_selection_uses_bandit_prior_weights() -> None:
    engine = StrategySelectionEngine()
    prior = StrategyRecommendation(
        family_weights={"momentum": 0.8, "carry": 0.2}
    )
    selection = engine.select(
        _scores(momentum=0.1, carry=0.1),
        bandit_prior=prior,
    )
    assert isinstance(selection, StrategySelection)
    assert selection.recommendation_only is True
    assert abs(sum(selection.weights.values()) - 1.0) < 1e-9
    assert selection.selected[0] == "momentum"
    assert selection.evidence["momentum"]["bandit_weight"] == 0.8


def test_alpha_fallback_when_no_prior() -> None:
    selection = StrategySelectionEngine().select(
        _scores(momentum=0.9, mean_reversion=0.1)
    )
    assert selection.selected[0] == "momentum"
    assert selection.weights["momentum"] > selection.weights["mean_reversion"]
    assert "alpha_score_fallback" in selection.rationale


def test_registry_filters_deprecated_families() -> None:
    registry = StrategyRegistry()
    registry.register("s1", "momentum")
    registry.register("s2", "carry")
    registry.transition("s2", "deprecated", reason="DECAY")
    selection = StrategySelectionEngine().select(
        _scores(momentum=0.5, carry=0.9),
        bandit_prior={"momentum": 0.4, "carry": 0.6},
        registry=registry,
    )
    assert "carry" not in selection.selected
    assert "carry" not in selection.weights
    assert selection.selected == ["momentum"]


def test_regime_context_recorded() -> None:
    regime = AlphaRoutingRecommendation(
        regime="trending",
        family_weights={"momentum": 0.9, "carry": 0.1},
        evidence={"momentum": 20, "carry": 20},
    )
    selection = StrategySelectionEngine().select(
        _scores(momentum=0.5, carry=0.5),
        bandit_prior={"momentum": 0.5, "carry": 0.5},
        regime=regime,
    )
    assert selection.regime == "trending"
    assert selection.evidence["momentum"]["bandit_weight"] == 0.5


def test_top_k_caps_selection() -> None:
    selection = StrategySelectionEngine().select(
        _scores(a=0.8, b=0.5, c=0.2),
        top_k=2,
    )
    assert len(selection.selected) == 2
    assert abs(sum(selection.weights.values()) - 1.0) < 1e-9


def test_empty_input() -> None:
    selection = StrategySelectionEngine().select(_scores())
    assert selection.selected == []
    assert selection.weights == {}
    assert selection.rationale == "No candidate strategies available"


def test_to_metadata_advisory_only() -> None:
    selection = StrategySelectionEngine().select(_scores(momentum=0.5))
    meta = selection.to_metadata()
    assert meta["strategy_selection"]["recommendation_only"] is True
    assert meta["strategy_selection"]["selected"] == ["momentum"]
