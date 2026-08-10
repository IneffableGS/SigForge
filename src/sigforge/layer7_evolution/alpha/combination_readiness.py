"""Wave M Phase 5 - Production Alpha Combination Readiness Gate.

Read-only layered readiness reusing the Wave K pattern:
  TECHNICAL  - P1 combination core, P2 decision context, P3 weight wiring,
               P4 comparison all complete
  EVIDENCE   - real, verifiable, auditable multi-alpha evidence (never
               combined_score / factor / IC / confidence / win rate as edge)
  OPERATIONAL- evidence + human approval + explicit enhance
  PRODUCTION ENABLEMENT - fail-closed; never auto-enables / promotes / goes
               live / changes integration_mode; no expected_edge_bps source.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CombinationReadinessReport:
    technically_ready: bool
    evidence_ready: bool
    operationally_ready: bool
    production_enablement_ready: bool
    combination_evidence: dict[str, Any]
    evidence_source: str
    multi_alpha_count: int
    human_approved: bool
    integration_mode: str
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        # Deliberately no expected_edge_bps / edge fields.
        return {
            "technically_ready": self.technically_ready,
            "evidence_ready": self.evidence_ready,
            "operationally_ready": self.operationally_ready,
            "production_enablement_ready": self.production_enablement_ready,
            "combination_evidence": dict(self.combination_evidence),
            "evidence_source": self.evidence_source,
            "multi_alpha_count": self.multi_alpha_count,
            "human_approved": self.human_approved,
            "integration_mode": self.integration_mode,
            "reasons": list(self.reasons),
        }


def evaluate_combination_readiness(
    *,
    combination_core_ok: bool = False,
    decision_context_ok: bool = False,
    weight_wiring_ok: bool = False,
    comparison_ok: bool = False,
    evidence_present: bool = False,
    evidence_source: str = "none",
    multi_alpha_count: int = 0,
    min_evidence_alphas: int = 2,
    human_approved: bool = False,
    integration_mode: str = "audit_only",
) -> CombinationReadinessReport:
    """Pure readiness verdict. Never writes; never auto-enables anything."""
    reasons: list[str] = []

    technically = all(
        (
            combination_core_ok,
            decision_context_ok,
            weight_wiring_ok,
            comparison_ok,
        )
    )
    if not technically:
        reasons.append(
            "technical readiness incomplete (P1 combination / P2 context / "
            "P3 weight wiring / P4 comparison)"
        )

    evidence_ok = (
        technically
        and evidence_present
        and evidence_source == "real_validated"
        and multi_alpha_count >= min_evidence_alphas
    )
    if not evidence_present:
        reasons.append(
            "no real multi-alpha combination evidence (fail-closed; "
            "combined_score/factor score/IC/confidence/win rate are never "
            "expected_edge_bps)"
        )
    elif evidence_source != "real_validated":
        if evidence_source == "test_fixture":
            reasons.append(
                "evidence source test_fixture: test evidence, NOT production "
                "evidence"
            )
        else:
            reasons.append(
                f"evidence source '{evidence_source}' not verifiable as real "
                "validated evidence"
            )
    elif multi_alpha_count < min_evidence_alphas:
        reasons.append(
            f"multi-alpha evidence insufficient: {multi_alpha_count} < "
            f"{min_evidence_alphas} alphas"
        )

    if not human_approved:
        reasons.append(
            "human approval missing (pending approval; never auto-approved)"
        )
    if integration_mode != "enhance":
        reasons.append(
            f"integration_mode {integration_mode}: enhance not enabled"
        )

    operational = evidence_ok and human_approved and integration_mode == "enhance"
    production = operational
    if not production:
        reasons.append("PRODUCTION ENABLEMENT BLOCKED (see reasons above)")

    return CombinationReadinessReport(
        technically_ready=technically,
        evidence_ready=evidence_ok,
        operationally_ready=operational,
        production_enablement_ready=production,
        combination_evidence={
            "evidence_present": evidence_present,
            "multi_alpha_count": multi_alpha_count,
            "min_evidence_alphas": min_evidence_alphas,
            # Never an edge source: combined score is advisory only.
            "edge_source": None,
        },
        evidence_source=evidence_source,
        multi_alpha_count=multi_alpha_count,
        human_approved=human_approved,
        integration_mode=integration_mode,
        reasons=tuple(reasons),
    )
