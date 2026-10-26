"""AgentRuntime facade — lifecycle shell over the legacy decision pipeline (C-M5-2/20)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sigforge.layer4_decision.runtime.agent_sm import (
    AgentState,
    AgentStateMachine,
    SessionStatus,
)
from sigforge.layer4_decision.runtime.resilience import ResiliencePolicy
from sigforge.layer4_decision.runtime.session import (
    AgentSession,
    SessionManager,
    bind_session_id,
    reset_session_id,
)
from sigforge.layer4_decision.runtime.trace_sink import TraceSink

PipelineFn = Callable[[], Awaitable[tuple[Any, Any]]]
AgentFn = Callable[[], Awaitable[Any]]


@dataclass(frozen=True)
class AgentSessionResult:
    session_id: str
    correlation_id: str
    status: SessionStatus
    decision_state: Any | None
    trade_intent: Any | None
    cost: Any
    trace_ref: str
    abort_reason: str | None


class AgentRuntime:
    """Manages agent session lifecycle only — does not replace Orchestrator."""

    def __init__(
        self,
        *,
        session_timeout_sec: float = 300.0,
        max_retries: int = 0,
    ) -> None:
        self.sessions = SessionManager()
        self.resilience = ResiliencePolicy(
            session_timeout_sec=session_timeout_sec,
            max_retries=max_retries,
        )
        self.trace = TraceSink()

    async def run_session(
        self,
        *,
        correlation_id: str,
        symbol: str,
        pipeline: PipelineFn,
    ) -> AgentSessionResult:
        session = self.sessions.start(
            correlation_id=correlation_id,
            symbol=symbol,
        )
        self.trace.record(
            "session_started",
            session_id=session.session_id,
            correlation_id=correlation_id,
            symbol=symbol,
        )
        token = bind_session_id(session.session_id)
        try:
            try:
                decision_state, trade_intent = await self.resilience.run_with_timeout(
                    pipeline
                )
                self.sessions.succeed(session)
                self.trace.record(
                    "session_succeeded",
                    session_id=session.session_id,
                    correlation_id=correlation_id,
                )
                return AgentSessionResult(
                    session_id=session.session_id,
                    correlation_id=correlation_id,
                    status=SessionStatus.SUCCEEDED,
                    decision_state=decision_state,
                    trade_intent=trade_intent,
                    cost=session.cost,
                    trace_ref=self.trace.ref_for(session.session_id),
                    abort_reason=None,
                )
            except asyncio.TimeoutError:
                reason = f"session timeout after {self.resilience.session_timeout_sec}s"
                self.sessions.abort(session, reason)
                self.trace.record(
                    "session_aborted",
                    session_id=session.session_id,
                    reason=reason,
                )
                return AgentSessionResult(
                    session_id=session.session_id,
                    correlation_id=correlation_id,
                    status=SessionStatus.ABORTED,
                    decision_state={
                        "trace_id": correlation_id,
                        "symbol": symbol,
                        "errors": [reason],
                        "decision": None,
                    },
                    trade_intent=None,
                    cost=session.cost,
                    trace_ref=self.trace.ref_for(session.session_id),
                    abort_reason=reason,
                )
            except Exception as exc:
                reason = f"{type(exc).__name__}: {exc}"
                self.sessions.abort(session, reason)
                self.trace.record(
                    "session_aborted",
                    session_id=session.session_id,
                    reason=reason,
                )
                return AgentSessionResult(
                    session_id=session.session_id,
                    correlation_id=correlation_id,
                    status=SessionStatus.ABORTED,
                    decision_state={
                        "trace_id": correlation_id,
                        "symbol": symbol,
                        "errors": [reason],
                        "decision": None,
                    },
                    trade_intent=None,
                    cost=session.cost,
                    trace_ref=self.trace.ref_for(session.session_id),
                    abort_reason=reason,
                )
        finally:
            reset_session_id(token)

    async def run_agent(
        self,
        session: AgentSession,
        *,
        agent_id: str,
        fn: AgentFn,
    ) -> Any:
        sm = AgentStateMachine()
        sm.transition(AgentState.CONTEXT_LOADED)
        sm.transition(AgentState.RUNNING)
        self.trace.record(
            "agent_running",
            session_id=session.session_id,
            agent_id=agent_id,
            state=sm.state.value,
        )
        try:
            result = await self.resilience.run_with_retry(fn)
            sm.transition(AgentState.COMPLETED)
            self.trace.record(
                "agent_completed",
                session_id=session.session_id,
                agent_id=agent_id,
                state=sm.state.value,
            )
            return result
        except Exception:
            sm.transition(AgentState.FAILED)
            self.trace.record(
                "agent_failed",
                session_id=session.session_id,
                agent_id=agent_id,
                state=sm.state.value,
            )
            raise

    async def call_tool(
        self,
        session: AgentSession,
        agent_sm: AgentStateMachine,
        gateway: Any,
        *,
        tool_id: str,
        args: dict[str, Any],
        required_perm: str,
        ctx: Any = None,
        caller_role: str = "agent_runtime",
    ) -> Any:
        """Route tool I/O through ToolGateway with WAITING_TOOL transition."""
        from sigforge.layer4_decision.runtime.tool_gateway import ToolGateway

        if not isinstance(gateway, ToolGateway):
            raise TypeError("call_tool requires ToolGateway (no third path)")

        agent_sm.transition(AgentState.WAITING_TOOL)
        self.trace.record(
            "waiting_tool",
            session_id=session.session_id,
            tool_id=tool_id,
            state=agent_sm.state.value,
        )
        if session.cost is not None:
            session.cost.tool_calls += 1
        try:
            return await gateway.request(
                tool_id,
                args,
                required_perm=required_perm,
                ctx=ctx,
                caller_role=caller_role,
                session_id=session.session_id,
                correlation_id=session.correlation_id,
            )
        finally:
            if agent_sm.state is AgentState.WAITING_TOOL:
                agent_sm.transition(AgentState.RUNNING)
                self.trace.record(
                    "tool_returned",
                    session_id=session.session_id,
                    tool_id=tool_id,
                    state=agent_sm.state.value,
                )
