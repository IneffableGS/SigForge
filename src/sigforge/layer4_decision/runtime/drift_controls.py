"""AI Drift control wiring — DRIFT-1…4 (C-M5-26)."""

from __future__ import annotations

from sigforge.layer4_decision.runtime.trace_sink import TraceSink
from sigforge.layer7_evolution.evaluation_record import (
    EvaluationRecord,
    evaluation_meets_production_gate,
)
from sigforge.persistence.replay.types import ReplayNarrative
from sigforge.persistence.replay.validation import validate_replay_narrative


class DriftViolation(PermissionError):
    """Raised when an AI Drift control would be violated."""


class DriftControls:
    def __init__(self, *, trace: TraceSink | None = None) -> None:
        self.trace = trace or TraceSink()

    def assert_runtime_trace(self, session_id: str) -> None:
        """DRIFT-1: Runtime Trace must have session/agent/tool/cost events."""
        if not any(
            e.get("session_id") == session_id for e in self.trace.events
        ):
            raise DriftViolation(
                f"Runtime Trace missing for session_id={session_id!r} (DRIFT-1)"
            )

    def assert_evaluation_gate(self, records: list[EvaluationRecord]) -> None:
        """DRIFT-3: block Production elevate without minimum Evaluation quality."""
        if not records or not any(evaluation_meets_production_gate(r) for r in records):
            raise DriftViolation(
                "Evaluation Gate: insufficient quality for Production (DRIFT-3)"
            )

    def assert_replay_not_authority(self, narrative: ReplayNarrative) -> None:
        """DRIFT-4: Narrative ≠ Decision; must not activate config."""
        report = validate_replay_narrative(narrative)
        if report.is_decision or report.may_activate_config or narrative.produces_facts:
            raise DriftViolation(
                "Replay Narrative must not be treated as Decision or activate config "
                "(DRIFT-4)"
            )
        # Incomplete coverage is OK as narrative, but still not authority
        if not report.ok_as_narrative:
            raise DriftViolation("Replay Narrative not valid read-only view (DRIFT-4)")
