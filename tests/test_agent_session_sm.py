"""WP-M5.1: Agent / Session state machines (C-M5-1)."""

from __future__ import annotations

import pytest

from sigforge.layer4_decision.runtime.agent_sm import (
    AgentState,
    AgentStateMachine,
    SessionStatus,
    SessionStateMachine,
)


def test_agent_happy_path_transitions():
    sm = AgentStateMachine()
    assert sm.state is AgentState.CREATED
    sm.transition(AgentState.CONTEXT_LOADED)
    sm.transition(AgentState.RUNNING)
    sm.transition(AgentState.WAITING_TOOL)
    sm.transition(AgentState.RUNNING)
    sm.transition(AgentState.COMPLETED)
    sm.transition(AgentState.REFLECTED)
    assert sm.state is AgentState.REFLECTED


def test_agent_illegal_transition_raises():
    sm = AgentStateMachine()
    with pytest.raises(ValueError, match="illegal"):
        sm.transition(AgentState.COMPLETED)


def test_agent_failed_from_running():
    sm = AgentStateMachine()
    sm.transition(AgentState.CONTEXT_LOADED)
    sm.transition(AgentState.RUNNING)
    sm.transition(AgentState.FAILED)
    assert sm.state is AgentState.FAILED
    with pytest.raises(ValueError, match="illegal"):
        sm.transition(AgentState.COMPLETED)


def test_session_abort_terminal():
    sm = SessionStateMachine()
    assert sm.status is SessionStatus.PENDING
    sm.transition(SessionStatus.RUNNING)
    sm.transition(SessionStatus.ABORTED)
    assert sm.status is SessionStatus.ABORTED
    with pytest.raises(ValueError, match="illegal"):
        sm.transition(SessionStatus.SUCCEEDED)
