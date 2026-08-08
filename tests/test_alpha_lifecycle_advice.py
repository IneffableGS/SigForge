"""Phase AL-2 D: Alpha Lifecycle Management tests."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.evaluation import AlphaScore, AlphaScoreSet
from sigforge.layer7_evolution.alpha.lifecycle_advice import (
    AlphaLifecycleAdvisor,
    LifecycleAdvice,
)
from sigforge.layer7_evolution.alpha.strategy_registry import StrategyRegistry


def _score(
    *,
    samples: int = 20,
    ic: float | None = None,
    stability: float | None = None,
    score: float | None = None,
) -> AlphaScore:
    return AlphaScore(
        kind="shadow_alpha",
        samples=samples,
        ic=ic,
        stability=stability,
        score=score,
    )


def _set(**scores: AlphaScore) -> AlphaScoreSet:
    return AlphaScoreSet(scores=scores)


def test_strong_alpha_suggests_validated() -> None:
    advice = AlphaLifecycleAdvisor().advise(
        _set(momentum=_score(ic=0.15, stability=0.9, score=0.5))
    )
    assert len(advice) == 1
    item = advice[0]
    assert isinstance(item, LifecycleAdvice)
    assert item.suggested_status == "validated"
    assert item.reason_primary == "GATE_PASSED"
    assert item.recommendation_only is True


def test_negative_ic_suggests_deprecated() -> None:
    advice = AlphaLifecycleAdvisor().advise(
        _set(momentum=_score(ic=-0.1, stability=0.9, score=0.2))
    )
    assert advice[0].suggested_status == "deprecated"
    assert advice[0].reason_primary == "IC_BELOW_RANGE"


def test_low_stability_suggests_decay() -> None:
    advice = AlphaLifecycleAdvisor().advise(
        _set(momentum=_score(ic=0.1, stability=0.4, score=0.05))
    )
    assert advice[0].suggested_status == "shadow"
    assert advice[0].reason_primary == "DECAY"


def test_low_stability_with_bad_score_suggests_deprecated() -> None:
    advice = AlphaLifecycleAdvisor().advise(
        _set(momentum=_score(ic=0.1, stability=0.4, score=-0.2))
    )
    assert advice[0].suggested_status == "deprecated"
    assert advice[0].reason_primary == "DECAY"


def test_insufficient_samples() -> None:
    advice = AlphaLifecycleAdvisor().advise(
        _set(momentum=_score(samples=3))
    )
    assert advice[0].suggested_status == "candidate"
    assert advice[0].reason_primary == "SAMPLE_INSUFFICIENT"


def test_negative_composite_score() -> None:
    advice = AlphaLifecycleAdvisor().advise(
        _set(momentum=_score(ic=0.05, stability=0.8, score=-0.02))
    )
    assert advice[0].suggested_status == "deprecated"
    assert advice[0].reason_primary == "PERFORMANCE_DEGRADED"


def test_registry_status_reflected_but_not_mutated() -> None:
    registry = StrategyRegistry()
    registry.register("s1", "momentum")
    registry.transition("s1", "shadow", reason="SHADOW_ENTRY")
    advisor = AlphaLifecycleAdvisor()
    advice = advisor.advise(
        _set(momentum=_score(ic=0.15, stability=0.9, score=0.5)),
        registry=registry,
    )
    assert advice[0].current_status == "shadow"
    # Advisor must not execute transitions.
    assert registry.get("s1").status == "shadow"


def test_empty_scores() -> None:
    assert AlphaLifecycleAdvisor().advise(_set()) == []
