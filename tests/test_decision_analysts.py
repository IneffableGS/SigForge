import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.agents.analysts import TechnicalAgent
from sigforge.layer4_decision.agents.debate import DebateAgent
from decimal import Decimal


def _uptrend_snapshot(n: int = 60) -> MarketSnapshot:
    bars = []
    price = 100.0
    for i in range(n):
        price += 0.8
        bars.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price - 0.3,
                high=price + 0.5,
                low=price - 0.5,
                close=price,
                volume=20.0,
            )
        )
    return MarketSnapshot(symbol="BTC/USDT", timeframe="1h", ohlcv=bars, fear_greed_index=35)


@pytest.mark.asyncio
async def test_technical_agent_detects_uptrend():
    forecast = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("120"),
        forecast_return=0.05,
        confidence=0.7,
        volatility=0.02,
        risk_score=0.3,
        trend="up",
        horizon=6,
    )
    report = TechnicalAgent().analyze(_uptrend_snapshot(), forecast)
    assert report.bias == "long"


def test_debate_agent_converges_on_long_reports():
    from sigforge.layer4_decision.schema import AnalystReport

    reports = [
        AnalystReport(agent_id="technical", bias="long", confidence=0.8, thesis="up"),
        AnalystReport(agent_id="fundamental", bias="long", confidence=0.7, thesis="up"),
        AnalystReport(agent_id="sentiment", bias="long", confidence=0.6, thesis="up"),
        AnalystReport(agent_id="macro", bias="neutral", confidence=0.4, thesis="neutral"),
        AnalystReport(agent_id="onchain", bias="neutral", confidence=0.4, thesis="neutral"),
    ]
    conclusion = DebateAgent().conclude(reports, max_rounds=2)
    assert conclusion.bias == "long"
    assert len(conclusion.rounds) == 2
