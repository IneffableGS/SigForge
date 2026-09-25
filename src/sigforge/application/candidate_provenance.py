"""Canonical Candidate -> Qualification -> Evidence -> Certification binding."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.candidate import Candidate
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    coerce,
    fingerprint,
    is_hex64,
)
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition


class CandidateProvenanceBinding(BaseModel):
    """Independent immutable carrier; never part of Candidate identity."""

    model_config = ConfigDict(frozen=True)

    candidate_id: str
    qualification_result_ref: str
    evidence_identity_ref: str
    certification_decision_ref: str
    certification_decision_fingerprint: str
    strategy_identity: str
    strategy_version: str
    binding_fingerprint: str = ""

    @field_validator(
        "candidate_id",
        "qualification_result_ref",
        "evidence_identity_ref",
        "certification_decision_ref",
        "strategy_identity",
        "strategy_version",
        mode="before",
    )
    @classmethod
    def _identifier(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="candidate_provenance")

    @field_validator("certification_decision_fingerprint", mode="before")
    @classmethod
    def _fingerprint(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("certification decision fingerprint must be sha256")
        return value

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": "candidate_provenance_binding_v1",
            "candidate_id": self.candidate_id,
            "qualification_result_ref": self.qualification_result_ref,
            "evidence_identity_ref": self.evidence_identity_ref,
            "certification_decision_ref": self.certification_decision_ref,
            "certification_decision_fingerprint": self.certification_decision_fingerprint,
            "strategy_identity": self.strategy_identity,
            "strategy_version": self.strategy_version,
        }

    @property
    def computed_binding_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    @model_validator(mode="after")
    def _integrity(self) -> "CandidateProvenanceBinding":
        expected = self.computed_binding_fingerprint
        if self.binding_fingerprint and self.binding_fingerprint != expected:
            raise ValueError("binding_fingerprint mismatch")
        object.__setattr__(self, "binding_fingerprint", expected)
        return self

    @classmethod
    def build(
        cls,
        *,
        candidate: Candidate,
        qualification_result: QualificationResult,
        evidence_identity: EvidenceIdentityV1,
        certification_decision: CertificationDecision,
        strategy_definition: CanonicalStrategyDefinition,
    ) -> "CandidateProvenanceBinding":
        if certification_decision.candidate_id != candidate.candidate_id:
            raise ValueError("CANDIDATE_CERTIFICATION_MISMATCH")
        if certification_decision.computed_decision_id != certification_decision.decision_id:
            raise ValueError("CERTIFICATION_DECISION_ID_TAMPERED")
        if (
            certification_decision.computed_decision_fingerprint
            != certification_decision.decision_fingerprint
        ):
            raise ValueError("CERTIFICATION_DECISION_FINGERPRINT_TAMPERED")
        return cls(
            candidate_id=candidate.candidate_id,
            qualification_result_ref=qualification_result.result_id,
            evidence_identity_ref=evidence_identity.identity_id,
            certification_decision_ref=certification_decision.decision_id,
            certification_decision_fingerprint=certification_decision.decision_fingerprint,
            strategy_identity=strategy_definition.strategy_identity,
            strategy_version=strategy_definition.strategy_version,
        )


class CandidateProvenanceBindingStoreError(RuntimeError):
    """Fail-closed binding store error."""


class CandidateProvenanceBindingStore:
    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    def _rows(self) -> list[CandidateProvenanceBinding]:
        if not self._path.is_file():
            return []
        out: list[CandidateProvenanceBinding] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if row.get("kind") != "candidate_provenance_binding":
                    raise ValueError
                out.append(CandidateProvenanceBinding.model_validate(row["binding"]))
            except Exception as exc:  # noqa: BLE001
                raise CandidateProvenanceBindingStoreError(
                    "CANDIDATE_BINDING_STORE_CORRUPT"
                ) from exc
        return out

    def write(self, binding: CandidateProvenanceBinding) -> CandidateProvenanceBinding:
        matches = [item for item in self._rows() if item.binding_fingerprint == binding.binding_fingerprint]
        if matches:
            if len(matches) == 1 and matches[0].canonical_payload() == binding.canonical_payload():
                return matches[0]
            raise CandidateProvenanceBindingStoreError("CANDIDATE_BINDING_COLLISION")
        if any(item.candidate_id == binding.candidate_id for item in self._rows()):
            raise CandidateProvenanceBindingStoreError("CANDIDATE_BINDING_AMBIGUOUS")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "kind": "candidate_provenance_binding",
                        "binding": binding.model_dump(mode="json"),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        return binding

    def find_by_candidate_id(self, candidate_id: str) -> CandidateProvenanceBinding:
        matches = [item for item in self._rows() if item.candidate_id == candidate_id]
        if not matches:
            raise CandidateProvenanceBindingStoreError("CANDIDATE_BINDING_NOT_FOUND")
        if len(matches) != 1:
            raise CandidateProvenanceBindingStoreError("CANDIDATE_BINDING_AMBIGUOUS")
        return matches[0]


@dataclass(frozen=True)
class CandidateProvenanceVerdict:
    ok: bool
    reasons: tuple[str, ...] = ()


def verify_candidate_provenance_binding(
    *,
    candidate: Candidate | None,
    binding: CandidateProvenanceBinding | None,
    qualification_result: QualificationResult | None,
    evidence_identity: EvidenceIdentityV1 | None,
    certification_decision: CertificationDecision | None,
    strategy_definition: CanonicalStrategyDefinition | None,
) -> CandidateProvenanceVerdict:
    reasons: list[str] = []
    if candidate is None:
        reasons.append("CANDIDATE_MISSING")
    if binding is None:
        reasons.append("BINDING_MISSING")
    if qualification_result is None:
        reasons.append("QUALIFICATION_MISSING")
    if evidence_identity is None:
        reasons.append("EVIDENCE_MISSING")
    if certification_decision is None:
        reasons.append("CERTIFICATION_MISSING")
    if strategy_definition is None:
        reasons.append("STRATEGY_DEFINITION_MISSING")
    if reasons:
        return CandidateProvenanceVerdict(False, tuple(reasons))
    assert candidate is not None
    assert binding is not None
    assert qualification_result is not None
    assert evidence_identity is not None
    assert certification_decision is not None
    assert strategy_definition is not None
    if binding.binding_fingerprint != binding.computed_binding_fingerprint:
        reasons.append("BINDING_TAMPERED")
    if binding.candidate_id != candidate.candidate_id:
        reasons.append("BINDING_CANDIDATE_MISMATCH")
    if certification_decision.candidate_id != binding.candidate_id:
        reasons.append("CERTIFICATION_CANDIDATE_MISMATCH")
    if certification_decision.decision_id != binding.certification_decision_ref:
        reasons.append("CERTIFICATION_REF_MISMATCH")
    if (
        certification_decision.decision_fingerprint
        != binding.certification_decision_fingerprint
    ):
        reasons.append("CERTIFICATION_FINGERPRINT_MISMATCH")
    if certification_decision.computed_decision_id != certification_decision.decision_id:
        reasons.append("CERTIFICATION_ID_TAMPERED")
    if (
        certification_decision.computed_decision_fingerprint
        != certification_decision.decision_fingerprint
    ):
        reasons.append("CERTIFICATION_FINGERPRINT_TAMPERED")
    if qualification_result.result_id != binding.qualification_result_ref:
        reasons.append("QUALIFICATION_REF_MISMATCH")
    if qualification_result.research_unit_ref != candidate.research_unit_ref:
        reasons.append("QUALIFICATION_RESEARCH_UNIT_MISMATCH")
    if (
        qualification_result.research_unit_identity_sha256
        != candidate.research_unit_identity_sha256
    ):
        reasons.append("QUALIFICATION_RESEARCH_IDENTITY_MISMATCH")
    if (
        qualification_result.research_unit_lock_sha256
        != candidate.research_unit_lock_sha256
    ):
        reasons.append("QUALIFICATION_RESEARCH_LOCK_MISMATCH")
    if qualification_result.hypothesis_ref != candidate.hypothesis_ref:
        reasons.append("QUALIFICATION_HYPOTHESIS_MISMATCH")
    if not any(
        value == evidence_identity.evidence_identity_fingerprint
        for value in qualification_result.evidence_refs.values()
    ):
        reasons.append("QUALIFICATION_EVIDENCE_MISMATCH")
    if evidence_identity.identity_id != binding.evidence_identity_ref:
        reasons.append("EVIDENCE_REF_MISMATCH")
    if evidence_identity.research_unit_ref != candidate.research_unit_ref:
        reasons.append("EVIDENCE_RESEARCH_UNIT_MISMATCH")
    if evidence_identity.production_hypothesis_id != candidate.hypothesis_ref:
        reasons.append("EVIDENCE_HYPOTHESIS_MISMATCH")
    if evidence_identity.lock_sha256 != candidate.research_unit_lock_sha256:
        reasons.append("EVIDENCE_RESEARCH_LOCK_MISMATCH")
    if candidate.strategy_identity != strategy_definition.strategy_identity:
        reasons.append("STRATEGY_IDENTITY_MISMATCH")
    if candidate.strategy_version != strategy_definition.strategy_version:
        reasons.append("STRATEGY_VERSION_MISMATCH")
    if binding.strategy_identity != strategy_definition.strategy_identity:
        reasons.append("BINDING_STRATEGY_IDENTITY_MISMATCH")
    if binding.strategy_version != strategy_definition.strategy_version:
        reasons.append("BINDING_STRATEGY_VERSION_MISMATCH")
    forbidden = {
        "candidate_id",
        "qualification_result_ref",
        "certification_ref",
        "authority_id",
        "strategy_decision_id",
        "trade_intent_id",
    }
    if forbidden.intersection(evidence_identity.canonical_payload()):
        reasons.append("EVIDENCE_IDENTITY_NOT_CANDIDATE_FREE")
    return CandidateProvenanceVerdict(not reasons, tuple(reasons))
