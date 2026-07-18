"""M5 feature flags + dependency graph (C-M5-23/24).

Default: all OFF. Illegal closures force child flags OFF (no half-open state).
Replay may be independent of Agent Runtime.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

_ENV_TRUE = frozenset({"1", "true", "yes", "on"})
_ENV_FALSE = frozenset({"0", "false", "no", "off"})


@dataclass(frozen=True)
class M5FlagState:
    agent_runtime: bool
    ai_output_governance: bool
    memory_layers: bool
    agent_evaluation: bool
    evolution_propose: bool
    evolution_production_activate: bool
    replay_engine: bool
    forced_off: tuple[str, ...] = ()


def _parse_env_bool(raw: str | None) -> bool | None:
    if raw is None or str(raw).strip() == "":
        return None
    v = str(raw).strip().lower()
    if v in _ENV_FALSE:
        return False
    if v in _ENV_TRUE:
        return True
    raise ValueError(f"invalid boolean env value={raw!r}")


def _resolve_one(
    settings_value: bool,
    env_key: str,
    environ: Mapping[str, str],
) -> bool:
    parsed = _parse_env_bool(environ.get(env_key))
    if parsed is not None:
        return parsed
    return bool(settings_value)


def validate_flag_closure(state: M5FlagState) -> tuple[bool, list[str]]:
    """Return (ok, reasons) for a *requested* state before forcing."""
    reasons: list[str] = []
    if state.ai_output_governance and not state.agent_runtime:
        reasons.append("ai_output_governance requires agent_runtime")
    if state.memory_layers and not state.agent_runtime:
        reasons.append("memory_layers requires agent_runtime")
    if state.agent_evaluation and not state.agent_runtime:
        reasons.append("agent_evaluation requires agent_runtime")
    if state.evolution_propose and not (state.agent_runtime and state.agent_evaluation):
        reasons.append("evolution_propose requires agent_runtime and agent_evaluation")
    if state.evolution_production_activate and not state.evolution_propose:
        reasons.append("evolution_production_activate requires evolution_propose")
    return (len(reasons) == 0, reasons)


def resolve_m5_flags(
    settings: object,
    *,
    environ: Mapping[str, str] | None = None,
) -> M5FlagState:
    """Resolve M5 flags from settings + env, then apply dependency forcing.

    ``settings`` is typically ``AiRuntimeSettings`` (duck-typed attributes).
    """
    import os

    env: Mapping[str, str] = environ if environ is not None else os.environ

    requested = M5FlagState(
        agent_runtime=_resolve_one(
            getattr(settings, "runtime_enabled", False),
            "SIGFORGE_AGENT_RUNTIME",
            env,
        ),
        ai_output_governance=_resolve_one(
            getattr(settings, "ai_output_governance", False),
            "SIGFORGE_AI_OUTPUT_GOVERNANCE",
            env,
        ),
        memory_layers=_resolve_one(
            getattr(settings, "memory_layers_enabled", False),
            "SIGFORGE_MEMORY_LAYERS",
            env,
        ),
        agent_evaluation=_resolve_one(
            getattr(settings, "agent_evaluation", False),
            "SIGFORGE_AGENT_EVALUATION",
            env,
        ),
        evolution_propose=_resolve_one(
            getattr(settings, "evolution_propose", False),
            "SIGFORGE_EVOLUTION_PROPOSE",
            env,
        ),
        evolution_production_activate=_resolve_one(
            getattr(settings, "evolution_production_activate", False),
            "SIGFORGE_EVOLUTION_PRODUCTION_ACTIVATE",
            env,
        ),
        replay_engine=_resolve_one(
            getattr(settings, "replay_engine", False),
            "SIGFORGE_REPLAY_ENGINE",
            env,
        ),
        forced_off=(),
    )

    agent_runtime = requested.agent_runtime
    forced: list[str] = []

    def _child(name: str, wanted: bool, allowed: bool) -> bool:
        if wanted and not allowed:
            forced.append(name)
            return False
        return wanted

    ai_output_governance = _child(
        "ai_output_governance",
        requested.ai_output_governance,
        agent_runtime,
    )
    memory_layers = _child(
        "memory_layers",
        requested.memory_layers,
        agent_runtime,
    )
    agent_evaluation = _child(
        "agent_evaluation",
        requested.agent_evaluation,
        agent_runtime,
    )
    evolution_propose = _child(
        "evolution_propose",
        requested.evolution_propose,
        agent_runtime and agent_evaluation,
    )
    evolution_production_activate = _child(
        "evolution_production_activate",
        requested.evolution_production_activate,
        evolution_propose,
    )
    # Replay: independent (no force relative to runtime)
    replay_engine = requested.replay_engine

    return M5FlagState(
        agent_runtime=agent_runtime,
        ai_output_governance=ai_output_governance,
        memory_layers=memory_layers,
        agent_evaluation=agent_evaluation,
        evolution_propose=evolution_propose,
        evolution_production_activate=evolution_production_activate,
        replay_engine=replay_engine,
        forced_off=tuple(forced),
    )
