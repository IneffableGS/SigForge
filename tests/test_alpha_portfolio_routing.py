"""Phase AL-1 C: AlphaScoreSet -> portfolio allocation routing tests."""

from __future__ import annotations

import pytest

from sigforge.layer4_decision.portfolio_advisor import PortfolioAdvice
from sigforge.layer7_evolution.alpha.evaluation import AlphaScore, AlphaScoreSet
from sigforge.layer7_evolution.alpha.portfolio_routing import (
    AllocationRecommendation,
    AlphaPortfolioRouter,
)


def _score(score: float | None) -> AlphaScore:
    return AlphaScore(kind="shadow_alpha", samples=20, score=score)


def _set(**scores: float | None) -> AlphaScoreSet:
    return AlphaScoreSet(
        scores={name: _score(value) for name, value in scores.items()}
    )


def test_family_weights_normalized_and_monotonic() -> None:
    rec = AlphaPortfolioRouter().recommend(
        _set(school_a=0.8, school_b=0.1)
    )
    assert isinstance(rec, AllocationRecommendation)
    assert rec.recommendation_only is True
    assert rec.source == "alpha_portfolio_routing"
    assert abs(sum(rec.family_weights.values()) - 1.0) < 1e-9
    assert rec.family_weights["school_a"] > rec.family_weights["school_b"]


def test_base_advice_passthrough_without_family_map() -> None:
    advice = PortfolioAdvice(symbol_weights={"BTC/USDT": 0.6, "ETH/USDT": 0.4})
    rec = AlphaPortfolioRouter().recommend(
        _set(school_a=0.8, school_b=0.1),
        base_advice=advice,
    )
    assert rec.symbol_weights == {"BTC/USDT": 0.6, "ETH/USDT": 0.4}
    assert rec.detail["alpha_tilt_applied"] is False


def test_alpha_tilt_shifts_symbol_weights() -> None:
    advice = PortfolioAdvice(symbol_weights={"BTC/USDT": 0.5, "ETH/USDT": 0.5})
    rec = AlphaPortfolioRouter(alpha_tilt_strength=1.0).recommend(
        _set(momentum=0.9, mean_reversion=0.1),
        base_advice=advice,
        symbol_family_map={"BTC/USDT": "momentum", "ETH/USDT": "mean_reversion"},
    )
    assert rec.detail["alpha_tilt_applied"] is True
    assert rec.symbol_weights is not None
    assert abs(sum(rec.symbol_weights.values()) - 1.0) < 1e-9
    assert rec.symbol_weights["BTC/USDT"] > rec.symbol_weights["ETH/USDT"]


def test_unscored_families_get_floor_not_zero() -> None:
    rec = AlphaPortfolioRouter().recommend(
        _set(school_a=0.8, school_b=None, school_c=None)
    )
    assert set(rec.family_weights) == {"school_a", "school_b", "school_c"}
    assert abs(sum(rec.family_weights.values()) - 1.0) < 1e-9
    assert rec.family_weights["school_a"] > rec.family_weights["school_b"] > 0.0


def test_empty_scores_returns_empty_recommendation() -> None:
    rec = AlphaPortfolioRouter().recommend(_set())
    assert rec.family_weights == {}
    assert rec.symbol_weights is None


def test_to_metadata_is_advisory_only() -> None:
    rec = AlphaPortfolioRouter().recommend(_set(school_a=0.5))
    meta = rec.to_metadata()
    payload = meta["allocation_recommendation"]
    assert payload["recommendation_only"] is True
    assert payload["family_weights"] == rec.family_weights
