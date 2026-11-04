"""CertifiedCandidateFactory (DEC-CERTAUTH-2026-09-16).

The ONLY sanctioned constructor of CERTIFIED ``FirstOrderCandidate`` objects.

Design boundaries (Human Gate):

* immutable replacement: a NEW candidate object is produced; an existing
  uncertified candidate is never mutated into a certified one
* the certification identity comes exclusively from a verified
  ``CertificationDecision`` (refs + fingerprints), never from
  ``AlphaEvidence.certified``
* object-level provenance is re-checked here against the package and the
  decision before construction; the runtime trust root remains the
  CertificationProvenanceVerifier (called again by trade_service/resolver)
* liquidity/venue/risk/safety/HITL flags are caller-supplied inputs from
  their own authorities and default to False (fail-closed)
"""

from __future__ import annotations

from typing import Any

from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence


def certified_candidate_from_decision(
    *,
    package: EvidencePackage,
    decision: CertificationDecision,
    evidence: AlphaEvidence,
    symbol: str,
    direction: str | None = None,
    horizon: int | None = None,
    liquidity_available: bool = False,
    venue_feasible: bool = False,
    risk_approved: bool = False,
    safety_approved: bool = False,
    hitl_ready: bool = False,
    economic_qualified_fingerprint: str = "",
    execution_feasibility_fingerprint: str = "",
) -> FirstOrderCandidate | None:
    """Build a CERTIFIED candidate; ``None`` on any fail-closed violation."""
    if decision.decision != "CERTIFIED":
        return None
    if not evidence.evidence_gate_passed:
        return None
    if package.evidence_fingerprint != decision.evidence_fingerprint:
        return None

    # evidence <-> package binding (mechanical consistency)
    trace_id = (evidence.evidence_fingerprints or {}).get("validation_trace_id", "")
    if not trace_id or trace_id not in package.alpha_validation_trace_ids:
        return None
    if int(evidence.sample_count) != int(package.sample_count):
        return None
    if abs(float(evidence.net_edge_bps) - float(package.net_edge_bps)) > 1e-9:
        return None
    if abs(float(evidence.ci_low) - float(package.net_ci_low_bps)) > 1e-9:
        return None

    return FirstOrderCandidate(
        symbol=symbol,
        horizon=int(horizon if horizon is not None else package.horizon),
        direction=direction,
        candidate_id=decision.candidate_id,
        strategy_id=package.hypothesis_id,
        model_id="",
        gross_edge_bps=float(evidence.gross_edge_bps),
        tca_bps=float(evidence.tca_bps),
        net_edge_bps=float(evidence.net_edge_bps),
        ci_low_bps=float(evidence.ci_low),
        ci_high_bps=float(evidence.ci_high),
        certified=True,
        evidence_fingerprint=decision.evidence_fingerprint,
        certification_decision_ref=decision.decision_id,
        certification_decision_fingerprint=decision.decision_fingerprint,
        certification_rules_version=str(decision.certification_rules_version or ""),
        economic_qualified_fingerprint=economic_qualified_fingerprint,
        execution_feasibility_fingerprint=execution_feasibility_fingerprint,
        liquidity_available=liquidity_available,
        venue_feasible=venue_feasible,
        risk_approved=risk_approved,
        safety_approved=safety_approved,
        hitl_ready=hitl_ready,
        evidence_gate_passed=True,
    )
