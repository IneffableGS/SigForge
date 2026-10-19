"""Small-live readiness state assembler (application-owned, fail-closed).

The authoritative 33-field readiness contract lives in
``small_live_readiness.py``.  This module gives the application/coordinator
layer a single, explicit assembly seam that never invents facts and never
defaults missing evidence to success.  ``None`` always becomes ``False`` so a
missing fact is still a blocker.
"""

from __future__ import annotations

from dataclasses import dataclass

from sigforge.application.readiness.small_live_readiness import (
    SmallLiveReadinessState,
    SmallLiveReadinessVerdict,
    evaluate_small_live_readiness,
)


class SmallLiveReadinessAssemblerError(ValueError):
    """Invalid readiness fact; never silently coerced to success."""


@dataclass(frozen=True)
class SmallLiveReadinessFacts:
    """Explicit application-layer readiness facts.

    ``None`` means "not verified" and is intentionally distinct from a fact
    that was actually checked and found false.  Both become ``False`` in the
    boolean readiness contract.
    """

    certified_candidate: bool | None = None
    certification_evidence_verified: bool | None = None
    positive_net_economics_verified: bool | None = None
    ci_lower_ge_22bps_verified: bool | None = None
    sample_count_ok: bool | None = None
    multiplicity_accounted: bool | None = None
    no_leakage_verified: bool | None = None
    paper_shadow_pass: bool | None = None
    demo_testnet_soak_pass: bool | None = None
    soak_duration_ok: bool | None = None
    venue_cost_verified: bool | None = None
    immutable_dataset_verified: bool | None = None
    snapshot_fingerprint_verified: bool | None = None
    strategy_engine_sole_intent_producer: bool | None = None
    risk_budget_sizing_sole_authority: bool | None = None
    leverage_constraint_enforced: bool | None = None
    position_limits_ok: bool | None = None
    leverage_limits_ok: bool | None = None
    position_manager_sole_lifecycle_exit_authority: bool | None = None
    reduce_only_close_verified: bool | None = None
    reconciliation_verified: bool | None = None
    watchdog_polling_verified: bool | None = None
    kill_switch_verified: bool | None = None
    emergency_flatten_verified: bool | None = None
    hitl_verified: bool | None = None
    venue_gate_verified: bool | None = None
    tca_attribution_verified: bool | None = None
    audit_evidence_verified: bool | None = None
    restart_recovery_verified: bool | None = None
    rollback_plan_ok: bool | None = None
    credential_profile_isolated: bool | None = None
    operational_runbook_ready: bool | None = None
    operational_monitoring_ok: bool | None = None

    def __post_init__(self) -> None:
        """Reject non-boolean facts instead of coercing them to success."""

        for name in SmallLiveReadinessState.__dataclass_fields__:
            value = getattr(self, name)
            if value is not None and not isinstance(value, bool):
                raise SmallLiveReadinessAssemblerError(
                    f"SMALL_LIVE_READINESS_INVALID_FACT:{name}"
                )


def build_small_live_readiness_state(
    facts: SmallLiveReadinessFacts,
) -> SmallLiveReadinessState:
    """Assemble the canonical boolean readiness state from explicit facts.

    Missing or unknown facts stay fail-closed.  No default ``True`` exists and
    no partial readiness is promoted to full readiness.
    """

    return SmallLiveReadinessState(
        **{
            name: (False if getattr(facts, name) is None else bool(getattr(facts, name)))
            for name in SmallLiveReadinessState.__dataclass_fields__
        }
    )


def build_small_live_readiness_verdict(
    facts: SmallLiveReadinessFacts,
) -> SmallLiveReadinessVerdict:
    """Evaluate the assembled readiness state without caching or overriding."""

    return evaluate_small_live_readiness(build_small_live_readiness_state(facts))


__all__ = [
    "SmallLiveReadinessAssemblerError",
    "SmallLiveReadinessFacts",
    "build_small_live_readiness_state",
    "build_small_live_readiness_verdict",
]
