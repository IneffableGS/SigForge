"""Tests for regime v2 probability-weighted L4 decision pipeline."""
from __future__ import annotations

import pytest
from unittest.mock import Mock, patch

from sigforge.layer4_decision.regime import detect_regime, detect_regime_with_probability
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer4_decision.schema import (
    AnalystReport,
    DebateConclusion,
    RiskAssessment,
)


def _make_snapshot(bars=None, fear_greed=50):
    if bars is None:
        bars = [
            OHLCVBar(timestamp=0, open=100, high=102, low=99, close=101, volume=1000),
            OHLCVBar(timestamp=1, open=101, high=104, low=100, close=103, volume=1200),
        ]
    return MarketSnapshot(symbol="BTC/USDT", ohlcv=bars, fear_greed_index=fear_greed)


def _make_reports():
    return [
        AnalystReport(
            agent_id="technical",
            bias="long",
            confidence=0.7,
            thesis="Bullish trend",
            evidence=["MA crossover"],
        ),
        AnalystReport(
            agent_id="sentiment",
            bias="long",
            confidence=0.6,
            thesis="Positive sentiment",
            evidence=["News positive"],
        ),
    ]


def _make_debate():
    return DebateConclusion(
        bias="long",
        confidence=0.65,
        summary="Bullish consensus with limited downside risk",
    )


def _make_risk(approved=True):
    return RiskAssessment(
        approved=approved,
        risk_score=0.3,
        
    )


class TestDetectRegimeWithProbability:
    def test_returns_assessment_with_probability(self):
        snapshot = _make_snapshot()
        reports = _make_reports()
        assessment = detect_regime_with_probability(snapshot, reports)
        assert assessment.dominant_regime in ("trending", "ranging", "high_volatility", "event_risk")
        assert isinstance(assessment.regime_probability, dict)
        assert abs(sum(assessment.regime_probability.values()) - 1.0) < 1e-6
        assert 0.0 <= assessment.confidence <= 1.0

    def test_dominant_matches_legacy_detect_regime(self):
        snapshot = _make_snapshot()
        reports = _make_reports()
        legacy = detect_regime(snapshot, reports)
        assessment = detect_regime_with_probability(snapshot, reports)
        assert legacy == assessment.dominant_regime


class TestPortfolioManagerProbabilityWeights:
    def _make_pm(self):
        return PortfolioManagerAgent(
            weights={
                "trending": {"technical": 0.6, "sentiment": 0.4},
                "ranging": {"technical": 0.3, "sentiment": 0.7},
                "high_volatility": {"technical": 0.5, "sentiment": 0.5},
                "default": {"technical": 0.4, "sentiment": 0.6},
            }
        )

    def test_legacy_single_regime_weights(self):
        pm = self._make_pm()
        weights = pm._resolve_regime_weights("trending", None)
        assert weights == {"technical": 0.6, "sentiment": 0.4}

    def test_probability_weighted_blends_regimes(self):
        pm = self._make_pm()
        regime_probs = {"trending": 0.7, "ranging": 0.3}
        weights = pm._resolve_regime_weights("trending", regime_probs)
        # technical: 0.6*0.7 + 0.3*0.3 = 0.42 + 0.09 = 0.51
        # sentiment: 0.4*0.7 + 0.7*0.3 = 0.28 + 0.21 = 0.49
        assert abs(weights["technical"] - 0.51) < 1e-6
        assert abs(weights["sentiment"] - 0.49) < 1e-6

    def test_empty_probability_falls_back_to_single_regime(self):
        pm = self._make_pm()
        weights = pm._resolve_regime_weights("ranging", {})
        assert weights == {"technical": 0.3, "sentiment": 0.7}

    def test_none_probability_falls_back_to_single_regime(self):
        pm = self._make_pm()
        weights = pm._resolve_regime_weights("ranging", None)
        assert weights == {"technical": 0.3, "sentiment": 0.7}

    def test_decide_accepts_regime_probability(self):
        pm = self._make_pm()
        snapshot = _make_snapshot()
        reports = _make_reports()
        debate = _make_debate()
        risk = _make_risk()

        regime_probs = {"trending": 0.8, "ranging": 0.2}
        decision = pm.decide(
            "BTC/USDT",
            snapshot,
            reports,
            debate,
            risk,
            "trending",
            has_position=False,
            regime_probability=regime_probs,
        )
        assert decision is not None
        assert decision.action in ("open_long", "open_short", "hold")

    def test_decide_without_probability_still_works(self):
        pm = self._make_pm()
        snapshot = _make_snapshot()
        reports = _make_reports()
        debate = _make_debate()
        risk = _make_risk()

        decision = pm.decide(
            "BTC/USDT",
            snapshot,
            reports,
            debate,
            risk,
            "trending",
            has_position=False,
        )
        assert decision is not None
        assert decision.action in ("open_long", "open_short", "hold")


class TestOrchestratorRegimeV2Flag:
    def test_orchestrator_has_regime_v2_flag(self):
        from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
        orch = DecisionOrchestrator()
        assert hasattr(orch, '_regime_v2_enabled')
        assert orch._regime_v2_enabled is False
