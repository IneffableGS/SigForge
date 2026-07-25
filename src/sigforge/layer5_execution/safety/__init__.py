"""Safety Control Plane — state machine (Phase 2B-1).

Consumes Execution Truth; does not invent fills/positions or modify Truth.
"""

from __future__ import annotations

from sigforge.layer5_execution.safety.flatten import (
    CONFIRM_FLATTEN,
    EmergencyFlatten,
    FlattenConfirmError,
    FlattenInFlightError,
    FlattenResult,
)
from sigforge.layer5_execution.safety.gate import GateDecision, TradingSafetyGate
from sigforge.layer5_execution.safety.kill import (
    CONFIRM_KILL,
    CONFIRM_RESUME,
    KillConfirmError,
    KillResult,
    KillSwitch,
)
from sigforge.layer5_execution.safety.machine import SafetyStateMachine
from sigforge.layer5_execution.safety.state import (
    IllegalTransitionError,
    SafetyAuditEvent,
    SafetySnapshot,
    SafetyState,
)

__all__ = [
    "CONFIRM_FLATTEN",
    "CONFIRM_KILL",
    "CONFIRM_RESUME",
    "EmergencyFlatten",
    "FlattenConfirmError",
    "FlattenInFlightError",
    "FlattenResult",
    "GateDecision",
    "IllegalTransitionError",
    "KillConfirmError",
    "KillResult",
    "KillSwitch",
    "SafetyAuditEvent",
    "SafetySnapshot",
    "SafetyState",
    "SafetyStateMachine",
    "TradingSafetyGate",
]
