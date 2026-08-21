"""R7: Small-Live Readiness contract (machine-checkable, fail-closed).

REAL_TRADING_ELIGIBLE is emitted ONLY when every required capability is True.
No default, no mode/config trick, no candidate forgery: every blocker is
reported. Being ELIGIBLE never authorizes an order - a separate human final
approval is required.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SmallLiveReadinessState:
    certified_candidate: bool = False
    certification_evidence_verified: bool = False
    positive_net_economics_verified: bool = False
    ci_lower_ge_22bps_verified: bool = False
    sample_count_ok: bool = False
    multiplicity_accounted: bool = False
    no_leakage_verified: bool = False
    paper_shadow_pass: bool = False
    demo_testnet_soak_pass: bool = False
    soak_duration_ok: bool = False
    venue_cost_verified: bool = False
    immutable_dataset_verified: bool = False
    snapshot_fingerprint_verified: bool = False
    strategy_engine_sole_intent_producer: bool = False
    risk_budget_sizing_sole_authority: bool = False
    leverage_constraint_enforced: bool = False
    position_limits_ok: bool = False
    leverage_limits_ok: bool = False
    position_manager_sole_lifecycle_exit_authority: bool = False
    reduce_only_close_verified: bool = False
    reconciliation_verified: bool = False
    watchdog_polling_verified: bool = False
    kill_switch_verified: bool = False
    emergency_flatten_verified: bool = False
    hitl_verified: bool = False
    venue_gate_verified: bool = False
    tca_attribution_verified: bool = False
    audit_evidence_verified: bool = False
    restart_recovery_verified: bool = False
    rollback_plan_ok: bool = False
    credential_profile_isolated: bool = False
    operational_runbook_ready: bool = False
    operational_monitoring_ok: bool = False


_REQUIRED = tuple(SmallLiveReadinessState.__dataclass_fields__.keys())


@dataclass(frozen=True)
class SmallLiveReadinessVerdict:
    eligible: bool
    blockers: tuple[str, ...] = field(default_factory=tuple)


def evaluate_small_live_readiness(
    state: SmallLiveReadinessState,
) -> SmallLiveReadinessVerdict:
    blockers = tuple(
        name for name in _REQUIRED if not bool(getattr(state, name))
    )
    return SmallLiveReadinessVerdict(
        eligible=not blockers,
        blockers=blockers,
    )


def current_readiness_verdict() -> SmallLiveReadinessVerdict:
    """Current system state: no candidate, no promotion passes -> NOT ELIGIBLE."""
    return evaluate_small_live_readiness(SmallLiveReadinessState())
