"""Session manager + cost ledger (cognitive session, not OMS)."""

from __future__ import annotations

import contextvars
import uuid
from dataclasses import dataclass, field

from sigforge.layer4_decision.runtime.agent_sm import SessionStateMachine, SessionStatus

_current_session_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "m5_agent_session_id", default=None
)


def current_session_id() -> str | None:
    """AgentRuntime session id for the active pipeline (Working Memory scope)."""
    return _current_session_id.get()


def bind_session_id(session_id: str) -> contextvars.Token[str | None]:
    return _current_session_id.set(session_id)


def reset_session_id(token: contextvars.Token[str | None]) -> None:
    _current_session_id.reset(token)


@dataclass
class CostLedger:
    session_id: str
    correlation_id: str
    llm_calls: int = 0
    llm_tokens_in: int = 0
    llm_tokens_out: int = 0
    tool_calls: int = 0
    estimated_cost_usd: float | None = None
    budget_limit: float | None = None
    budget_remaining: float | None = None
    truncated: bool = False


@dataclass
class AgentSession:
    session_id: str
    correlation_id: str
    symbol: str
    sm: SessionStateMachine = field(default_factory=SessionStateMachine)
    cost: CostLedger | None = None
    abort_reason: str | None = None

    def __post_init__(self) -> None:
        if self.cost is None:
            self.cost = CostLedger(
                session_id=self.session_id,
                correlation_id=self.correlation_id,
            )

    @property
    def status(self) -> SessionStatus:
        return self.sm.status


class SessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, AgentSession] = {}

    def start(self, *, correlation_id: str, symbol: str) -> AgentSession:
        session_id = f"ars-{uuid.uuid4().hex[:12]}"
        session = AgentSession(
            session_id=session_id,
            correlation_id=correlation_id,
            symbol=symbol,
        )
        session.sm.transition(SessionStatus.RUNNING)
        self._sessions[session_id] = session
        return session

    def succeed(self, session: AgentSession) -> None:
        session.sm.transition(SessionStatus.SUCCEEDED)

    def degrade(self, session: AgentSession, reason: str) -> None:
        session.abort_reason = reason
        session.sm.transition(SessionStatus.DEGRADED)

    def abort(self, session: AgentSession, reason: str) -> None:
        session.abort_reason = reason
        session.cost.truncated = True
        session.sm.transition(SessionStatus.ABORTED)

    def get(self, session_id: str) -> AgentSession | None:
        return self._sessions.get(session_id)
