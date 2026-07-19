"""WP-M5.1: AgentRuntime facade — timeout/abort clears intent; cost/trace present."""

from __future__ import annotations

import asyncio

import pytest

from sigforge.layer4_decision.runtime.agent_sm import SessionStatus
from sigforge.layer4_decision.runtime.facade import AgentRuntime
from sigforge.layer4_decision.runtime.flags import resolve_m5_flags
from sigforge.core.config.settings import AiRuntimeSettings


@pytest.mark.asyncio
async def test_run_session_success_keeps_pipeline_intent():
    runtime = AgentRuntime(session_timeout_sec=5.0)

    async def pipeline():
        return {"symbol": "BTC/USDT", "trace_id": "t1", "errors": []}, "fake-intent"

    result = await runtime.run_session(
        correlation_id="t1",
        symbol="BTC/USDT",
        pipeline=pipeline,
    )
    assert result.status is SessionStatus.SUCCEEDED
    assert result.trade_intent == "fake-intent"
    assert result.decision_state["symbol"] == "BTC/USDT"
    assert result.cost.session_id == result.session_id
    assert result.trace_ref
    assert result.abort_reason is None


@pytest.mark.asyncio
async def test_run_session_timeout_aborts_without_intent():
    runtime = AgentRuntime(session_timeout_sec=0.05)

    async def pipeline():
        await asyncio.sleep(1.0)
        return {"symbol": "BTC/USDT", "errors": []}, "should-not-appear"

    result = await runtime.run_session(
        correlation_id="t-timeout",
        symbol="BTC/USDT",
        pipeline=pipeline,
    )
    assert result.status is SessionStatus.ABORTED
    assert result.trade_intent is None
    assert result.abort_reason
    assert "timeout" in result.abort_reason.lower()
    assert result.cost.session_id == result.session_id
    assert result.trace_ref


@pytest.mark.asyncio
async def test_run_session_pipeline_error_aborts_without_intent():
    runtime = AgentRuntime(session_timeout_sec=5.0)

    async def pipeline():
        raise RuntimeError("boom")

    result = await runtime.run_session(
        correlation_id="t-err",
        symbol="ETH/USDT",
        pipeline=pipeline,
    )
    assert result.status is SessionStatus.ABORTED
    assert result.trade_intent is None
    assert "boom" in (result.abort_reason or "")


@pytest.mark.asyncio
async def test_run_agent_tracks_sm_and_cost():
    runtime = AgentRuntime(session_timeout_sec=5.0)
    session = runtime.sessions.start(correlation_id="t-agent", symbol="BTC/USDT")

    async def work():
        return 42

    value = await runtime.run_agent(session, agent_id="demo", fn=work)
    assert value == 42
    assert session.cost.tool_calls == 0
    assert session.cost.llm_calls >= 0
    assert any(e.get("agent_id") == "demo" for e in runtime.trace.events)


def test_runtime_flag_default_off():
    state = resolve_m5_flags(AiRuntimeSettings(), environ={})
    assert state.agent_runtime is False


@pytest.mark.asyncio
async def test_orchestrator_runtime_flag_aborts_clears_intent(monkeypatch):
    """When runtime enabled and session times out, analyze returns no intent."""
    from sigforge.layer4_decision.orchestrator import DecisionOrchestrator

    orch = DecisionOrchestrator(
        agent_runtime_enabled=True,
        session_timeout_sec=0.05,
    )

    async def slow_impl(*_a, **_k):
        await asyncio.sleep(1.0)
        return {"symbol": "BTC/USDT", "errors": []}, object()

    monkeypatch.setattr(orch, "_analyze_impl", slow_impl)

    from sigforge.layer1_data.models import MarketSnapshot

    snap = MarketSnapshot(symbol="BTC/USDT", timeframe="1h", ohlcv=[])
    state, intent = await orch.analyze("BTC/USDT", snap, publish=False)
    assert intent is None
    assert state.get("errors")
