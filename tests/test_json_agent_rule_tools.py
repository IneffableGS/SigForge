from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.intelligence.tools.builtins import build_builtin_registry
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer4_decision.json_agents.runner import JsonAgentRunner


def _rising_snapshot(n: int = 60, **overrides) -> MarketSnapshot:
    bars: list[OHLCVBar] = []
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
    data = {
        "symbol": "BTC/USDT",
        "timeframe": "1h",
        "ohlcv": bars,
        "funding_rate": -0.0002,
        "open_interest": 3_200_000,
        "onchain": {
            "whale_activity": "accumulating",
            "exchange_netflow_proxy": 2000,
            "btc_dominance_pct": 56.0,
        },
    }
    data.update(overrides)
    return MarketSnapshot(**data)


@pytest.mark.asyncio
async def test_trend_follower_calls_forecast_summary_with_summary():
    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=Path("config/agents"),
    )
    forecast = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("160"),
        forecast_return=0.06,
        confidence=0.72,
        volatility=0.02,
        risk_score=0.25,
        trend="up",
        horizon=6,
    )
    report = await runner.run(
        "trend_follower",
        snapshot=_rising_snapshot(),
        forecast=forecast,
        scenario=SimpleNamespace(scenario_bull_prob=0.6, scenario_bear_prob=0.2),
    )
    assert report is not None
    tool_trace = report.metadata.get("tool_trace", [])
    forecast_entries = [
        t for t in tool_trace if t.get("name") == "get_forecast_summary" and t.get("ok")
    ]
    assert forecast_entries
    assert "summary" in forecast_entries[0]
    assert len(forecast_entries[0]["summary"]) <= 80
    assert any(t.get("name") == "get_scenario_summary" and t.get("ok") for t in tool_trace)
    assert all(t.get("name") != "get_alpha_gate_summary" for t in tool_trace)


@pytest.mark.asyncio
async def test_funding_carry_missing_funding_evidence():
    snapshot = _rising_snapshot(funding_rate=None, open_interest=None)
    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=Path("config/agents"),
    )
    report = await runner.run("funding_carry", snapshot=snapshot, forecast=None)
    assert report is not None
    assert report.bias in ("long", "short", "neutral")
    assert 0.0 <= report.confidence <= 1.0
    assert any("funding:missing" in item or item == "missing" for item in report.evidence)
    tool_trace = report.metadata.get("tool_trace", [])
    assert any(t.get("name") == "datahub_get_funding" for t in tool_trace)


@pytest.mark.asyncio
async def test_onchain_flow_missing_onchain_evidence():
    snapshot = _rising_snapshot(onchain=None)
    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=Path("config/agents"),
    )
    report = await runner.run("onchain_flow", snapshot=snapshot, forecast=None)
    assert report is not None
    assert any("onchain:missing" in item or item == "missing" for item in report.evidence)
    tool_trace = report.metadata.get("tool_trace", [])
    assert any(t.get("name") == "datahub_get_onchain" for t in tool_trace)
    assert any(t.get("name") == "get_research_summary" for t in tool_trace)


@pytest.mark.asyncio
async def test_trend_follower_forecast_missing_evidence():
    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=Path("config/agents"),
    )
    report = await runner.run("trend_follower", snapshot=_rising_snapshot(), forecast=None)
    assert report is not None
    assert any("forecast:missing" in item for item in report.evidence)
