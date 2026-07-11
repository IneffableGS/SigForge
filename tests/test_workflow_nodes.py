from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from sigforge.layer7_evolution.alpha.gate import AlphaGateResult
from sigforge.workflow.context import WorkflowContext
from sigforge.workflow.engine import WorkflowEngine
from sigforge.workflow.loader import load_workflow
from sigforge.workflow.nodes import alpha_gate as alpha_gate_node
from sigforge.workflow.nodes import bridge_paper as bridge_paper_node
from sigforge.workflow.nodes import build_default_registry
from sigforge.workflow.nodes import council as council_node
from sigforge.workflow.nodes import fetch as fetch_node
from sigforge.workflow.registry import NodeRegistry


@pytest.mark.asyncio
async def test_fetch_writes_snapshot():
    snapshot = SimpleNamespace(ohlcv=[1, 2, 3])
    hub = SimpleNamespace(get_snapshot=AsyncMock(return_value=snapshot))
    app = SimpleNamespace(hub=hub, settings=SimpleNamespace(ohlcv_limit=50, market_type="future"))
    ctx = WorkflowContext(symbol="BTC/USDT", timeframe="1h", app=app, trace_id="t1")
    out = await fetch_node.run(ctx, {"ohlcv_limit": 20})
    assert ctx.snapshot is snapshot
    assert out["bars"] == 3
    hub.get_snapshot.assert_awaited_once()


@pytest.mark.asyncio
async def test_council_disables_publish():
    decision = SimpleNamespace(
        analyze=AsyncMock(return_value=({"decision": SimpleNamespace(action="hold"), "regime": "range"}, None))
    )
    app = SimpleNamespace(decision=decision)
    ctx = WorkflowContext(symbol="ETH/USDT", snapshot=object(), app=app, trace_id="t2")
    out = await council_node.run(ctx, {})
    assert out["action"] == "hold"
    assert ctx.intent is None
    kwargs = decision.analyze.await_args.kwargs
    assert kwargs["publish"] is False
    assert kwargs["publish_intent"] is False


@pytest.mark.asyncio
async def test_alpha_gate_stop_sets_flag():
    gate = MagicMock()
    gate.allow.return_value = AlphaGateResult(allowed=False, reason="low_edge", expected_edge_bps=1.0)
    app = SimpleNamespace(alpha_gate=gate)
    ctx = WorkflowContext(
        symbol="BTC/USDT",
        app=app,
        forecast=SimpleNamespace(direction_prob=0.51, confidence=0.4),
        decision_state={"regime": "bull"},
    )
    out = await alpha_gate_node.run(ctx, {"on_reject": "stop"})
    assert out["allowed"] is False
    assert ctx.stop_requested is True


@pytest.mark.asyncio
async def test_bridge_paper_rejects_live(tmp_path):
    ctx = WorkflowContext(symbol="BTC/USDT", app=SimpleNamespace(data_dir=tmp_path), trace_id="x")
    with pytest.raises(ValueError, match="live"):
        await bridge_paper_node.run(ctx, {"mode": "live"})


@pytest.mark.asyncio
async def test_bridge_paper_writes_artifact(tmp_path):
    ctx = WorkflowContext(
        symbol="BTC/USDT",
        app=SimpleNamespace(data_dir=tmp_path),
        trace_id="art1",
        intent=SimpleNamespace(model_dump=lambda mode="json": {"side": "buy"}),
        gate_result=AlphaGateResult(allowed=True, reason="", expected_edge_bps=10.0),
        decision_state={"decision": SimpleNamespace(model_dump=lambda mode="json": {"action": "long"})},
    )
    out = await bridge_paper_node.run(ctx, {"mode": "shadow"})
    path = tmp_path / "workflow_artifacts"
    assert path.is_dir()
    assert out["mode"] == "shadow"
    assert ctx.bridge_ref is not None


@pytest.mark.asyncio
async def test_disabled_scenario_council_still_runs(tmp_path):
    calls: list[str] = []

    async def fetch(ctx, params):
        calls.append("fetch")
        ctx.snapshot = object()
        return {}

    async def forecast(ctx, params):
        calls.append("forecast")
        ctx.forecast = object()
        return {}

    async def research(ctx, params):
        calls.append("research")
        ctx.research = object()
        return {}

    async def scenario(ctx, params):
        calls.append("scenario")
        return {}

    async def council(ctx, params):
        calls.append("council")
        ctx.decision_state = {"decision": SimpleNamespace(action="hold")}
        return {"action": "hold"}

    reg = build_default_registry()
    # override with mocks for isolation
    from sigforge.workflow.registry import NodeRegistry

    reg = NodeRegistry()
    reg.register("fetch_snapshot", fetch)
    reg.register("forecast", forecast)
    reg.register("research", research)
    reg.register("scenario", scenario)
    reg.register("council", council)

    p = tmp_path / "analyze.yaml"
    p.write_text(
        """
name: analyze
nodes:
  fetch_snapshot: { type: fetch_snapshot }
  forecast: { type: forecast, needs: [fetch_snapshot] }
  scenario: { type: scenario, needs: [fetch_snapshot], enabled: false }
  research: { type: research, needs: [fetch_snapshot] }
  council: { type: council, needs: [forecast, research, scenario] }
""",
        encoding="utf-8",
    )
    wf = load_workflow(p)
    result = await WorkflowEngine(reg).run(wf)
    assert result.status == "ok"
    assert result.node_results["scenario"].status == "skipped"
    assert result.node_results["council"].status == "ok"
    assert "scenario" not in calls
    assert "council" in calls


@pytest.mark.asyncio
async def test_gate_stop_skips_bridge(tmp_path):
    async def council(ctx, params):
        ctx.decision_state = {"regime": "x", "decision": SimpleNamespace(action="long")}
        ctx.intent = object()
        ctx.forecast = SimpleNamespace(direction_prob=0.5, confidence=0.5)
        return {}

    async def alpha(ctx, params):
        ctx.gate_result = AlphaGateResult(allowed=False, reason="no", expected_edge_bps=0.0)
        ctx.stop_requested = True
        return {"allowed": False}

    async def bridge(ctx, params):
        raise AssertionError("bridge should not run")

    from sigforge.workflow.registry import NodeRegistry

    reg = NodeRegistry()
    reg.register("council", council)
    reg.register("alpha_gate", alpha)
    reg.register("bridge_paper", bridge)

    p = tmp_path / "g.yaml"
    p.write_text(
        """
name: g
nodes:
  council: { type: council }
  alpha_gate: { type: alpha_gate, needs: [council], params: { on_reject: stop } }
  bridge_paper: { type: bridge_paper, needs: [alpha_gate], params: { mode: shadow } }
""",
        encoding="utf-8",
    )
    result = await WorkflowEngine(reg).run(load_workflow(p))
    assert result.node_results["alpha_gate"].status == "ok"
    assert "bridge_paper" not in result.node_results
