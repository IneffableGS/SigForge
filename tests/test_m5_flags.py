"""WP0: M5 feature flags + dependency graph (C-M5-24)."""

from __future__ import annotations

from sigforge.core.config.settings import AiRuntimeSettings, SigForgeSettings
from sigforge.layer4_decision.runtime.flags import (
    M5FlagState,
    resolve_m5_flags,
    validate_flag_closure,
)


def test_defaults_all_false():
    state = resolve_m5_flags(AiRuntimeSettings(), environ={})
    assert state == M5FlagState(
        agent_runtime=False,
        ai_output_governance=False,
        memory_layers=False,
        agent_evaluation=False,
        evolution_propose=False,
        evolution_production_activate=False,
        replay_engine=False,
        forced_off=(),
    )


def test_settings_on_sigforge_defaults_ai_block_false():
    s = SigForgeSettings()
    assert s.ai.runtime_enabled is False
    assert s.ai.ai_output_governance is False
    assert s.ai.memory_layers_enabled is False
    assert s.ai.agent_evaluation is False
    assert s.ai.evolution_propose is False
    assert s.ai.evolution_production_activate is False
    assert s.ai.replay_engine is False


def test_env_one_enables_agent_runtime():
    state = resolve_m5_flags(
        AiRuntimeSettings(),
        environ={"SIGFORGE_AGENT_RUNTIME": "1"},
    )
    assert state.agent_runtime is True


def test_env_zero_overrides_settings_true():
    state = resolve_m5_flags(
        AiRuntimeSettings(runtime_enabled=True, ai_output_governance=True),
        environ={"SIGFORGE_AGENT_RUNTIME": "0"},
    )
    assert state.agent_runtime is False
    # governance requested but runtime forced off → governance forced off
    assert state.ai_output_governance is False
    assert "ai_output_governance" in state.forced_off


def test_governance_without_runtime_forced_off():
    state = resolve_m5_flags(
        AiRuntimeSettings(ai_output_governance=True),
        environ={},
    )
    assert state.agent_runtime is False
    assert state.ai_output_governance is False
    assert "ai_output_governance" in state.forced_off


def test_memory_without_runtime_forced_off():
    state = resolve_m5_flags(
        AiRuntimeSettings(memory_layers_enabled=True),
        environ={},
    )
    assert state.memory_layers is False
    assert "memory_layers" in state.forced_off


def test_evaluation_without_runtime_forced_off():
    state = resolve_m5_flags(
        AiRuntimeSettings(agent_evaluation=True),
        environ={"SIGFORGE_AGENT_EVALUATION": "1"},
    )
    assert state.agent_evaluation is False
    assert "agent_evaluation" in state.forced_off


def test_propose_requires_evaluation_and_runtime():
    state = resolve_m5_flags(
        AiRuntimeSettings(),
        environ={
            "SIGFORGE_AGENT_RUNTIME": "1",
            "SIGFORGE_EVOLUTION_PROPOSE": "1",
        },
    )
    assert state.agent_runtime is True
    assert state.agent_evaluation is False
    assert state.evolution_propose is False
    assert "evolution_propose" in state.forced_off


def test_activate_requires_propose_never_auto():
    state = resolve_m5_flags(
        AiRuntimeSettings(),
        environ={
            "SIGFORGE_AGENT_RUNTIME": "1",
            "SIGFORGE_AGENT_EVALUATION": "1",
            "SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE": "1",
        },
    )
    assert state.evolution_propose is False
    assert state.evolution_production_activate is False
    assert "evolution_production_activate" in state.forced_off


def test_legal_closure_runtime_eval_propose():
    state = resolve_m5_flags(
        AiRuntimeSettings(),
        environ={
            "SIGFORGE_AGENT_RUNTIME": "1",
            "SIGFORGE_AGENT_EVALUATION": "1",
            "SIGFORGE_EVOLUTION_PROPOSE": "1",
        },
    )
    assert state.agent_runtime is True
    assert state.agent_evaluation is True
    assert state.evolution_propose is True
    assert state.evolution_production_activate is False
    assert state.forced_off == ()


def test_replay_independent_of_runtime():
    state = resolve_m5_flags(
        AiRuntimeSettings(),
        environ={"SIGFORGE_REPLAY_ENGINE": "1"},
    )
    assert state.replay_engine is True
    assert state.agent_runtime is False
    assert state.forced_off == ()


def test_validate_flag_closure_reports_illegal():
    requested = M5FlagState(
        agent_runtime=False,
        ai_output_governance=True,
        memory_layers=False,
        agent_evaluation=False,
        evolution_propose=False,
        evolution_production_activate=False,
        replay_engine=False,
        forced_off=(),
    )
    ok, reasons = validate_flag_closure(requested)
    assert ok is False
    assert any("ai_output_governance" in r for r in reasons)
