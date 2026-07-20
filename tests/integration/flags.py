"""Acceptance flag profiles for M1–M5 Integration Validation (WP-IT.0).

Paper/Test only — these profiles do NOT imply production live trading readiness.

Profiles
--------
A. PAPER_SPINE_ON — Paper + spine flags ON (acceptance harness), including
   ``production_event_wiring_v1`` (pew_v1) for PEW v0 wiring validation.
B. FLAGS_OFF — all related spine/event/replay/pew flags OFF (Legacy regression).
C. LIVE_FORCE_OFF — document live_trading=True discipline (constructor force-off).

Replay / PEW
------------
``replay_engine`` and ``production_event_wiring_v1`` may be True inside the
acceptance harness (Profile A). Product/default ``EventSettings`` remain OFF;
a default-OFF environment is NOT a Golden Chain failure condition
(Integration_Test_Plan §A1). PEW EXIT ≠ G01-B (G01-B not opened).

M4 Host / M5 Agent Runtime / Evolution Activate stay OFF in Profile A so the
Golden Chain is not half-open on旁证 surfaces. Open those only in dedicated
旁证 tests (IT-N06/N07/N08, IT-S01/S02).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sigforge.core.config.settings import (
    AiRuntimeSettings,
    EventSettings,
    ExecutionSettings,
    PluginHostSettings,
    SigForgeSettings,
)
from sigforge.layer4_decision.runtime.flags import M5FlagState, resolve_m5_flags


# Explicit non-claim for every profile consumer.
ACCEPTANCE_NOT_LIVE_READY = (
    "Paper/Test acceptance config only — NOT production live trading readiness."
)


@dataclass(frozen=True)
class ExecutionFlagProfile:
    """Constructor-level flags for ExecutionPipeline (M1/M3)."""

    use_order_command: bool = False
    policy_spine_v1: bool = False
    portfolio_engine_v0: bool = False
    risk_split_v0: bool = False
    trading_state_v0: bool = False
    oms_truth_strict: bool = False
    live_trading: bool = False

    def as_pipeline_kwargs(self) -> dict[str, Any]:
        return {
            "use_order_command": self.use_order_command,
            "policy_spine_v1": self.policy_spine_v1,
            "risk_split_v0": self.risk_split_v0,
            "trading_state_v0": self.trading_state_v0,
            "oms_truth_strict": self.oms_truth_strict,
            "live_trading": self.live_trading,
        }


@dataclass(frozen=True)
class IntegrationFlagProfile:
    """Bundled acceptance profile — switch as a whole (no half-open mixes)."""

    name: str
    description: str
    execution: ExecutionFlagProfile
    event: EventSettings
    ai: AiRuntimeSettings
    plugin_host_enabled: bool = False
    # When True, acceptance harness expects Replay ON; default product remains OFF.
    replay_in_acceptance_harness: bool = False

    def to_settings(self) -> SigForgeSettings:
        return SigForgeSettings(
            execution=ExecutionSettings(
                backend="paper",
                use_order_command=self.execution.use_order_command,
                policy_spine_v1=self.execution.policy_spine_v1,
                portfolio_engine_v0=self.execution.portfolio_engine_v0,
                risk_split_v0=self.execution.risk_split_v0,
                trading_state_v0=self.execution.trading_state_v0,
                oms_truth_strict=self.execution.oms_truth_strict,
            ),
            event=self.event,
            ai=self.ai,
            plugins=PluginHostSettings(host_enabled=self.plugin_host_enabled),
        )

    def resolve_m5(self, *, environ: dict[str, str] | None = None) -> M5FlagState:
        return resolve_m5_flags(self.ai, environ=environ or {})


# --- Profile A: Paper + Spine ON (acceptance) ---
PAPER_SPINE_ON = IntegrationFlagProfile(
    name="PAPER_SPINE_ON",
    description=(
        "Paper spine acceptance: Policy/OrderCommand/OMS-strict/Ledger projector "
        f"ON; Replay ON in harness only. {ACCEPTANCE_NOT_LIVE_READY}"
    ),
    execution=ExecutionFlagProfile(
        use_order_command=True,
        policy_spine_v1=True,
        portfolio_engine_v0=True,
        risk_split_v0=False,
        trading_state_v0=False,
        oms_truth_strict=True,
        live_trading=False,
    ),
    event=EventSettings(
        event_envelope_v2=True,
        command_bus_v1=False,
        ledger_projector_v1=True,
        schema_registry_strict=False,
        # PEW v0 harness ON — product/default EventSettings remains False.
        production_event_wiring_v1=True,
    ),
    ai=AiRuntimeSettings(
        runtime_enabled=False,
        ai_output_governance=False,
        memory_layers_enabled=False,
        agent_evaluation=False,
        evolution_propose=False,
        evolution_production_activate=False,
        replay_engine=True,  # harness ON; product default remains False
    ),
    plugin_host_enabled=False,
    replay_in_acceptance_harness=True,
)

# --- Profile B: all related flags OFF (Legacy regression) ---
FLAGS_OFF = IntegrationFlagProfile(
    name="FLAGS_OFF",
    description=(
        "Legacy / default-off regression profile. No spine half-open path. "
        f"{ACCEPTANCE_NOT_LIVE_READY}"
    ),
    execution=ExecutionFlagProfile(),
    event=EventSettings(),
    ai=AiRuntimeSettings(),
    plugin_host_enabled=False,
    replay_in_acceptance_harness=False,
)

# --- Profile C: live force-off discipline (not Golden) ---
# Requested spine ON + live_trading True → ExecutionPipeline must force spine OFF.
LIVE_FORCE_OFF_REQUEST = ExecutionFlagProfile(
    use_order_command=True,
    policy_spine_v1=True,
    portfolio_engine_v0=True,
    oms_truth_strict=True,
    live_trading=True,
)


# --- Personal Live Trading MVP flags (WP-00 scaffold; product default OFF) ---
# Documented here for checklist / future acceptance profiles. Do NOT add to
# PAPER_SPINE_ON — G01-B / PEW semantics must stay unchanged until dedicated WPs.
LIVE_MVP_EXECUTION_FLAGS: tuple[str, ...] = (
    "mode_runtime_v0",
    "oms_lifecycle_v0",
    "execution_quote_v0",
    "risk_guard_v0",
    "fill_immutable_v0",
    "outcome_lifecycle_v0",
    "approval_expired_v0",
    "kill_switch_v0",
    "adapter_idempotency_v0",
    "recovery_v0",
    "strategy_port_v0",
    "native_alpha_projection_v0",
)


def profile_by_name(name: str) -> IntegrationFlagProfile:
    key = name.strip().upper()
    mapping = {
        PAPER_SPINE_ON.name: PAPER_SPINE_ON,
        FLAGS_OFF.name: FLAGS_OFF,
        "A": PAPER_SPINE_ON,
        "B": FLAGS_OFF,
    }
    if key not in mapping:
        raise KeyError(f"unknown integration flag profile: {name!r}")
    return mapping[key]
