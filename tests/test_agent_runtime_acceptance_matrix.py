"""WP-EXIT: M5 acceptance matrix — flags off regression + negative paths + gaps."""

from __future__ import annotations

from pathlib import Path

from sigforge.core.config.settings import AiRuntimeSettings, SigForgeSettings
from sigforge.layer4_decision.runtime.flags import resolve_m5_flags
from sigforge.layer4_decision.runtime.negative_paths import (
    FORBIDDEN_EDGES,
    scan_forbidden_edges,
)


_REPO = Path(__file__).resolve().parents[1]
_SRC = _REPO / "src" / "sigforge"


def test_exit_all_flags_default_off():
    state = resolve_m5_flags(AiRuntimeSettings(), environ={})
    assert state.agent_runtime is False
    assert state.ai_output_governance is False
    assert state.memory_layers is False
    assert state.agent_evaluation is False
    assert state.evolution_propose is False
    assert state.evolution_production_activate is False
    assert state.replay_engine is False
    assert state.forced_off == ()
    s = SigForgeSettings()
    assert s.ai.runtime_enabled is False


def test_exit_five_negative_path_edges_hard_assert():
    names = {e.name for e in FORBIDDEN_EDGES}
    assert names == {
        "Agent→Broker",
        "Agent→OrderCommand",
        "Plugin→Risk Override",
        "Evolution→Live Config",
        "Replay→CommandBus",
    }
    roots = [
        _SRC / "layer4_decision",
        _SRC / "layer7_evolution",
        _SRC / "intelligence" / "tools",
        _SRC / "persistence" / "replay",
        _SRC / "application" / "decision_replay.py",
    ]
    findings = scan_forbidden_edges(roots)
    assert findings == [], f"forbidden edges: {findings}"


def test_exit_modules_present():
    """Design §1.5 core modules exist for Exit claim."""
    required = [
        _SRC / "layer4_decision" / "runtime" / "facade.py",
        _SRC / "layer4_decision" / "runtime" / "output_level_gate.py",
        _SRC / "layer4_decision" / "runtime" / "tool_gateway.py",
        _SRC / "layer4_decision" / "runtime" / "drift_controls.py",
        _SRC / "layer4_decision" / "runtime" / "version_pinning.py",
        _SRC / "layer6_memory" / "facade.py",
        _SRC / "layer7_evolution" / "evaluation_record.py",
        _SRC / "layer7_evolution" / "planner.py",
        _SRC / "layer7_evolution" / "controlled_pipeline.py",
        _SRC / "persistence" / "replay" / "engine.py",
    ]
    missing = [str(p) for p in required if not p.is_file()]
    assert missing == []


def test_exit_out_of_scope_not_claimed():
    """M5 must not ship engines/* move or Evolution marketplace."""
    engines = _SRC / "engines"
    assert not engines.is_dir() or not any(engines.iterdir())
    marketplace = _SRC / "layer7_evolution" / "marketplace.py"
    assert not marketplace.is_file()
