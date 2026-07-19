"""M5 Agent Runtime package."""

from sigforge.layer4_decision.runtime.agent_sm import (
    AgentState,
    AgentStateMachine,
    SessionStatus,
    SessionStateMachine,
)
from sigforge.layer4_decision.runtime.facade import AgentRuntime, AgentSessionResult
from sigforge.layer4_decision.runtime.flags import (
    M5FlagState,
    resolve_m5_flags,
    validate_flag_closure,
)

__all__ = [
    "AgentRuntime",
    "AgentSessionResult",
    "AgentState",
    "AgentStateMachine",
    "M5FlagState",
    "SessionStatus",
    "SessionStateMachine",
    "resolve_m5_flags",
    "validate_flag_closure",
]
