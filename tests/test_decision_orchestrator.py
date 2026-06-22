import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from decimal import Decimal


def _bullish_inputs():
    bars = []
    price = 100.0
    for i in range(60):
        price += 1.0
        bars.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price - 0.5,
                high=price + 1.0,
                low=price - 1.0,
                close=price,
                volume=50.0,
            )
        )
    snapshot = MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        ohlcv=bars,
        fear_greed_index=30,
        funding_rate=0.0001,
        open_interest=1_500_000.0,
    )
    forecast = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("170"),
        forecast_return=0.08,
        confidence=0.75,
        volatility=0.025,
        risk_score=0.35,
        trend="up",
        horizon=6,
    )
    research = Research(
        symbol="BTC/USDT",
        sentiment_score=0.5,
        confidence=0.6,
        market_summary="BTC/USDT: 情绪偏恐惧，轻度偏多",
    )
    return snapshot, forecast, research


@pytest.mark.asyncio
async def test_orchestrator_produces_trade_intent_on_bullish_setup():
    bus = InProcessEventBus()
    orchestrator = DecisionOrchestrator(bus=bus)
    snapshot, forecast, research = _bullish_inputs()
    state, intent = await orchestrator.analyze(
        "BTC/USDT",
        snapshot,
        forecast,
        research,
        trace_id="decision-001",
    )
    assert state["regime"] in ("trending", "ranging", "high_volatility")
    assert state["decision"] is not None
    assert intent is not None
    assert intent.symbol == "BTC/USDT"


@pytest.mark.asyncio
async def test_orchestrator_publishes_full_event_chain():
    bus = InProcessEventBus()
    events = []

    async def capture(event):
        events.append(event.event_type)

    for event_type in (
        EventType.ANALYST_REPORT,
        EventType.DEBATE,
        EventType.DEBATE_CONCLUSION,
        EventType.RISK_ASSESSMENT,
        EventType.PORTFOLIO_DECISION,
        EventType.TRADE_INTENT,
    ):
        bus.subscribe(event_type, capture)

    orchestrator = DecisionOrchestrator(bus=bus)
    snapshot, forecast, research = _bullish_inputs()
    await orchestrator.analyze("BTC/USDT", snapshot, forecast, research)

    assert events.count(EventType.ANALYST_REPORT) == 10
    assert EventType.DEBATE_CONCLUSION in events
    assert EventType.RISK_ASSESSMENT in events
    assert EventType.PORTFOLIO_DECISION in events
