from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.intelligence.tools.builtins import build_builtin_registry
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer4_decision.json_agents.runner import JsonAgentRunner


def _rising_snapshot(n: int = 60) -> MarketSnapshot:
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
    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        ohlcv=bars,
        funding_rate=-0.0002,
        open_interest=3_200_000,
        onchain={
            "whale_activity": "accumulating",
            "exchange_netflow_proxy": 2000,
            "btc_dominance_pct": 56.0,
        },
    )


class _HubWithOhlcv:
    async def get_snapshot(self, query, **kwargs):  # noqa: ANN001, ARG002
        return _rising_snapshot(60).model_copy(
            update={
                "symbol": query.symbol,
                "timeframe": query.timeframe,
            }
        )


@pytest.mark.asyncio
async def test_json_agent_runner_rule_engine_trend_follower():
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
    report = await runner.run("trend_follower", snapshot=_rising_snapshot(), forecast=forecast)
    assert report is not None
    assert report.agent_id == "trend_follower"
    assert report.bias in ("long", "short", "neutral")
    assert 0.0 <= report.confidence <= 1.0
    assert report.metadata.get("engine") == "rule"
    tool_trace = report.metadata.get("tool_trace", [])
    assert any(item.get("name") == "compute_indicators" and item.get("ok") is True for item in tool_trace)
    assert all(item.get("name") != "datahub_get_snapshot" for item in tool_trace)
    assert report.evidence


@pytest.mark.asyncio
async def test_json_agent_runner_rule_engine_fetches_snapshot_when_ohlcv_missing():
    snapshot_without_ohlcv = _rising_snapshot(0)
    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=Path("config/agents"),
        hub=_HubWithOhlcv(),
    )

    report = await runner.run("trend_follower", snapshot=snapshot_without_ohlcv, forecast=None)
    assert report is not None
    tool_trace = report.metadata.get("tool_trace", [])
    assert any(item.get("name") == "datahub_get_snapshot" and item.get("ok") is True for item in tool_trace)


@pytest.mark.asyncio
async def test_json_agent_runner_disabled_agent_returns_none(tmp_path: Path):
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / "disabled_agent.json").write_text(
        json.dumps(
            {
                "id": "disabled_agent",
                "name": "Disabled Agent",
                "engine": "rule",
                "enabled": False,
                "tools": [],
                "required_data_kinds": [],
                "scoring_weights": {},
                "output_schema": "AnalystReport",
                "instructions": "",
            }
        ),
        encoding="utf-8",
    )

    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=agents_dir,
    )
    report = await runner.run("disabled_agent", snapshot=_rising_snapshot(), forecast=None)
    assert report is None


@pytest.mark.asyncio
async def test_json_agent_runner_llm_engine_falls_back_to_rule(tmp_path: Path):
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / "trend_follower.json").write_text(
        json.dumps(
            {
                "id": "trend_follower",
                "name": "Trend Follower",
                "engine": "llm",
                "enabled": True,
                "tools": ["compute_indicators"],
                "required_data_kinds": ["ohlcv"],
                "scoring_weights": {
                    "ma_trend": 0.5,
                    "rsi": 0.3,
                    "forecast_align": 0.2,
                },
                "output_schema": "AnalystReport",
                "instructions": "Use llm later, now fallback to rules.",
            }
        ),
        encoding="utf-8",
    )

    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=agents_dir,
    )
    report = await runner.run("trend_follower", snapshot=_rising_snapshot(), forecast=None)
    assert report is not None
    assert report.metadata.get("engine") == "rule"
    assert report.metadata.get("fallback_used") == "rule"
