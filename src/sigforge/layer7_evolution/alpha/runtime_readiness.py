"""Wave N P5 - Runtime Enablement Readiness Gate (Wave N final).

Layered readiness (reuse Wave K/M pattern) for the SHADOW runtime enablement:
  TECHNICAL   - P1 provider, P2 shadow runtime, P3 outcome closure,
                P4 learning driver all complete
  EVIDENCE    - real, verifiable, auditable production outcomes
  OPERATIONAL - evidence + human approval + profile flag enabled
  SHADOW RUNTIME ENABLEMENT - fail-closed
Production Decision Authority is EXPLICITLY BLOCKED (never enabled here).
No expected_edge_bps; no auto-enable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RuntimeEnablementReadinessReport:
    technically_ready: bool
    evidence_ready: bool
    operationally_ready: bool
    shadow_runtime_enablement_ready: bool
    decision_authority_enabled: bool
    runtime_evidence: dict[str, Any]
    evidence_source: str
    production_outcomes: int
    human_approved: bool
    profile_enabled: bool
    integration_mode: str
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "technically_ready": self.technically_ready,
            "evidence_ready": self.evidence_ready,
            "operationally_ready": self.operationally_ready,
            "shadow_runtime_enablement_ready": self.shadow_runtime_enablement_ready,
            "decision_authority_enabled": self.decision_authority_enabled,
            "runtime_evidence": dict(self.runtime_evidence),
            "evidence_source": self.evidence_source,
            "production_outcomes": self.production_outcomes,
            "human_approved": self.human_approved,
            "profile_enabled": self.profile_enabled,
            "integration_mode": self.integration_mode,
            "reasons": list(self.reasons),
        }


def evaluate_runtime_enablement_readiness(
    *,
    provider_ok: bool = False,
    shadow_runtime_ok: bool = False,
    outcome_closure_ok: bool = False,
    learning_driver_ok: bool = False,
    evidence_source: str = "none",
    production_outcomes: int = 0,
    min_outcomes: int = 1,
    human_approved: bool = False,
    profile_enabled: bool = False,
    integration_mode: str = "audit_only",
) -> RuntimeEnablementReadinessReport:
    """Pure readiness verdict. Never writes; never auto-enables anything."""
    reasons: list[str] = []

    technically = all(
        (
            provider_ok,
            shadow_runtime_ok,
            outcome_closure_ok,
            learning_driver_ok,
        )
    )
    if not technically:
        reasons.append(
            "technical readiness incomplete (P1 provider / P2 shadow runtime / "
            "P3 outcome closure / P4 learning driver)"
        )

    evidence_ok = (
        technically
        and evidence_source == "real_validated"
        and production_outcomes >= min_outcomes
    )
    if evidence_source != "real_validated":
        if evidence_source == "test_fixture":
            reasons.append(
                "evidence source test_fixture: test evidence, NOT production "
                "evidence"
            )
        else:
            reasons.append(
                "no real production outcomes evidence (fail-closed)"
            )
    elif production_outcomes < min_outcomes:
        reasons.append(
            f"production outcomes insufficient: {production_outcomes} < "
            f"{min_outcomes}"
        )

    if not human_approved:
        reasons.append(
            "human approval missing (pending approval; never auto-approved)"
        )
    if not profile_enabled:
        reasons.append(
            "alpha runtime profile flag not enabled (ops must enable explicitly)"
        )

    operational = evidence_ok and human_approved and profile_enabled
    shadow_ready = operational
    if not shadow_ready:
        reasons.append("SHADOW RUNTIME ENABLEMENT BLOCKED (see reasons above)")
    reasons.append(
        "Production Decision Authority BLOCKED by design (Wave K/M readiness "
        "gates; requires real edge + separate approval)"
    )

    return RuntimeEnablementReadinessReport(
        technically_ready=technically,
        evidence_ready=evidence_ok,
        operationally_ready=operational,
        shadow_runtime_enablement_ready=shadow_ready,
        decision_authority_enabled=False,
        runtime_evidence={
            "production_outcomes": production_outcomes,
            "min_outcomes": min_outcomes,
        },
        evidence_source=evidence_source,
        production_outcomes=production_outcomes,
        human_approved=human_approved,
        profile_enabled=profile_enabled,
        integration_mode=integration_mode,
        reasons=tuple(reasons),
    )


@dataclass(frozen=True)
class ActivationReadinessReport:
    """P0-B activation readiness: authority -> evidence -> shadow -> readiness.

    Adds the authority-loop verification on top of the Wave N runtime
    enablement gate. ``decision_authority_enabled`` is ALWAYS False: this gate
    can certify shadow activation readiness, never production decision
    authority or live trading.
    """

    technically_ready: bool
    evidence_ready: bool
    authority_loop_ok: bool
    operationally_ready: bool
    activation_ready: bool
    decision_authority_enabled: bool
    profile_enabled: bool
    integration_mode: str
    human_approved: bool
    approval_source: str
    authority_state: str | None
    authority_allowed: bool
    shadow_evidence_present: bool
    shadow_eligible: int
    shadow_rejected: int
    production_outcomes: int
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "technically_ready": self.technically_ready,
            "evidence_ready": self.evidence_ready,
            "authority_loop_ok": self.authority_loop_ok,
            "operationally_ready": self.operationally_ready,
            "activation_ready": self.activation_ready,
            "decision_authority_enabled": self.decision_authority_enabled,
            "profile_enabled": self.profile_enabled,
            "integration_mode": self.integration_mode,
            "human_approved": self.human_approved,
            "approval_source": self.approval_source,
            "authority_state": self.authority_state,
            "authority_allowed": self.authority_allowed,
            "shadow_evidence_present": self.shadow_evidence_present,
            "shadow_eligible": self.shadow_eligible,
            "shadow_rejected": self.shadow_rejected,
            "production_outcomes": self.production_outcomes,
            "reasons": list(self.reasons),
        }


_BLOCKING_AUTHORITY_STATES = frozenset(
    {"no_alpha", "blocked", "enhance_pending_approval"}
)


def evaluate_activation_readiness(
    *,
    provider_ok: bool = False,
    shadow_runtime_ok: bool = False,
    outcome_closure_ok: bool = False,
    learning_driver_ok: bool = False,
    evidence_source: str = "none",
    production_outcomes: int = 0,
    min_outcomes: int = 1,
    human_approved: bool = False,
    approval_source: str = "absent",
    authority_state: str | None = None,
    authority_allowed: bool = False,
    shadow_evidence_present: bool = False,
    shadow_eligible: int = 0,
    shadow_rejected: int = 0,
    integration_mode: str = "audit_only",
    profile_enabled: bool = False,
) -> ActivationReadinessReport:
    """Pure P0-B activation readiness verdict. Never writes; never enables.

    Reuses ``evaluate_runtime_enablement_readiness`` for the technical /
    outcome-evidence / operational layers and adds the authority-loop
    verification: a traceable ALPHA_AUTHORITY verdict (not BLOCKED /
    PENDING / NO_ALPHA), persisted human approval with a known source, and
    recorded shadow runtime evidence (eligible/rejected). Every missing or
    degraded input fails closed.
    """
    reasons: list[str] = []

    core = evaluate_runtime_enablement_readiness(
        provider_ok=provider_ok,
        shadow_runtime_ok=shadow_runtime_ok,
        outcome_closure_ok=outcome_closure_ok,
        learning_driver_ok=learning_driver_ok,
        evidence_source=evidence_source,
        production_outcomes=production_outcomes,
        min_outcomes=min_outcomes,
        human_approved=human_approved,
        profile_enabled=profile_enabled,
        integration_mode=integration_mode,
    )
    reasons.extend(core.reasons)

    authority_ok = (
        authority_state is not None
        and authority_state not in _BLOCKING_AUTHORITY_STATES
    )
    if not authority_ok:
        reasons.append(
            "authority verdict missing or blocking "
            "(no_alpha/blocked/pending_approval; fail-closed)"
        )
    if approval_source not in ("persisted_registry", "explicit_override"):
        reasons.append("approval source unknown (fail-closed)")
    if not human_approved:
        reasons.append("human approval missing (fail-closed)")
    if not shadow_evidence_present:
        reasons.append("shadow runtime evidence missing (fail-closed)")
    if integration_mode == "off":
        reasons.append("integration mode off (fail-closed)")

    authority_loop_ok = all(
        (
            authority_ok,
            approval_source in ("persisted_registry", "explicit_override"),
            human_approved,
            shadow_evidence_present,
            integration_mode != "off",
        )
    )
    if not authority_loop_ok:
        reasons.append("P0-B AUTHORITY LOOP NOT VERIFIED (see reasons above)")

    operational = core.operationally_ready and authority_loop_ok
    if not operational:
        reasons.append("ACTIVATION BLOCKED (see reasons above)")

    return ActivationReadinessReport(
        technically_ready=core.technically_ready,
        evidence_ready=core.evidence_ready,
        authority_loop_ok=authority_loop_ok,
        operationally_ready=operational,
        activation_ready=operational,
        decision_authority_enabled=False,
        profile_enabled=profile_enabled,
        integration_mode=integration_mode,
        human_approved=human_approved,
        approval_source=approval_source,
        authority_state=authority_state,
        authority_allowed=authority_allowed,
        shadow_evidence_present=shadow_evidence_present,
        shadow_eligible=shadow_eligible,
        shadow_rejected=shadow_rejected,
        production_outcomes=production_outcomes,
        reasons=tuple(reasons),
    )
