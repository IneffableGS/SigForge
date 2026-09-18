"""Canonical certification provenance verifier (DEC-CERTAUTH-2026-09-16).

This is the SINGLE provenance/security trust root for certified candidates.
It is NOT a certification authority: it never decides whether a strategy
deserves certification, never creates or modifies CertificationDecision
artifacts, and never promotes candidates.

It can only prove, fail-closed:

    candidate
      -> decision reference present
      -> canonical CertificationDecision artifact exists (DecisionStore)
      -> artifact schema-valid (canonical contract only)
      -> artifact integrity (decision_fingerprint recomputed from fields)
      -> reference match      (candidate.ref == decision.decision_id)
      -> fingerprint match    (candidate.fp == decision.decision_fingerprint)
      -> evidence provenance match (candidate.evidence_fingerprint
                                    == decision.evidence_fingerprint)
      -> decision == CERTIFIED

Any missing/unknown/ambiguous/mismatching input fails closed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from sigforge.application.decision_store import DecisionStore, DecisionStoreError
from sigforge.contracts.first_order_candidate import FirstOrderCandidate


@dataclass(frozen=True)
class ProvenanceVerdict:
    ok: bool
    reasons: tuple[str, ...] = field(default=())
    decision_id: str = ""


def _recompute_decision_fingerprint(decision: Any) -> str:
    """Byte-exact replication of the authority fingerprint formula."""
    import hashlib

    canonical = json.dumps(decision.criteria_results, sort_keys=True, separators=(",", ":"))
    payload = f"{decision.decision_id}|{decision.decision}|{canonical}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_certification_provenance(
    candidate: FirstOrderCandidate | None,
    store: DecisionStore | None = None,
) -> ProvenanceVerdict:
    """Single canonical provenance verification rule (fail-closed)."""
    reasons: list[str] = []
    if candidate is None:
        return ProvenanceVerdict(ok=False, reasons=("CANDIDATE_MISSING",))

    ref = candidate.certification_decision_ref or ""
    fingerprint = candidate.certification_decision_fingerprint or ""
    if not ref:
        reasons.append("DECISION_REF_MISSING")
    if len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint):
        reasons.append("DECISION_FINGERPRINT_MALFORMED")

    if not reasons:
        active_store = store if store is not None else DecisionStore.default()
        try:
            decision = active_store.find_by_ref(ref)
        except DecisionStoreError as exc:
            reasons.append(str(exc))
        else:
            recomputed = _recompute_decision_fingerprint(decision)
            if recomputed != decision.decision_fingerprint:
                reasons.append("DECISION_ARTIFACT_TAMPERED")
            if candidate.certification_decision_fingerprint != decision.decision_fingerprint:
                reasons.append("DECISION_FINGERPRINT_MISMATCH")
            if (candidate.evidence_fingerprint or "") != decision.evidence_fingerprint:
                reasons.append("EVIDENCE_PROVENANCE_MISMATCH")
            # GAP-B (Production Governance Hardening): the candidate binding
            # must carry BOTH certification identities — the certification
            # candidate id AND the strategy/hypothesis identity. Either
            # missing or mismatching fails closed.
            if not candidate.candidate_id:
                reasons.append("CANDIDATE_ID_MISSING")
            elif candidate.candidate_id != decision.candidate_id:
                reasons.append("CANDIDATE_IDENTITY_MISMATCH")
            if (candidate.strategy_id or "") != decision.hypothesis_id:
                reasons.append("STRATEGY_IDENTITY_MISMATCH")
            if decision.decision != "CERTIFIED":
                reasons.append(f"DECISION_NOT_CERTIFIED:{decision.decision}")
            if not candidate.certified:
                reasons.append("CANDIDATE_NOT_MARKED_CERTIFIED")
            return ProvenanceVerdict(
                ok=not reasons,
                reasons=tuple(reasons),
                decision_id=decision.decision_id,
            )

    return ProvenanceVerdict(ok=False, reasons=tuple(reasons))
