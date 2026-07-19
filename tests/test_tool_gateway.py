"""WP-M5.4: ToolGateway dual-path (C-M5-3) — legacy vs Plugin Host."""

from __future__ import annotations

import pytest

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import AuthLevel, ToolContext, ToolDef, ToolResult
from sigforge.layer4_decision.runtime.agent_sm import AgentState, AgentStateMachine
from sigforge.layer4_decision.runtime.facade import AgentRuntime
from sigforge.layer4_decision.runtime.tool_gateway import (
    ToolGateway,
    ToolGatewayError,
    ToolGatewayResult,
)
from sigforge.plugins.host import PluginHost
from sigforge.plugins.permissions import FOREVER_DENIED, PluginPermissionError
from sigforge.plugins.sdk.manifest import PluginManifest


async def _echo_handler(args: dict, ctx: ToolContext) -> ToolResult:
    del ctx
    return ToolResult(ok=True, data={"echo": args.get("q")})


def _legacy_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(
        ToolDef(
            name="echo",
            description="echo",
            auth_level=AuthLevel.NONE,
            input_schema={
                "type": "object",
                "properties": {"q": {"type": "string"}},
                "required": ["q"],
                "additionalProperties": False,
            },
            handler=_echo_handler,
        )
    )
    return reg


class _ToolPlugin:
    def run(self, *, q: str = "") -> dict:
        return {"echo": q}


def _host_with_tool() -> PluginHost:
    host = PluginHost(engine_version="0.6.0")
    host.register(
        PluginManifest(
            plugin_id="echo",
            version="1.0.0",
            binds_engine="tools",
            tier=1,
            permissions=["data.read.market", "compute.run"],
        ),
        factory=_ToolPlugin,
    )
    target = type("T", (), {"register": lambda self, p: None})()
    host.activate("echo", bind_target=target)
    return host


def _host_execution_adapter() -> PluginHost:
    host = PluginHost(engine_version="0.6.0")
    host.register(
        PluginManifest(
            plugin_id="exec_adapter",
            version="1.0.0",
            binds_engine="execution",
            tier=2,
            permissions=["adapter.external_io", "compute.run", "data.read.market"],
        ),
        factory=_ToolPlugin,
    )
    target = type("T", (), {"register": lambda self, p: None})()
    host.activate("exec_adapter", bind_target=target)
    return host


@pytest.mark.asyncio
async def test_flag0_uses_legacy_registry():
    gw = ToolGateway(
        legacy=_legacy_registry(),
        host=None,
        plugin_host_enabled=False,
    )
    result = await gw.request(
        "echo",
        {"q": "hi"},
        required_perm="data.read.market",
        ctx=ToolContext(),
    )
    assert isinstance(result, ToolGatewayResult)
    assert result.ok
    assert result.path == "legacy"
    assert result.data == {"echo": "hi"}


@pytest.mark.asyncio
async def test_flag1_uses_plugin_host():
    gw = ToolGateway(
        legacy=_legacy_registry(),
        host=_host_with_tool(),
        plugin_host_enabled=True,
    )
    result = await gw.request(
        "echo",
        {"q": "host"},
        required_perm="data.read.market",
        caller_role="agent_runtime",
    )
    assert result.ok
    assert result.path == "host"
    assert result.data == {"echo": "host"}


@pytest.mark.asyncio
async def test_agent_cannot_invoke_execution_adapter():
    gw = ToolGateway(
        legacy=None,
        host=_host_execution_adapter(),
        plugin_host_enabled=True,
    )
    with pytest.raises((ToolGatewayError, PluginPermissionError), match="execution"):
        await gw.request(
            "exec_adapter",
            {"q": "x"},
            required_perm="adapter.external_io",
            caller_role="agent_runtime",
        )


@pytest.mark.asyncio
async def test_forever_denied_permission_rejected():
    assert "risk.hard_reject.override" in FOREVER_DENIED
    gw = ToolGateway(
        legacy=_legacy_registry(),
        host=_host_with_tool(),
        plugin_host_enabled=True,
    )
    with pytest.raises(ToolGatewayError, match="forever denied|denied"):
        await gw.request(
            "echo",
            {"q": "x"},
            required_perm="risk.hard_reject.override",
            caller_role="agent_runtime",
        )


@pytest.mark.asyncio
async def test_no_third_path_when_flag1_requires_host():
    gw = ToolGateway(
        legacy=_legacy_registry(),
        host=None,
        plugin_host_enabled=True,
    )
    with pytest.raises(ToolGatewayError, match="Plugin Host"):
        await gw.request(
            "echo",
            {"q": "x"},
            required_perm="data.read.market",
        )


@pytest.mark.asyncio
async def test_runtime_call_tool_transitions_waiting_tool():
    runtime = AgentRuntime()
    session = runtime.sessions.start(correlation_id="c1", symbol="BTC/USDT")
    gw = ToolGateway(
        legacy=_legacy_registry(),
        host=None,
        plugin_host_enabled=False,
        trace=runtime.trace,
    )
    sm = AgentStateMachine()
    sm.transition(AgentState.CONTEXT_LOADED)
    sm.transition(AgentState.RUNNING)

    result = await runtime.call_tool(
        session,
        sm,
        gw,
        tool_id="echo",
        args={"q": "via-runtime"},
        required_perm="data.read.market",
        ctx=ToolContext(),
    )
    assert result.ok
    assert sm.state is AgentState.RUNNING
    assert any(e["event"] == "tool_call" for e in runtime.trace.events)
