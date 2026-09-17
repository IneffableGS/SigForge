"""EvidencePackage producer (DEC-CERTAUTH-2026-09-16, Phase 3).

Research/evidence-plane assembly only: builds the canonical sealed
EvidencePackage from runtime measured evidence and research-plane artifacts.
This module never certifies, never authorizes and never touches execution.
"""

from __future__ import annotations

from typing import Any

from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence


def build_evidence_package_from_alpha_evidence(
    *,
    evidence: AlphaEvidence,
    research_run_id: str,
    candidate_id: str,
    hypothesis_id: str,
    dataset_fingerprint: str,
    horizon: int = 0,
    research_unit_id: str = "",
    preregistration_lock_sha256: str = "",
    window_returns_source: str = "",
    qualification_result_ref: str = "",
    evaluation_contract_ref: str = "",
    claim_verdict_ref: str = "",
    producer_identity: str = "sigforge-certification-pipeline-v1",
    produced_at_utc: str = "",
    qualification_criteria_claims: dict[str, str] | None = None,
) -> EvidencePackage | None:
    """Assemble the canonical package; ``None`` on any fail-closed input.

    The producer cannot fabricate certification semantics: the
    qualification-backed criteria claims it passes are subject to the
    authority's NOT_RUN enforcement, and integrity criteria are mechanically
    derived inside the package model.
    """
    if evidence is None:
        return None
    if not evidence.evidence_gate_passed:
        return None
    trace_id = (evidence.evidence_fingerprints or {}).get("validation_trace_id", "")
    if not trace_id:
        return None
    try:
        return EvidencePackage(
            research_run_id=research_run_id,
            hypothesis_id=hypothesis_id,
            candidate_id=candidate_id,
            research_unit_id=research_unit_id,
            preregistration_lock_sha256=preregistration_lock_sha256,
            measurement_source="measured",
            window_returns_source=window_returns_source,
            alpha_validation_trace_ids=(trace_id,),
            dataset_fingerprint=dataset_fingerprint,
            evidence_gate_passed=True,
            sample_count=int(evidence.sample_count),
            net_edge_bps=float(evidence.net_edge_bps),
            net_ci_low_bps=float(evidence.ci_low),
            horizon=int(horizon),
            qualification_result_ref=qualification_result_ref,
            evaluation_contract_ref=evaluation_contract_ref,
            claim_verdict_ref=claim_verdict_ref,
            qualification_criteria_claims=dict(qualification_criteria_claims or {}),
            producer_identity=producer_identity,
            produced_at_utc=produced_at_utc,
        )
    except Exception:
        # fail-closed: any malformed input produces no package
        return None
