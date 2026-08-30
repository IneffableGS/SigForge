"""Control-plane facade for authorized execution-admin operations (C1.0).

Baseline remediation: ``cli`` must not import ``layer5_execution`` directly;
``application`` (Control) is the authorized seam. Pure re-export — zero
behavior change. Do not add logic here.
"""
from __future__ import annotations

from sigforge.layer5_execution.approval_policy import should_auto_confirm
from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.ops.incident import IncidentLog
from sigforge.layer5_execution.ops.runner import OpsReliabilityRunner
from sigforge.layer5_execution.ops.service import OpsReliabilityService
from sigforge.layer5_execution.recovery.fill_correction import FillCorrectionService
from sigforge.layer5_execution.safety.flatten import (
    CONFIRM_FLATTEN,
    EmergencyFlatten,
    FlattenConfirmError,
    FlattenInFlightError,
)
from sigforge.layer5_execution.safety.kill import (
    CONFIRM_KILL,
    CONFIRM_RESUME,
    KillConfirmError,
    KillSwitch,
)
from sigforge.layer5_execution.truth.skip_policy import (
    SkipFlagsForbiddenError,
    assert_skip_flags_allowed,
)
from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup

__all__ = [
    "CONFIRM_FLATTEN",
    "CONFIRM_KILL",
    "CONFIRM_RESUME",
    "EmergencyFlatten",
    "EngineTarget",
    "ExecutionTruthStartup",
    "FillCorrectionService",
    "FillEngine",
    "FillIngestService",
    "FlattenConfirmError",
    "FlattenInFlightError",
    "IncidentLog",
    "KillConfirmError",
    "KillSwitch",
    "OpsReliabilityRunner",
    "OpsReliabilityService",
    "SignalBridge",
    "SkipFlagsForbiddenError",
    "assert_skip_flags_allowed",
    "should_auto_confirm",
]
