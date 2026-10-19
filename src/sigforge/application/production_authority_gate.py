"""M06 canonical Production Strategy Authority gate (Path B only).

Minimal fail-closed adapter over the existing canonical Path B
(ProductionStrategyAuthority + ProductionStrategyRegistry).

Enforces D1-D5 without modifying M01-M05 semantics:
- subject MUST be canonical Candidate (FirstOrderCandidate rejected)
- triple-PASS truth set: CERTIFIED decision + EconomicQualified PASS + ExecutionFeasible PASS
- certification lineage binding (candidate/decision/evidence/strategy identity)
- human grant minimum (granted_by + validity window)
- lifecycle via evaluate_record_status (ACTIVE only)

Path A (FirstOrderCandidate -> CertifiedStrategyVersion) is LEGACY /
COMPATIBILITY only and can never authorize through this gate.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sigforge.application.production_strategy_authority import (
    ProductionStrategyAuthority,
    ProductionStrategyAuthorityError,
)
from sigforge.application.production_strategy_registry import (
    ProductionStrategyRecord,
    ProductionStrategyRegistry,
)
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition


class ProductionAuthorityGateError(ProductionStrategyAuthorityError):
    """M06 canonical gate rejection (fail-closed)."""


def _require_canonical_subject(candidate: Any) -> Candidate:
    if not isinstance(candidate, Candidate):
        raise ProductionAuthorityGateError("AUTHORITY_SUBJECT_NOT_CANONICAL")
    return candidate


def _require_truth_set(economic_qualified: Any, execution_feasible: Any) -> None:
    eq_verdict = getattr(economic_qualified, "verdict", None)
    if economic_qualified is None or eq_verdict != "PASS":
        raise ProductionAuthorityGateError("AUTHORITY_TRUTH_SET_ECONOMIC_NOT_PASS")
    feas_verdict = getattr(execution_feasible, "verdict", None)
    if execution_feasible is None or feas_verdict != "PASS":
        raise ProductionAuthorityGateError("AUTHORITY_TRUTH_SET_FEASIBILITY_NOT_PASS")


def _require_evidence_lineage(
    candidate: Candidate,
    decision: CertificationDecision,
    bound_evidence_package: Any,
) -> None:
    """Path B evidence lineage (Plan A, 2026-10-12 human authorization).

    The canonical ``Candidate`` carries the *EvidenceIdentity* fingerprint
    while ``CertificationDecision.evidence_fingerprint`` identifies the *sealed
    EvidencePackage*; the two are distinct digests by construction and are
    authoritatively joined by the ``CandidateProvenanceBinding`` /
    ``CanonicalEconomicBinding`` artifacts.  This check therefore verifies the
    binding-based candidate -> package association instead of equating the two
    fingerprints:

    - a missing/non-canonical binding is fail-closed;
    - the sealed package must belong to this candidate;
    - the sealed package fingerprint must equal the certification decision's
      ``evidence_fingerprint``.

    The candidate <-> EvidenceIdentity check remains owned by the canonical
    producer (``produce_canonical_strategy_decision_from_evidence``).
    """
    from sigforge.application.evidence_binding import CanonicalEconomicBinding
    from sigforge.contracts.evidence_package import EvidencePackage

    cand_fp = str(getattr(candidate, "evidence_identity_fingerprint", "") or "")
    dec_fp = str(getattr(decision, "evidence_fingerprint", "") or "")
    if not cand_fp or not dec_fp:
        raise ProductionAuthorityGateError("AUTHORITY_EVIDENCE_LINEAGE_MISSING")
    if bound_evidence_package is None:
        raise ProductionAuthorityGateError("AUTHORITY_EVIDENCE_BINDING_MISSING")
    package = getattr(bound_evidence_package, "package", None)
    binding = getattr(bound_evidence_package, "binding", None)
    if not isinstance(package, EvidencePackage) or not isinstance(
        binding, CanonicalEconomicBinding
    ):
        raise ProductionAuthorityGateError("AUTHORITY_EVIDENCE_BINDING_NON_CANONICAL")
    if getattr(package, "candidate_id", None) != candidate.candidate_id:
        raise ProductionAuthorityGateError("AUTHORITY_EVIDENCE_CANDIDATE_MISMATCH")
    if not tuple(getattr(binding, "validation_trace_ids", ()) or ()):
        raise ProductionAuthorityGateError("AUTHORITY_EVIDENCE_LINEAGE_MISSING")
    if dec_fp != str(getattr(package, "evidence_fingerprint", "")):
        raise ProductionAuthorityGateError("AUTHORITY_EVIDENCE_PACKAGE_MISMATCH")


def _authority_for(registry: Any) -> ProductionStrategyAuthority:
    if isinstance(registry, ProductionStrategyRegistry):
        authority = ProductionStrategyAuthority.__new__(ProductionStrategyAuthority)
        authority.registry = registry
        return authority
    authority = ProductionStrategyAuthority(registry)
    return authority


def grant_canonical_authority(
    *,
    candidate: Any,
    decision: Any,
    strategy_definition: Any,
    economic_qualified: Any,
    execution_feasible: Any,
    granted_by: str,
    effective_from: datetime,
    expires_at: datetime,
    registry: Any,
    bound_evidence_package: Any = None,
) -> ProductionStrategyRecord:
    _require_canonical_subject(candidate)
    if not isinstance(decision, CertificationDecision):
        raise ProductionAuthorityGateError("AUTHORITY_DECISION_NOT_CANONICAL")
    if not isinstance(strategy_definition, CanonicalStrategyDefinition):
        raise ProductionAuthorityGateError("AUTHORITY_STRATEGY_NOT_CANONICAL")
    _require_truth_set(economic_qualified, execution_feasible)
    _require_evidence_lineage(candidate, decision, bound_evidence_package)
    authority = _authority_for(registry)
    return authority.grant(
        candidate=candidate,
        decision=decision,
        strategy_definition=strategy_definition,
        effective_from=effective_from,
        expires_at=expires_at,
        granted_by=granted_by,
    )


def require_active_canonical_authority_for_decision(
    *,
    candidate: Any,
    decision: Any,
    strategy_definition: Any,
    economic_qualified: Any,
    execution_feasible: Any,
    registry: Any,
    now: datetime | None = None,
    bound_evidence_package: Any = None,
) -> ProductionStrategyRecord:
    _require_canonical_subject(candidate)
    if not isinstance(decision, CertificationDecision):
        raise ProductionAuthorityGateError("AUTHORITY_DECISION_NOT_CANONICAL")
    if not isinstance(strategy_definition, CanonicalStrategyDefinition):
        raise ProductionAuthorityGateError("AUTHORITY_STRATEGY_NOT_CANONICAL")
    _require_truth_set(economic_qualified, execution_feasible)
    _require_evidence_lineage(candidate, decision, bound_evidence_package)
    authority = _authority_for(registry)
    return authority.resolve(
        candidate=candidate,
        decision=decision,
        strategy_definition=strategy_definition,
        now=now,
    )
