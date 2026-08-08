"""B: Regime-aware Alpha Routing tests (recommendation only)."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.evaluation import AlphaScore
from sigforge.layer7_evolution.alpha.regime_routing import (
    AlphaRoutingRecommendation,
    RegimeAlphaRoutingConfig,
    route_alpha_by_regime,
)


def _score(regime_scores: dict[str, float], regime_samples: dict[str, int]) -> AlphaScore:
    return AlphaScore(
        kind="paper_alpha",
        samples=sum(regime_samples.values()),
        regime_scores=regime_scores,
        regime_samples=regime_samples,
    )


def test_weights_prefer_higher_regime_score() -> None:
    scores = {
        "school_a": _score({"trending": 0.05}, {"trending": 20}),
        "school_b": _score({"trending": -0.02}, {"trending": 20}),
    }
    rec = route_alpha_by_regime(regime="trending", alpha_scores=scores)
    assert isinstance(rec, AlphaRoutingRecommendation)
    assert rec.recommendation_only is True
    assert abs(sum(rec.family_weights.values()) - 1.0) < 1e-9
    assert rec.family_weights["school_a"] > rec.family_weights["school_b"]
    assert rec.evidence == {"school_a": 20, "school_b": 20}


def test_insufficient_evidence_uniform_fallback() -> None:
    scores = {
        "school_a": _score({"trending": 0.1}, {"trending": 3}),
        "school_b": _score({"trending": 0.2}, {"trending": 3}),
    }
    rec = route_alpha_by_regime(
        regime="trending",
        alpha_scores=scores,
        config=RegimeAlphaRoutingConfig(min_evidence=10),
    )
    assert rec.family_weights == {"school_a": 0.5, "school_b": 0.5}


def test_mixed_evidence_only_eligible_weighted() -> None:
    scores = {
        "school_a": _score({"trending": 0.1}, {"trending": 20}),
        "school_b": _score({"trending": 0.2}, {"trending": 2}),
    }
    rec = route_alpha_by_regime(regime="trending", alpha_scores=scores)
    # only school_a is eligible -> it absorbs the full weight
    assert rec.family_weights["school_a"] == 1.0
    assert rec.family_weights["school_b"] == 0.0


def test_missing_regime_score_uniform_fallback() -> None:
    scores = {
        "school_a": _score({"ranging": 0.1}, {"ranging": 20}),
        "school_b": _score({"ranging": 0.1}, {"ranging": 20}),
    }
    rec = route_alpha_by_regime(
        regime="trending",
        alpha_scores=scores,
        config=RegimeAlphaRoutingConfig(min_evidence=10),
    )
    assert rec.family_weights == {"school_a": 0.5, "school_b": 0.5}


def test_to_bandit_prior_shape() -> None:
    scores = {
        "school_a": _score({"trending": 0.05}, {"trending": 20}),
        "school_b": _score({"trending": -0.02}, {"trending": 20}),
    }
    rec = route_alpha_by_regime(regime="trending", alpha_scores=scores)
    prior = rec.to_bandit_prior()
    assert set(prior) == {"school_a", "school_b"}
    assert abs(sum(prior.values()) - 1.0) < 1e-9
