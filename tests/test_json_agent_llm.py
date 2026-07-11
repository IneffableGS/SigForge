from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.intelligence.tools.builtins import build_builtin_registry
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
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
    return MarketSnapshot(symbol="BTC/USDT", timeframe="1h", ohlcv=bars)


@pytest.mark.asyncio
async def test_llm_engine_no_client_falls_back_to_rule(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)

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
                "instructions": "Try llm first.",
                "llm": {
                    "provider": "openai",
                    "model": "gpt-4o-mini",
                    "max_tool_rounds": 2,
                    "fallback": "rule",
                },
            }
        ),
        encoding="utf-8",
    )

    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=agents_dir,
    )
    report = await runner.run("trend_follower", snapshot=_rising_snapshot())
    assert report is not None
    assert report.metadata.get("engine") == "rule"
    assert report.metadata.get("fallback_used") == "rule"


@pytest.mark.asyncio
async def test_llm_engine_mock_client_parses_final_json_report(tmp_path: Path):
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
                "scoring_weights": {},
                "output_schema": "AnalystReport",
                "instructions": "Return strict JSON",
                "llm": {
                    "provider": "mock",
                    "model": "mock-model",
                    "max_tool_rounds": 2,
                    "fallback": "rule",
                },
            }
        ),
        encoding="utf-8",
    )

    async def mock_client(payload: dict) -> dict:
        assert payload.get("round") == 1
        return {
            "final": json.dumps(
                {
                    "agent_id": "trend_follower",
                    "bias": "short",
                    "confidence": 0.77,
                    "thesis": "Mock view says downside momentum dominates.",
                    "evidence": ["mocked"],
                    "metadata": {"source": "mock"},
                }
            )
        }

    runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=agents_dir,
        llm_client=mock_client,
    )
    report = await runner.run("trend_follower", snapshot=_rising_snapshot())
    assert report is not None
    assert report.bias == "short"
    assert report.confidence == pytest.approx(0.77)
    assert report.metadata.get("engine") == "llm"
