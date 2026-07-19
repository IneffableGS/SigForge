"""WP-IT.0: integration scaffold only — no Golden Chain assertions.

Verifies flag profiles resolve, fixtures construct, and live force-off
discipline holds at the ExecutionPipeline boundary.
"""

from __future__ import annotations

import pytest

from tests.integration.flags import (
    ACCEPTANCE_NOT_LIVE_READY,
    FLAGS_OFF,
    LIVE_FORCE_OFF_REQUEST,
    PAPER_SPINE_ON,
    profile_by_name,
)
from tests.integration.spine_fixtures import (
    make_event_store,
    make_intent,
    make_ledger,
    make_pipeline,
    new_correlation_id,
)

pytestmark = pytest.mark.m1_m5_integration


def test_acceptance_disclaimer_is_explicit():
    assert "NOT production live trading readiness" in ACCEPTANCE_NOT_LIVE_READY
    assert "live" in PAPER_SPINE_ON.description.lower()
    assert "NOT" in PAPER_SPINE_ON.description or "not" in PAPER_SPINE_ON.description


def test_profile_a_paper_spine_on_settings():
    settings = PAPER_SPINE_ON.to_settings()
    assert settings.execution.backend == "paper"
    assert settings.execution.policy_spine_v1 is True
    assert settings.execution.use_order_command is True
    assert settings.execution.oms_truth_strict is True
    assert settings.execution.portfolio_engine_v0 is True
    assert settings.event.ledger_projector_v1 is True
    assert settings.event.event_envelope_v2 is True
    assert settings.event.production_event_wiring_v1 is True
    assert settings.plugins.host_enabled is False
    assert settings.ai.runtime_enabled is False
    assert settings.ai.evolution_production_activate is False
    assert settings.ai.replay_engine is True
    assert PAPER_SPINE_ON.replay_in_acceptance_harness is True
    assert PAPER_SPINE_ON.execution.live_trading is False

    m5 = PAPER_SPINE_ON.resolve_m5()
    assert m5.replay_engine is True
    assert m5.agent_runtime is False
    assert m5.evolution_production_activate is False


def test_profile_b_flags_off_settings():
    settings = FLAGS_OFF.to_settings()
    assert settings.execution.policy_spine_v1 is False
    assert settings.execution.use_order_command is False
    assert settings.execution.oms_truth_strict is False
    assert settings.event.ledger_projector_v1 is False
    assert settings.event.production_event_wiring_v1 is False
    assert settings.ai.replay_engine is False
    assert FLAGS_OFF.replay_in_acceptance_harness is False

    m5 = FLAGS_OFF.resolve_m5(environ={})
    assert m5.replay_engine is False
    assert m5.forced_off == ()


def test_profile_by_name_aliases():
    assert profile_by_name("A") is PAPER_SPINE_ON
    assert profile_by_name("B") is FLAGS_OFF
    assert profile_by_name("paper_spine_on") is PAPER_SPINE_ON


def test_profiles_differ_on_spine_flags():
    on = PAPER_SPINE_ON.execution
    off = FLAGS_OFF.execution
    assert on.policy_spine_v1 != off.policy_spine_v1
    assert on.use_order_command != off.use_order_command


def test_make_intent_sets_correlation_id():
    corr = new_correlation_id(prefix="scaffold")
    intent = make_intent(correlation_id=corr)
    assert intent.correlation_id == corr
    assert intent.intent_id
    assert "Agent" not in (intent.thesis_summary or "")


def test_paper_spine_pipeline_fixture_constructs(tmp_path):
    pipe, ex, repo = make_pipeline(tmp_path, profile=PAPER_SPINE_ON)
    assert pipe.policy_spine_v1 is True
    assert pipe.use_order_command is True
    assert pipe.oms_truth_strict is True
    assert pipe._live_trading is False
    assert ex is not None
    assert repo is not None


def test_flags_off_pipeline_fixture_constructs(tmp_path):
    pipe, _ex, _repo = make_pipeline(tmp_path, profile=FLAGS_OFF)
    assert pipe.policy_spine_v1 is False
    assert pipe.use_order_command is False


def test_live_force_off_disables_spine_at_pipeline(tmp_path):
    """Profile C: requesting spine ON under live_trading must force OFF (IT-N04 prep)."""
    pipe, _ex, _repo = make_pipeline(tmp_path, profile=LIVE_FORCE_OFF_REQUEST)
    assert LIVE_FORCE_OFF_REQUEST.live_trading is True
    assert LIVE_FORCE_OFF_REQUEST.policy_spine_v1 is True
    assert pipe.policy_spine_v1 is False
    assert pipe.use_order_command is False


def test_ledger_and_event_store_handles(tmp_path):
    ledger = make_ledger(tmp_path)
    store = make_event_store(tmp_path)
    assert ledger is not None
    assert store is not None


def test_conftest_fixtures_wire(
    paper_spine_on_profile,
    flags_off_profile,
    correlation_id,
    spine_intent,
    paper_spine_pipeline,
    flags_off_pipeline,
    decision_ledger,
    event_store,
    acceptance_disclaimer,
):
    assert paper_spine_on_profile.name == "PAPER_SPINE_ON"
    assert flags_off_profile.name == "FLAGS_OFF"
    assert spine_intent.correlation_id == correlation_id
    pipe_on, _, _ = paper_spine_pipeline
    pipe_off, _, _ = flags_off_pipeline
    assert pipe_on.policy_spine_v1 is True
    assert pipe_off.policy_spine_v1 is False
    assert decision_ledger is not None
    assert event_store is not None
    assert "NOT production live trading readiness" in acceptance_disclaimer
