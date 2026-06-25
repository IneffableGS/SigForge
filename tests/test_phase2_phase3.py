"""Phase 2/3: council, scenario, dual-brain, replay backtest."""

import pytest

from sigforge.application.factory import build_paper_app
from sigforge.application.replay_backtest import ReplayBacktestService
from sigforge.layer1_data.models import MarketSnapshot, NewsItem, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer3_scenario.engine import ScenarioEngine
from sigforge.layer3_scenario.schema import ScenarioForecast
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.dual_brain import compute_dual_brain
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer4_decision.schema import DebateConclusion, DebateRound, RiskAssessment
from decimal import Decimal


def _bars(n: int, start: float = 100.0, step: float = 1.0):
    out = []
    price = start
    for i in range(n):
        out.append(
            OHLCVBar(
                timestamp=i * 3_600_000,
                open=price,
                high=price + 1,
                low=price - 1,
                close=price,
                volume=10.0,
            )
        )
        price += step
    return out


def test_dual_brain_detects_divergence():
    forecast = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("110"),
        forecast_return=0.05,
        confidence=0.8,
        volatility=0.02,
        risk_score=0.3,
        trend="up",
        horizon=6,
        direction_prob=0.75,
    )
    scenario = ScenarioForecast(
        symbol="BTC/USDT",
        scenario_bull_prob=0.25,
        scenario_bear_prob=0.75,
        agent_consensus="bearish",
    )
    result = compute_dual_brain(forecast, scenario)
    assert result["divergent"] is True
    assert result["model_divergence"] >= 0.2


def test_scenario_rules_with_news():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        news=[NewsItem(title="SEC approves ETF inflows surge", source="test")],
    )
    snap.metadata["news_intelligence"] = {"news_signal": 0.6}
    engine = ScenarioEngine(run_only_when_news=True)
    scenario = engine._rules_simulate("BTC/USDT", snap)
    assert scenario.scenario_bull_prob > 0.5
    assert scenario.engine == "mirofish-lite-rules"


@pytest.mark.asyncio
async def test_scenario_falls_back_to_rules_without_news_when_configured():
    snap = MarketSnapshot(symbol="BTC/USDT", news=[])
    engine = ScenarioEngine(run_only_when_news=True)
    scenario = await engine.simulate("BTC/USDT", snap)
    assert scenario is not None
    assert scenario.engine == "mirofish-lite-rules"


def test_pm_dual_brain_blocks_add():
    pm = PortfolioManagerAgent(
        weights={"trending": {"technical": 0.5, "flow": 0.2, "macro": 0.15, "sentiment": 0.15}}
    )
    from sigforge.layer4_decision.schema import AnalystReport

    reports = [
        AnalystReport(agent_id="technical", bias="long", confidence=0.9, thesis="up"),
        AnalystReport(agent_id="flow", bias="long", confidence=0.8, thesis="flow"),
        AnalystReport(agent_id="macro", bias="long", confidence=0.7, thesis="macro"),
        AnalystReport(agent_id="sentiment", bias="long", confidence=0.8, thesis="sent"),
    ]
    debate = DebateConclusion(
        bias="long",
        confidence=0.8,
        summary="bullish",
        rounds=[
            DebateRound(
                round_num=1,
                bull_thesis="up",
                bear_thesis="down",
                bull_confidence=0.8,
                bear_confidence=0.3,
            )
        ],
    )
    risk = RiskAssessment(approved=True, risk_score=0.2, notes=[])
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(30))
    decision = pm.decide(
        "BTC/USDT",
        snap,
        reports,
        debate,
        risk,
        "trending",
        dual_brain={"divergent": True, "note": "test divergence"},
    )
    assert decision is not None
    assert decision.action == "hold"
    assert "divergence" in decision.rationale


@pytest.mark.asyncio
async def test_replay_backtest_runs_on_static_bars(tmp_path):
    app = build_paper_app(data_dir=tmp_path, static_data=True, with_execution=False)
    bars = _bars(80, step=0.5)
    svc = ReplayBacktestService(app.forecast_engine, app.decision)
    result = await svc.run("BTC/USDT", bars, horizon=6, min_bars=30, step=10)
    assert result.evaluated >= 3
    assert result.alignment_rate is not None


@pytest.mark.asyncio
async def test_orchestrator_council_mode_agent_count():
    orchestrator = DecisionOrchestrator(bus=None)
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=_bars(60))
    forecast = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("110"),
        forecast_return=0.03,
        confidence=0.7,
        volatility=0.02,
        risk_score=0.3,
        trend="up",
        horizon=6,
    )
    research = Research(symbol="BTC/USDT", sentiment_score=0.2, confidence=0.5, market_summary="test")
    scenario = ScenarioForecast(
        symbol="BTC/USDT",
        scenario_bull_prob=0.6,
        scenario_bear_prob=0.4,
    )
    state, _ = await orchestrator.analyze("BTC/USDT", snap, forecast, research, scenario)
    assert len(state["analyst_reports"]) == 4
    assert state.get("dual_brain") is not None
