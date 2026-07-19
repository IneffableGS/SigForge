"""Agent / Session state machines — cognitive only (C-M5-1)."""

from __future__ import annotations

from enum import StrEnum


class AgentState(StrEnum):
    CREATED = "CREATED"
    CONTEXT_LOADED = "CONTEXT_LOADED"
    RUNNING = "RUNNING"
    WAITING_TOOL = "WAITING_TOOL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REFLECTED = "REFLECTED"


class SessionStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    DEGRADED = "DEGRADED"
    ABORTED = "ABORTED"


_AGENT_EDGES: dict[AgentState, frozenset[AgentState]] = {
    AgentState.CREATED: frozenset({AgentState.CONTEXT_LOADED, AgentState.FAILED}),
    AgentState.CONTEXT_LOADED: frozenset({AgentState.RUNNING, AgentState.FAILED}),
    AgentState.RUNNING: frozenset(
        {AgentState.WAITING_TOOL, AgentState.COMPLETED, AgentState.FAILED}
    ),
    AgentState.WAITING_TOOL: frozenset({AgentState.RUNNING, AgentState.FAILED}),
    AgentState.COMPLETED: frozenset({AgentState.REFLECTED}),
    AgentState.FAILED: frozenset(),
    AgentState.REFLECTED: frozenset(),
}

_SESSION_EDGES: dict[SessionStatus, frozenset[SessionStatus]] = {
    SessionStatus.PENDING: frozenset({SessionStatus.RUNNING}),
    SessionStatus.RUNNING: frozenset(
        {SessionStatus.SUCCEEDED, SessionStatus.DEGRADED, SessionStatus.ABORTED}
    ),
    SessionStatus.SUCCEEDED: frozenset(),
    SessionStatus.DEGRADED: frozenset(),
    SessionStatus.ABORTED: frozenset(),
}


class AgentStateMachine:
    def __init__(self) -> None:
        self.state = AgentState.CREATED

    def legal(self, to: AgentState) -> bool:
        return to in _AGENT_EDGES.get(self.state, frozenset())

    def transition(self, to: AgentState) -> AgentState:
        if not self.legal(to):
            raise ValueError(f"illegal agent transition {self.state} -> {to}")
        self.state = to
        return self.state


class SessionStateMachine:
    def __init__(self) -> None:
        self.status = SessionStatus.PENDING

    def legal(self, to: SessionStatus) -> bool:
        return to in _SESSION_EDGES.get(self.status, frozenset())

    def transition(self, to: SessionStatus) -> SessionStatus:
        if not self.legal(to):
            raise ValueError(f"illegal session transition {self.status} -> {to}")
        self.status = to
        return self.status
