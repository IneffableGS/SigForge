"""WP-M5.3: Target governance_level L0–L3 (C-M5-5 / C-M5-6)."""

from __future__ import annotations

import inspect

import pytest

from sigforge.contracts.ai_output import (
    AiOutputLevel,
    GovernanceLevel,
    to_governance_level,
)
from sigforge.layer4_decision.runtime.output_level_gate import (
    OutputLevelGate,
    promote_to_l3_candidate,
)


def test_legacy_enum_maps_via_adapter_only():
    assert to_governance_level(AiOutputLevel.RESEARCH) is GovernanceLevel.L1
    assert to_governance_level(AiOutputLevel.PREDICTION) is GovernanceLevel.L1
    assert to_governance_level(AiOutputLevel.SIGNAL) is GovernanceLevel.L2
    assert to_governance_level(AiOutputLevel.INTENT) is GovernanceLevel.L3


def test_governance_does_not_use_raw_intent_enum_branch():
    """Business gates must not `if AiOutputLevel.INTENT` — only governance_level."""
    from sigforge.layer4_decision import intent_builder
    from sigforge.layer4_decision.agents import supervisor

    src = inspect.getsource(intent_builder) + inspect.getsource(supervisor)
    assert "AiOutputLevel.INTENT" not in src
    assert "governance_level" in inspect.getsource(intent_builder)


def test_promote_is_explicit_and_observable():
    result = promote_to_l3_candidate(
        current=GovernanceLevel.L2,
        reason="supervisor_entry",
        correlation_id="c1",
    )
    assert result.governance_level is GovernanceLevel.L3
    assert result.promoted is True
    assert result.reason == "supervisor_entry"
    assert result.correlation_id == "c1"


def test_promote_from_l0_rejected():
    result = promote_to_l3_candidate(
        current=GovernanceLevel.L0,
        reason="illegal",
        correlation_id="c1",
    )
    assert result.promoted is False
    assert result.governance_level is GovernanceLevel.L0


def test_gate_does_not_call_risk_engine():
    gate = OutputLevelGate()
    src = inspect.getsource(type(gate).annotate) + inspect.getsource(
        type(gate).require_level_or_none
    )
    assert "RiskEngine" not in src
    assert "RiskAgent" not in src
    assert "PolicyVerdict" not in src


def test_gate_aborted_clears_l3():
    gate = OutputLevelGate()
    cleared = gate.clear_l3_on_abort(GovernanceLevel.L3)
    assert cleared is GovernanceLevel.L2


def test_pipeline_complete_is_not_automatic_l3():
    gate = OutputLevelGate()
    level = gate.default_level_for_step("portfolio_manager")
    assert level is GovernanceLevel.L2
    assert gate.default_level_for_step("analysts") in (
        GovernanceLevel.L0,
        GovernanceLevel.L1,
    )
