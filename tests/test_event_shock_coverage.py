"""F4: coverage_scope must actually gate effects per target symbol."""

from __future__ import annotations

from datetime import datetime, timezone

from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.event_shock import (
    EventShockConfig,
    evaluate_event_shock,
)
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.schema import (
    AnalystReport,
    DebateConclusion,
    DebateRound,
    RiskAssessment,
)


def _bars():
    return [
        OHLCVBar(
            timestamp=i * 3_600_000,
            open=90.0 if i % 2 == 0 else 110.0,
            high=(90.0 if i % 2 == 0 else 110.0) * 1.03,
            low=(90.0 if i % 2 == 0 else 110.0) * 0.97,
            close=90.0 if i % 2 == 0 else 110.0,
            volume=10.0,
        )
        for i in range(30)
    ]


def _item(coverage_hint: str):
    return NewsItem(
        title="event",
        url="https://example.com/e",
        published_at=datetime.now(timezone.utc),
        source="test",
        coverage_hint=coverage_hint,
    )


def _snapshot(coverage_hint: str, urgency: float = 0.9, signal: float = -0.5):
    return MarketSnapshot(
        symbol="SOL/USDT",
        ohlcv=_bars(),
        news=[_item(coverage_hint)],
        metadata={
            "news_intelligence": {
                "urgency": urgency,
                "engine": "llm",
                "news_signal": signal,
                "headline_count": 1,
                "news_available": True,
            }
        },
    )


def test_global_macro_applies_to_sol_and_btc() -> None:
    v_sol = evaluate_event_shock(
        _snapshot("global_macro"), target_symbol="SOL/USDT", config=EventShockConfig()
    )
    v_btc = evaluate_event_shock(
        _snapshot("global_macro"), target_symbol="BTC/USDT", config=EventShockConfig()
    )
    assert v_sol.applies_to_target is True
    assert v_btc.applies_to_target is True
    assert v_sol.tier == "major"


def test_per_asset_event_only_applies_to_its_symbol() -> None:
    v_sol = evaluate_event_shock(
        _snapshot("per_asset:SOL/USDT"),
        target_symbol="SOL/USDT",
        config=EventShockConfig(),
    )
    v_btc = evaluate_event_shock(
        _snapshot("per_asset:SOL/USDT"),
        target_symbol="BTC/USDT",
        config=EventShockConfig(),
    )
    assert v_sol.applies_to_target is True
    assert v_sol.tier == "major"
    assert v_btc.applies_to_target is False
    assert v_btc.tier == "none"
    assert v_btc.block_all_opens is False
    assert v_btc.size_mult == 1.0


def test_btc_macro_does_not_veto_sol() -> None:
    v_sol = evaluate_event_shock(
        _snapshot("btc_macro"),
        target_symbol="SOL/USDT",
        config=EventShockConfig(),
    )
    v_btc = evaluate_event_shock(
        _snapshot("btc_macro"),
        target_symbol="BTC/USDT",
        config=EventShockConfig(),
    )
    assert v_sol.applies_to_target is False
    assert v_sol.tier == "none"
    assert v_btc.applies_to_target is True
    assert v_btc.tier == "major"


def test_out_of_scope_verdict_has_no_effects_for_pm() -> None:
    """PM must not veto when the event is out of scope for the target."""
    v = evaluate_event_shock(
        _snapshot("btc_macro"),
        target_symbol="SOL/USDT",
        config=EventShockConfig(),
    )
    pm = PortfolioManagerAgent(
        weights={"ranging": {"technical": 0.5, "flow": 0.2, "macro": 0.15, "sentiment": 0.15}}
    )
    reports = [
        AnalystReport(agent_id="technical", bias="long", confidence=0.55, thesis="up"),
        AnalystReport(agent_id="flow", bias="long", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="long", confidence=0.5, thesis="sent"),
    ]
    d = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        reports,
        DebateConclusion(
            bias="long",
            confidence=0.5,
            summary="t",
            rounds=[
                DebateRound(
                    round_num=1,
                    bull_thesis="u",
                    bear_thesis="d",
                    bull_confidence=0.5,
                    bear_confidence=0.5,
                )
            ],
        ),
        RiskAssessment(approved=True, risk_score=0.2, notes=[]),
        "ranging",
        event_shock=v.to_dict(),
    )
    assert d is not None
    assert d.action == "open_long"


def test_in_scope_directional_event_vetoes_pm() -> None:
    v = evaluate_event_shock(
        _snapshot("per_asset:SOL/USDT"),
        target_symbol="SOL/USDT",
        config=EventShockConfig(),
    )
    pm = PortfolioManagerAgent(
        weights={"ranging": {"technical": 0.5, "flow": 0.2, "macro": 0.15, "sentiment": 0.15}}
    )
    reports = [
        AnalystReport(agent_id="technical", bias="long", confidence=0.55, thesis="up"),
        AnalystReport(agent_id="flow", bias="long", confidence=0.5, thesis="flow"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="long", confidence=0.5, thesis="sent"),
    ]
    d = pm.decide(
        "SOL/USDT",
        MarketSnapshot(symbol="SOL/USDT", ohlcv=_bars()),
        reports,
        DebateConclusion(
            bias="long",
            confidence=0.5,
            summary="t",
            rounds=[
                DebateRound(
                    round_num=1,
                    bull_thesis="u",
                    bear_thesis="d",
                    bull_confidence=0.5,
                    bear_confidence=0.5,
                )
            ],
        ),
        RiskAssessment(approved=True, risk_score=0.2, notes=[]),
        "ranging",
        event_shock=v.to_dict(),
    )
    assert d is not None
    assert d.action == "hold"
    assert "event_shock_directional_veto" in (d.rationale or "")
