"""ToolGateway — migration dual-path: legacy registry vs M4 Plugin Host (C-M5-3).

Target end-state: Plugin Host is the sole authority. No third loader path.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import ToolContext, ToolResult
from sigforge.layer4_decision.runtime.trace_sink import TraceSink
from sigforge.plugins.host import PluginHost
from sigforge.plugins.permissions import FOREVER_DENIED, PluginPermissionError


class ToolGatewayError(PermissionError):
    """Raised when ToolGateway rejects a call (path / permission / forever-denied)."""


@dataclass(frozen=True)
class ToolGatewayResult:
    ok: bool
    data: Any = None
    error: str | None = None
    path: Literal["legacy", "host"] = "legacy"

    @classmethod
    def from_tool_result(cls, result: ToolResult, *, path: Literal["legacy", "host"]) -> ToolGatewayResult:
        return cls(ok=result.ok, data=result.data, error=result.error, path=path)


class ToolGateway:
    """Agent tool calls must go through this gateway (no factory bypass)."""

    def __init__(
        self,
        *,
        legacy: ToolRegistry | None = None,
        host: PluginHost | None = None,
        plugin_host_enabled: bool = False,
        trace: TraceSink | None = None,
    ) -> None:
        self._legacy = legacy
        self._host = host
        self._plugin_host_enabled = bool(plugin_host_enabled)
        self._trace = trace

    @property
    def path_mode(self) -> Literal["legacy", "host"]:
        return "host" if self._plugin_host_enabled else "legacy"

    async def request(
        self,
        tool_id: str,
        args: dict[str, Any],
        *,
        required_perm: str,
        ctx: ToolContext | None = None,
        caller_role: str = "agent_runtime",
        method: str = "run",
        session_id: str | None = None,
        correlation_id: str | None = None,
    ) -> ToolGatewayResult:
        if required_perm in FOREVER_DENIED:
            raise ToolGatewayError(
                f"forever denied permission: {required_perm} "
                "(Plugin→Risk Override / broker / OMS / approval forbidden)"
            )

        if self._plugin_host_enabled:
            result = await self._via_host(
                tool_id,
                args,
                required_perm=required_perm,
                caller_role=caller_role,
                method=method,
            )
        else:
            result = await self._via_legacy(tool_id, args, ctx=ctx)

        if self._trace is not None:
            self._trace.record(
                "tool_call",
                tool_id=tool_id,
                path=result.path,
                ok=result.ok,
                session_id=session_id,
                correlation_id=correlation_id,
                caller_role=caller_role,
                required_perm=required_perm,
            )
        return result

    async def _via_legacy(
        self,
        tool_id: str,
        args: dict[str, Any],
        *,
        ctx: ToolContext | None,
    ) -> ToolGatewayResult:
        if self._legacy is None:
            raise ToolGatewayError("legacy ToolRegistry required when PLUGIN_HOST=0")
        tool_ctx = ctx or ToolContext()
        raw = await self._legacy.call(tool_id, args, tool_ctx)
        return ToolGatewayResult.from_tool_result(raw, path="legacy")

    async def _via_host(
        self,
        tool_id: str,
        args: dict[str, Any],
        *,
        required_perm: str,
        caller_role: str,
        method: str,
    ) -> ToolGatewayResult:
        if self._host is None:
            raise ToolGatewayError(
                "Plugin Host required when PLUGIN_HOST=1 (no third path; legacy not used)"
            )
        role = (caller_role or "").strip().lower() or "agent_runtime"
        try:
            if (
                self._host.plugin_binds_engine(tool_id) == "execution"
                and role != "execution_engine"
            ):
                raise ToolGatewayError(
                    f"execution adapter may not be invoked by AgentRuntime "
                    f"(caller_role={role!r}; only execution_engine)"
                )
            data = self._host.invoke(
                tool_id,
                method,
                caller_role=role,
                required_permission=required_perm,
                **args,
            )
        except ToolGatewayError:
            raise
        except PluginPermissionError as exc:
            raise ToolGatewayError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            return ToolGatewayResult(ok=False, error=str(exc), path="host")
        return ToolGatewayResult(ok=True, data=data, path="host")
