"""Research Eligibility + ResearchDataAdmission (C-L1-04 / C-L1-10, HG-L1-1).

``Eligibility = Dataset Truth x Research Requirement``. There is no global
dataset allow/deny rule, and ``CONDITIONALLY_ELIGIBLE`` always carries the
constraints the consumer must honour.

Research-unit layer receives exactly one admission object; it never re-derives seal state,
provider, clock semantics, gaps, normalization or replay eligibility itself.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_identifier_tuple,
    canonical_timestamp,
    coerce,
)
from sigforge.contracts.dataset_truth import DatasetTruth

ADMISSION_KIND = "l1_research_data_admission"
ADMISSION_VERSION = "l1-research-data-admission-v1"


class EligibilityStatus(StrEnum):
    ELIGIBLE = "ELIGIBLE"
    CONDITIONALLY_ELIGIBLE = "CONDITIONALLY_ELIGIBLE"
    INELIGIBLE = "INELIGIBLE"


class EligibilityVerdict(BaseModel):
    """Outcome of one evaluation; fails closed by construction."""

    model_config = ConfigDict(frozen=True)

    dataset_ref: str
    requirement_id: str
    status: EligibilityStatus
    reasons: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()

    @field_validator("dataset_ref", "requirement_id", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="eligibility.id")

    @field_validator("reasons", "constraints", mode="before")
    @classmethod
    def _tuples(cls, value: Any) -> tuple[str, ...]:
        if value in (None, (), []):
            return ()
        return coerce(
            lambda v, field="": canonical_identifier_tuple(
                v, field=field, allow_empty=True
            ),
            value,
            field="eligibility_tuples",
        )

    @model_validator(mode="after")
    def _status_consistency(self) -> "EligibilityVerdict":
        if self.status is EligibilityStatus.INELIGIBLE and not self.reasons:
            raise ValueError("INELIGIBLE requires at least one reason")
        if self.status is EligibilityStatus.ELIGIBLE:
            if self.reasons or self.constraints:
                raise ValueError("ELIGIBLE carries neither reasons nor constraints")
        if (
            self.status is EligibilityStatus.CONDITIONALLY_ELIGIBLE
            and not self.constraints
        ):
            raise ValueError("CONDITIONALLY_ELIGIBLE requires constraints")
        return self

    @property
    def admitted(self) -> bool:
        return self.status is not EligibilityStatus.INELIGIBLE

    def to_payload(self) -> dict[str, Any]:
        payload = self.model_dump(mode="json")
        payload["status"] = str(self.status)
        payload["reasons"] = list(self.reasons)
        payload["constraints"] = list(self.constraints)
        payload["admitted"] = self.admitted
        return payload


class ResearchDataAdmission(BaseModel):
    """The single object data layer hands to research-unit layer (C-L1-10)."""

    model_config = ConfigDict(frozen=True)

    kind: str = ADMISSION_KIND
    version: str = ADMISSION_VERSION
    dataset_ref: str
    requirement_id: str
    verdict: EligibilityVerdict
    dataset_truth: DatasetTruth
    replay_manifest_ref: str | None = None
    evidence_refs: tuple[str, ...] = ()
    produced_at_utc: str
    producer_identity: str

    @field_validator("dataset_ref", "requirement_id", "producer_identity", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="admission.id")

    @field_validator("produced_at_utc", mode="before")
    @classmethod
    def _produced(cls, value: Any) -> str:
        return coerce(canonical_timestamp, value, field="produced_at_utc")

    @field_validator("replay_manifest_ref", mode="before")
    @classmethod
    def _replay(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        return coerce(canonical_identifier, value, field="replay_manifest_ref")

    @field_validator("evidence_refs", mode="before")
    @classmethod
    def _refs(cls, value: Any) -> tuple[str, ...]:
        if value in (None, (), []):
            return ()
        return coerce(
            lambda v, field="": canonical_identifier_tuple(
                v, field=field, allow_empty=True
            ),
            value,
            field="admission_evidence_refs",
        )

    @model_validator(mode="after")
    def _verdict_matches_subjects(self) -> "ResearchDataAdmission":
        if self.verdict.dataset_ref != self.dataset_ref:
            raise ValueError("admission dataset_ref must match the verdict")
        if self.verdict.requirement_id != self.requirement_id:
            raise ValueError("admission requirement_id must match the verdict")
        if self.dataset_truth.dataset_ref != self.dataset_ref:
            raise ValueError("admission dataset_ref must match the dataset truth")
        return self

    @property
    def admitted(self) -> bool:
        return self.verdict.admitted

    def to_payload(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "version": self.version,
            "dataset_ref": self.dataset_ref,
            "requirement_id": self.requirement_id,
            "admitted": self.admitted,
            "verdict": self.verdict.to_payload(),
            "dataset_truth": self.dataset_truth.artifact_payload(),
            "replay_manifest_ref": self.replay_manifest_ref,
            "evidence_refs": list(self.evidence_refs),
            "produced_at_utc": self.produced_at_utc,
            "producer_identity": self.producer_identity,
        }


__all__ = [
    "ADMISSION_KIND",
    "ADMISSION_VERSION",
    "EligibilityStatus",
    "EligibilityVerdict",
    "ResearchDataAdmission",
]
