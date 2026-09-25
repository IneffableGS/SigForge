"""Canonical Candidate formation from verified persisted QualificationResult."""

from __future__ import annotations

from typing import Any

from sigforge.application.qualification_result_verifier import (
    verify_qualification_result,
)
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition


class CandidateFormationError(RuntimeError):
    """Candidate formation failure; no Candidate is emitted."""


def form_candidate(
    qualification_result: QualificationResult | None,
    *,
    evidence_identity: EvidenceIdentityV1,
    strategy_definition: CanonicalStrategyDefinition,
    qualification_store: Any | None,
) -> Candidate:
    """Form one immutable Candidate, fail-closed on every provenance mismatch."""
    if qualification_result is None:
        raise CandidateFormationError("QUALIFICATION_RESULT_MISSING")
    if qualification_store is None:
        raise CandidateFormationError("QUALIFICATION_STORE_MISSING")
    try:
        persisted = qualification_store.find_by_id(qualification_result.result_id)
    except Exception as exc:  # noqa: BLE001 - canonical lookup failure
        raise CandidateFormationError("QUALIFICATION_RESULT_UNVERIFIABLE") from exc
    if persisted.model_dump(mode="json") != qualification_result.model_dump(mode="json"):
        raise CandidateFormationError("QUALIFICATION_RESULT_NOT_CANONICAL")
    verdict = verify_qualification_result(qualification_result, qualification_store)
    if not verdict.ok:
        raise CandidateFormationError("QUALIFICATION_RESULT_INVALID:" + ",".join(verdict.reasons))
    if qualification_result.qualification_status != "QUALIFIED":
        raise CandidateFormationError("QUALIFICATION_RESULT_NOT_QUALIFIED")
    if not strategy_definition.source_hypothesis_ref:
        raise CandidateFormationError("STRATEGY_HYPOTHESIS_BINDING_MISSING")
    if strategy_definition.source_hypothesis_ref != qualification_result.hypothesis_ref:
        raise CandidateFormationError("STRATEGY_HYPOTHESIS_MISMATCH")
    if evidence_identity.research_unit_ref != qualification_result.research_unit_ref:
        raise CandidateFormationError("EVIDENCE_RESEARCH_UNIT_MISMATCH")
    if evidence_identity.production_hypothesis_id != qualification_result.hypothesis_ref:
        raise CandidateFormationError("EVIDENCE_HYPOTHESIS_MISMATCH")
    refs = [
        value
        for value in qualification_result.evidence_refs.values()
        if value == evidence_identity.evidence_identity_fingerprint
    ]
    if not refs:
        raise CandidateFormationError("EVIDENCE_IDENTITY_UNBOUND")
    if len(refs) != 1:
        raise CandidateFormationError("EVIDENCE_IDENTITY_AMBIGUOUS")
    return Candidate(
        research_unit_ref=qualification_result.research_unit_ref,
        research_unit_identity_sha256=qualification_result.research_unit_identity_sha256,
        research_unit_lock_sha256=qualification_result.research_unit_lock_sha256,
        hypothesis_ref=qualification_result.hypothesis_ref,
        strategy_identity=strategy_definition.strategy_identity,
        strategy_version=strategy_definition.strategy_version,
        evidence_identity_ref=evidence_identity.identity_id,
        evidence_identity_fingerprint=evidence_identity.evidence_identity_fingerprint,
        economic_unit_version=evidence_identity.economic_unit_version,
        symbol=str(strategy_definition.parameters.get("symbol") or ""),
        horizon=int(strategy_definition.parameters.get("horizon") or evidence_identity.horizon),
    )
