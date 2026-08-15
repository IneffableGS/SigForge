"""Node 5: stale event_risk semantics removed from active paths."""

from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.fusion import fuse_decision
from sigforge.layer4_decision.schema import (
    AnalystReport,
    DebateConclusion,
    DebateRound,
    RiskAssessment,
)
from types import SimpleNamespace


def _bars(n: int = 30):
    return [
        OHLCVBar(
            timestamp=i * 3_600_000,
            open=100,
            high=101,
            low=99,
            close=100,
            volume=10.0,
        )
        for i in range(n)
    ]


def _debate(bias: str, confidence: float):
    return DebateConclusion(
        bias=bias,
        confidence=confidence,
        summary="test",
        rounds=[
            DebateRound(
                round_num=1,
                bull_thesis="up",
                bear_thesis="down",
                bull_confidence=confidence,
                bear_confidence=1.0 - confidence,
            )
        ],
    )


def _risk():
    return RiskAssessment(approved=True, risk_score=0.2, notes=[])


def _pm():
    return PortfolioManagerAgent(
        weights={
            "ranging": {
                "technical": 0.5,
                "flow": 0.2,
                "macro": 0.15,
                "sentiment": 0.15,
            }
        }
    )


def _bullish():
    return [
        AnalystReport(agent_id="technical", bias="long", confidence=0.55, thesis="up"),
        AnalystReport(agent_id="flow", bias="long", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="long", confidence=0.5, thesis="sent"),
    ]


def test_pm_ignores_stale_event_risk_regime() -> None:
    pm = _pm()
    d = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish(),
        _debate("long", 0.5),
        _risk(),
        "event_risk",  # stale regime string must be ignored (state-only)
        venue_min_size_pct=0.044252,
    )
    assert d is not None
    assert d.action == "open_long"
    assert d.position_size == pytest_approx(0.044252)


def test_fusion_ignores_stale_event_risk_regime() -> None:
    v = fuse_decision(
        forecast=SimpleNamespace(direction_prob=0.6, confidence=0.9),
        regime="event_risk",
        event_shock=None,
    )
    assert v.action == "open_long"


def test_legacy_regime_engine_v2_marked_deprecated() -> None:
    doc = RegimeEngineV2.__doc__ or ""
    assert "deprecated" in doc.lower()
    assert "RegimeEngineV3" in doc


def pytest_approx(value):
    import pytest

    return pytest.approx(value, abs=1e-4)
