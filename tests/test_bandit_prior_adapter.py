"""Phase AL-1 B: Alpha -> Bandit prior adapter tests."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.evaluation import AlphaScore
from sigforge.layer7_evolution.alpha.regime_routing import (
    AlphaRoutingRecommendation,
)
from sigforge.layer7_evolution.bandit.prior import (
    BanditPriorAdapter,
    StrategyRecommendation,
)


def _score(score: float) -> AlphaScore:
    return AlphaScore(kind="shadow_alpha", samples=20, score=score)


def test_score_weights_normalized_and_monotonic() -> None:
    adapter = BanditPriorAdapter()
    rec = adapter.from_alpha_scores(
        {"school_a": _score(0.5), "school_b": _score(0.1)}
    )
    assert isinstance(rec, StrategyRecommendation)
    assert rec.recommendation_only is True
    assert abs(sum(rec.family_weights.values()) - 1.0) < 1e-9
    assert rec.family_weights["school_a"] > rec.family_weights["school_b"]


def test_regime_routing_blends_weights() -> None:
    adapter = BanditPriorAdapter()
    regime = AlphaRoutingRecommendation(
        regime="trending",
        family_weights={"school_a": 0.9, "school_b": 0.1},
        evidence={"school_a": 20, "school_b": 20},
    )
    rec = adapter.from_alpha_scores(
        {"school_a": _score(0.1), "school_b": _score(0.1)},
        regime_routing=regime,
    )
    assert abs(sum(rec.family_weights.values()) - 1.0) < 1e-9
    assert rec.family_weights["school_a"] > rec.family_weights["school_b"]


def test_all_scores_none_uniform_fallback() -> None:
    adapter = BanditPriorAdapter()
    rec = adapter.from_alpha_scores(
        {"school_a": _score(None), "school_b": _score(None)}
    )
    assert rec.family_weights == {"school_a": 0.5, "school_b": 0.5}


def test_to_bandit_prior_shape() -> None:
    adapter = BanditPriorAdapter()
    rec = adapter.from_alpha_scores({"school_a": _score(0.5), "school_b": _score(0.1)})
    prior = rec.to_bandit_prior()
    assert set(prior) == {"school_a", "school_b"}
    assert abs(sum(prior.values()) - 1.0) < 1e-9
