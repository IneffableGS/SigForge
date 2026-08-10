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
