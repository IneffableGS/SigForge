"""Node 3: EventShock integration into PM + Fusion (direction-aware veto,
confidence cap / size mult, venue floor only when tier=none)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from sigforge.application.decision_pipeline import run_council
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.fusion import fuse_decision
from sigforge.layer4_decision.schema import (
    AnalystReport,
    DebateConclusion,
    DebateRound,
    RiskAssessment,
)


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


def _bearish():
    return [
        AnalystReport(agent_id="technical", bias="short", confidence=0.55, thesis="down"),
        AnalystReport(agent_id="flow", bias="short", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="short", confidence=0.5, thesis="sent"),
    ]


def test_pm_block_all_holds() -> None:
    pm = _pm()
    d = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish(),
        _debate("long", 0.5),
        _risk(),
        "ranging",
        event_shock={
            "tier": "major",
            "block_all_opens": True,
            "blocked_directions": [],
            "size_mult": 1.0,
            "confidence_cap": 0.5,
        },
    )
    assert d is not None
    assert d.action == "hold"
    assert d.position_size == 0.0
    assert "event_shock_block_all" in (d.rationale or "")


def test_pm_directional_veto_blocks_adverse_direction() -> None:
    pm = _pm()
    d = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish(),
        _debate("long", 0.5),
        _risk(),
        "ranging",
        event_shock={
            "tier": "major",
            "block_all_opens": False,
            "blocked_directions": ["long"],
            "size_mult": 0.75,
            "confidence_cap": None,
        },
    )
    assert d is not None
    assert d.action == "hold"
    assert "event_shock_directional_veto:long" in (d.rationale or "")


def test_pm_allows_same_direction_with_reduced_size() -> None:
    pm = _pm()
    d = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bearish(),
        _debate("short", 0.5),
        _risk(),
        "ranging",
        venue_min_size_pct=0.044252,
        event_shock={
            "tier": "major",
            "block_all_opens": False,
            "blocked_directions": ["long"],
            "size_mult": 0.75,
            "confidence_cap": None,
        },
    )
    assert d is not None
    assert d.action == "open_short"
    # natural = 0.04 (conf 0.5); major same-side -> x0.75 = 0.03; floor skipped.
    assert d.position_size == pytest_approx(0.03)


def test_pm_medium_applies_conf_cap_and_size_mult_without_floor() -> None:
    pm = _pm()
    d = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        _bullish(),
        _debate("long", 0.5),
        _risk(),
        "ranging",
        venue_min_size_pct=0.044252,
        event_shock={
            "tier": "medium",
            "block_all_opens": False,
            "blocked_directions": [],
            "size_mult": 0.5,
            "confidence_cap": 0.6,
        },
    )
    assert d is not None
    assert d.action == "open_long"
    # conf 0.5 unchanged by cap 0.6; natural 0.04 x0.5 = 0.02; floor NOT applied.
    assert d.position_size == pytest_approx(0.02)


def test_fusion_block_all_flats() -> None:
    v = fuse_decision(
        forecast=SimpleNamespace(direction_prob=0.6, confidence=0.9),
        regime="ranging",
        event_shock={"block_all_opens": True, "blocked_directions": []},
    )
    assert v.action == "hold"
    assert v.direction_reason == "event_shock block_all"


def test_fusion_directional_veto_flats() -> None:
    v = fuse_decision(
        forecast=SimpleNamespace(direction_prob=0.6, confidence=0.9),
        regime="ranging",
        event_shock={"block_all_opens": False, "blocked_directions": ["long"]},
    )
    assert v.action == "hold"
    assert "event_shock veto long" in v.direction_reason


def test_fusion_confidence_cap_applied() -> None:
    v = fuse_decision(
        forecast=SimpleNamespace(direction_prob=0.6, confidence=0.9),
        regime="ranging",
        event_shock={"block_all_opens": False, "blocked_directions": [], "confidence_cap": 0.4},
    )
    assert v.action == "open_long"
    assert v.confidence <= 0.4 + 1e-6


def test_fusion_ignores_stale_event_risk_regime() -> None:
    """Regime is state-only: a stale 'event_risk' string must NOT veto."""
    v = fuse_decision(
        forecast=SimpleNamespace(direction_prob=0.6, confidence=0.9),
        regime="event_risk",
        event_shock=None,
    )
    assert v.action == "open_long"


# ------------------------------------------------------------ wiring seam


class _RecorderDecision:
    def __init__(self):
        self.received = []

    async def analyze(self, *args, **kwargs):
        self.received.append(kwargs.get("event_shock"))
        return {"decision": None}, None


class _FakeExchange:
    def market_filters(self, symbol):
        return {"min_qty": "0.01", "step_size": "0.01", "min_notional": "5"}


class _FakeRepository:
    def load_risk_state(self):
        return {"equity_usdt": "120.0"}


class _FakePipeline:
    exchange = _FakeExchange()


class _WiringApp:
    mode = "live"

    def __init__(self, decision):
        self.decision = decision
        self.pipeline = _FakePipeline()
        self.repository = _FakeRepository()


def test_run_council_passes_event_shock_from_snapshot() -> None:
    decision = _RecorderDecision()
    app = _WiringApp(decision)
    snapshot = MarketSnapshot(
        symbol="SOL/USDT",
        ohlcv=[OHLCVBar(timestamp=0, open=75, high=76, low=74, close=75.86, volume=1.0)],
        metadata={"event_shock": {"tier": "medium", "block_all_opens": False}},
    )
    asyncio.run(
        run_council(app, "SOL/USDT", snapshot, None, None, None, trace_id="t")
    )
    assert decision.received == [{"tier": "medium", "block_all_opens": False}]


def pytest_approx(value):
    import pytest

    return pytest.approx(value, abs=1e-4)
