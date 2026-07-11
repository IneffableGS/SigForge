from decimal import Decimal

import pytest

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer4_decision.schema import AnalystReport


def _sample_inputs() -> tuple[MarketSnapshot, Forecast, Research]:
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


class StubJsonRunner:
    def __init__(self, outputs: dict[str, AnalystReport | Exception | None]) -> None:
        self._outputs = outputs
        self.calls: list[dict[str, str]] = []

    async def run(self, seat_id: str, **kwargs) -> AnalystReport | None:
        self.calls.append(
            {
                "seat_id": seat_id,
                "symbol": kwargs.get("symbol", ""),
                "trace_id": kwargs.get("trace_id", ""),
            }
        )
        outcome = self._outputs.get(seat_id)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.mark.asyncio
async def test_orchestrator_includes_json_seat_reports():
    runner = StubJsonRunner(
        {
            "trend_follower": AnalystReport(
                agent_id="trend_follower",
                bias="long",
                confidence=0.62,
                thesis="JSON trend seat sees continuation.",
                evidence=["ma20 > ma50"],
            )
        }
    )
    orchestrator = DecisionOrchestrator(
        json_runner=runner,
        json_seats=["trend_follower"],
    )
    snapshot, forecast, research = _sample_inputs()

    state, _ = await orchestrator.analyze(
        "BTC/USDT",
        snapshot,
        forecast,
        research,
        trace_id="json-seat-001",
        publish=False,
    )

    report_ids = [report.agent_id for report in state["analyst_reports"]]
    assert "trend_follower" in report_ids
    assert any(
        step.agent_id == "trend_follower" and step.step == "analyst_report"
        for step in state["reasoning_chain"]
    )
    assert runner.calls == [
        {"seat_id": "trend_follower", "symbol": "BTC/USDT", "trace_id": "json-seat-001"}
    ]


@pytest.mark.asyncio
async def test_orchestrator_skips_failing_json_seat():
    runner = StubJsonRunner(
        {
            "bad_seat": RuntimeError("boom"),
            "onchain_flow": AnalystReport(
                agent_id="onchain_flow",
                bias="neutral",
                confidence=0.55,
                thesis="JSON onchain seat keeps neutral stance.",
                evidence=["no decisive flow"],
            ),
        }
    )
    orchestrator = DecisionOrchestrator(
        json_runner=runner,
        json_seats=["bad_seat", "onchain_flow"],
    )
    snapshot, forecast, research = _sample_inputs()

    state, _ = await orchestrator.analyze(
        "BTC/USDT",
        snapshot,
        forecast,
        research,
        trace_id="json-seat-002",
        publish=False,
    )

    report_ids = [report.agent_id for report in state["analyst_reports"]]
    assert "onchain_flow" in report_ids
    assert "bad_seat" not in report_ids
    assert [call["seat_id"] for call in runner.calls] == ["bad_seat", "onchain_flow"]
