"""WP-M5.9: AI Drift controls DRIFT-1…4 (C-M5-26)."""

from __future__ import annotations

import pytest

from sigforge.core.events.catalog import EventType
from sigforge.core.events.schema_registry import SchemaRegistry
from sigforge.layer4_decision.runtime.drift_controls import (
    DriftControls,
    DriftViolation,
)
from sigforge.layer4_decision.runtime.trace_sink import TraceSink
from sigforge.layer4_decision.runtime.version_pinning import SessionVersionPins
from sigforge.layer7_evolution.evaluation_record import (
    EvaluationMetrics,
    EvaluationRecord,
)
from sigforge.layer7_evolution.planner import EvolutionPlanner, ProposalRejected
from sigforge.layer7_evolution.evolution_registry import EvolutionRegistry
from sigforge.layer7_evolution.evolution_update import EvolutionClass
from sigforge.persistence.replay.types import GapMarker, GapReason, ReplayNarrative
from sigforge.persistence.replay.validation import validate_replay_narrative


def test_cognitive_event_types_registered_before_use():
    from sigforge.layer4_decision.runtime.cognitive_events import (
        register_m5_cognitive_schemas,
    )

    reg = SchemaRegistry()
    register_m5_cognitive_schemas(reg)
    assert EventType.AI_L3_CANDIDATE.value in {
        t for (t, _v) in reg._regs  # noqa: SLF001
    }
    assert EventType.AI_SUPERVISOR_RESULT.value in {
        t for (t, _v) in reg._regs  # noqa: SLF001
    }
    assert reg.validate_event(
        type(
            "E",
            (),
            {
                "event_type": EventType.AI_L3_CANDIDATE.value,
                "schema_version": "1",
            },
        )()
    ).ok


def test_drift1_runtime_trace_required():
    controls = DriftControls(trace=TraceSink())
    with pytest.raises(DriftViolation, match="trace|Trace"):
        controls.assert_runtime_trace("sess-missing")
    controls.trace.record("session_started", session_id="sess-1")
    controls.assert_runtime_trace("sess-1")


def test_drift2_version_pinning_unavailable():
    pins = SessionVersionPins(session_id="s1", correlation_id="c1")
    pins.pin_model("pm", None)
    pins.pin_plugin("echo", "1.0.0")
    refs = pins.as_refs()
    assert refs["model_refs"][0]["version"] == "unavailable"
    assert refs["plugin_refs"][0]["version"] == "1.0.0"


def test_drift3_evaluation_gate_blocks_production_propose():
    reg = EvolutionRegistry()
    planner = EvolutionPlanner(registry=reg)
    empty = EvaluationRecord(
        correlation_id="c1",
        symbol="BTC/USDT",
        metrics=EvaluationMetrics(),
        summary="empty",
    )
    with pytest.raises(ProposalRejected, match="Evaluation Gate"):
        planner.propose_from_proposals(
            [],
            records=[empty],
            class_=EvolutionClass.PRODUCTION,
        )


def test_drift4_replay_validation_rejects_as_decision():
    narrative = ReplayNarrative(
        correlation_id="c1",
        spine_coverage={"trade_intent": True, "order_command": False, "outcome": True},
        gaps=[
            GapMarker(
                expected_spine_node="order_command",
                reason=GapReason.MISSING_EVENT,
            )
        ],
    )
    report = validate_replay_narrative(narrative)
    assert report.ok_as_narrative is True
    assert report.is_decision is False
    assert report.may_activate_config is False
    assert report.coverage_ratio < 1.0
    # Valid narrative is allowed as explanation; false Decision claim is blocked
    DriftControls().assert_replay_not_authority(narrative)
    bad = narrative.model_copy(update={"is_decision": True})
    with pytest.raises(DriftViolation, match="Decision|activate|config"):
        DriftControls().assert_replay_not_authority(bad)
