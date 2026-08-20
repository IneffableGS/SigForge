from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.layer7_evolution.alpha.strategy_candidate import (
    CandidateStatus,
    StrategyCandidate,
    candidate_from_research,
    certify_candidate,
)
from sigforge.layer7_evolution.alpha.research_evaluation import ResearchResult


def _research(**overrides) -> ResearchResult:
    base = dict(
        symbol="BTC/USDT",
        horizon=6,
        regime="trending",
        direction="long",
        sample_count=60,
        model_version="v1",
        feature_version="v1",
        dataset_version="d1",
        cost_model_version="c1",
        gross_edge_bps=Decimal("40"),
        cost_bps=Decimal("15"),
        net_edge_bps=Decimal("25"),
        ci_low_bps=Decimal("25"),
        ci_high_bps=Decimal("40"),
        accuracy=0.6,
        brier_score=None,
        timestamp=datetime.now(timezone.utc),
    )
    base.update(overrides)
    return ResearchResult(**base)


def test_candidate_from_positive_research_is_qualified() -> None:
    candidate = candidate_from_research(_research(), strategy_id="s1")
    assert candidate is not None
    assert candidate.symbol == "BTC/USDT"
    assert candidate.status == CandidateStatus.EVALUATING
    assert candidate.net_ci_low_bps == Decimal("25")


def test_candidate_requires_sufficient_sample() -> None:
    candidate = candidate_from_research(_research(sample_count=10), strategy_id="s1")
    assert candidate is None


def test_certify_positive_ci_lower_passes() -> None:
    candidate = candidate_from_research(_research(), strategy_id="s1")
    ok, reasons = certify_candidate(candidate, min_net_ci_low_bps=Decimal("22"), min_samples=50)
    assert ok is True
    assert reasons == []


def test_certify_ci_below_threshold_fails() -> None:
    candidate = candidate_from_research(_research(ci_low_bps=Decimal("10")), strategy_id="s1")
    ok, reasons = certify_candidate(candidate, min_net_ci_low_bps=Decimal("22"), min_samples=50)
    assert ok is False
    assert any("CI" in r for r in reasons)


def test_certify_negative_net_edge_fails() -> None:
    candidate = candidate_from_research(_research(net_edge_bps=Decimal("-5")), strategy_id="s1")
    ok, reasons = certify_candidate(candidate, min_net_ci_low_bps=Decimal("22"), min_samples=50)
    assert ok is False
    assert any("NET_EDGE" in r for r in reasons)


def test_certify_insufficient_sample_fails() -> None:
    candidate = candidate_from_research(_research(sample_count=10), strategy_id="s1")
    if candidate is not None:
        ok, reasons = certify_candidate(candidate, min_net_ci_low_bps=Decimal("22"), min_samples=50)
        assert ok is False
        assert any("SAMPLE" in r for r in reasons)
