"""HG-13 HypothesisIdentity + HypothesisMappingRegistry contract (A7 / section 13).

The research → production hypothesis mapping must be explicit, verifiable and
fingerprint-bound. A caller may never supply ``production_hypothesis_id`` and
be trusted: the mapping is re-read from the registry and its fingerprint is
recomputed by the verifier.

A mapping mismatch means the run produces no canonical sequence (FAIL).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    coerce,
    fingerprint,
    is_hex64,
)

FINGERPRINT_TARGET: Literal["hypothesis_mapping_record_v1"] = "hypothesis_mapping_record_v1"
HYPOTHESIS_IDENTITY_VERSION = "hypothesis-identity-v1"
MAPPING_STATUSES = ("ACTIVE", "SUPERSEDED", "REVOKED")


class HypothesisMappingRecord(BaseModel):
    """One registered research→production hypothesis mapping (append-only)."""

    model_config = ConfigDict(frozen=True)

    research_unit_ref: str
    lock_sha256: str
    research_hypothesis_ref: str
    production_hypothesis_id: str
    effective_version: str
    status: Literal["ACTIVE", "SUPERSEDED", "REVOKED"] = "ACTIVE"
    created_by: str = ""
    created_at_utc: str = ""

    @field_validator(
        "research_unit_ref",
        "research_hypothesis_ref",
        "production_hypothesis_id",
        "effective_version",
        mode="before",
    )
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="hypothesis_mapping")

    @field_validator("lock_sha256", mode="before")
    @classmethod
    def _lock(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("lock_sha256 must be 64-char lowercase hex")
        return value

    @field_validator("status", mode="before")
    @classmethod
    def _status(cls, value: Any) -> str:
        text = str(getattr(value, "value", value))
        if text not in MAPPING_STATUSES:
            raise ValueError(f"status must be one of {MAPPING_STATUSES}")
        return text

    @field_validator("created_at_utc", mode="before")
    @classmethod
    def _created(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_timestamp, value, field="created_at_utc")

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "research_unit_ref": self.research_unit_ref,
            "lock_sha256": self.lock_sha256,
            "research_hypothesis_ref": self.research_hypothesis_ref,
            "production_hypothesis_id": self.production_hypothesis_id,
            "effective_version": self.effective_version,
            "status": self.status,
        }

    @property
    def record_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    @property
    def mapping_fingerprint(self) -> str:
        """The mapping fingerprint bound into ``economic_sample_id``."""
        return fingerprint(
            {
                "version": HYPOTHESIS_IDENTITY_VERSION,
                "research_unit_ref": self.research_unit_ref,
                "lock_sha256": self.lock_sha256,
                "research_hypothesis_ref": self.research_hypothesis_ref,
                "production_hypothesis_id": self.production_hypothesis_id,
            }
        )


class HypothesisIdentity(BaseModel):
    """Research declaration → validated production hypothesis identity."""

    model_config = ConfigDict(frozen=True)

    research_unit_ref: str
    lock_sha256: str
    research_hypothesis_ref: str
    production_hypothesis_id: str

    @field_validator(
        "research_unit_ref", "research_hypothesis_ref", "production_hypothesis_id",
        mode="before",
    )
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="hypothesis_identity")

    @field_validator("lock_sha256", mode="before")
    @classmethod
    def _lock(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("lock_sha256 must be 64-char lowercase hex")
        return value

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "version": HYPOTHESIS_IDENTITY_VERSION,
            "research_unit_ref": self.research_unit_ref,
            "lock_sha256": self.lock_sha256,
            "research_hypothesis_ref": self.research_hypothesis_ref,
            "production_hypothesis_id": self.production_hypothesis_id,
        }

    @property
    def mapping_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    @classmethod
    def from_record(cls, record: HypothesisMappingRecord) -> "HypothesisIdentity":
        """Only a registered mapping may produce an identity (no caller strings)."""
        return cls(
            research_unit_ref=record.research_unit_ref,
            lock_sha256=record.lock_sha256,
            research_hypothesis_ref=record.research_hypothesis_ref,
            production_hypothesis_id=record.production_hypothesis_id,
        )


def validate_hypothesis_mapping(
    identity: HypothesisIdentity,
    records: tuple[HypothesisMappingRecord, ...] | list[HypothesisMappingRecord],
) -> tuple[bool, tuple[str, ...]]:
    """Re-read the registry and recompute the mapping fingerprint (fail-closed)."""
    matches = [
        record
        for record in records or ()
        if record.research_unit_ref == identity.research_unit_ref
        and record.research_hypothesis_ref == identity.research_hypothesis_ref
        and record.lock_sha256 == identity.lock_sha256
    ]
    if not matches:
        return False, ("HYPOTHESIS_MAPPING_MISSING",)
    reasons: list[str] = []
    active = [record for record in matches if record.status == "ACTIVE"]
    if not active:
        reasons.append("HYPOTHESIS_MAPPING_NOT_ACTIVE")
    if not any(
        record.production_hypothesis_id == identity.production_hypothesis_id
        for record in matches
    ):
        reasons.append("HYPOTHESIS_MAPPING_MISMATCH")
    if not any(
        record.mapping_fingerprint == identity.mapping_fingerprint for record in matches
    ):
        reasons.append("HYPOTHESIS_MAPPING_FINGERPRINT_MISMATCH")
    return (not reasons), tuple(reasons)
