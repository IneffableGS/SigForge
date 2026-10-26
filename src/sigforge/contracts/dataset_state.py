"""Data-layer dataset state contract (C-L1-02 + Refinement R-12, Human Gate APPROVED).

Three axes, never one mutually exclusive enum:

    lifecycle   ACQUIRED -> NORMALIZED -> VALIDATED -> SEALED   (forward only)
    qualifiers  partial / gapped / unsealed                     (orthogonal)
    integrity   VALID / UNKNOWN / INVALID                       (finding)

``SEALED + GAPPED + INTEGRITY_VALID`` is a legal state. ``SEALED + unsealed`` is
a semantic contradiction. ``PARTIAL`` / ``UNSEALED`` / ``GAPPED`` are NEVER
automatically ``INVALID`` -- HG-L1-2 forbids that collapse; ``INVALID`` requires
a real identity/integrity failure.

Reference-only contract (Q-01): this module defines NO identity namespace and
therefore no new canonicalization authority. It may only reference identities
that already exist.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_identifier_tuple,
    canonical_timestamp,
    coerce,
)

STATE_KIND = "l1_dataset_state"
STATE_VERSION = "l1-dataset-state-v1"


class LifecycleState(StrEnum):
    """Forward-only lifecycle of one dataset artifact."""

    ACQUIRED = "ACQUIRED"
    NORMALIZED = "NORMALIZED"
    VALIDATED = "VALIDATED"
    SEALED = "SEALED"


class IntegrityStatus(StrEnum):
    """Integrity finding; distinct from lifecycle and from the qualifiers."""

    VALID = "VALID"
    UNKNOWN = "UNKNOWN"
    INVALID = "INVALID"


LIFECYCLE_ORDER: tuple[LifecycleState, ...] = (
    LifecycleState.ACQUIRED,
    LifecycleState.NORMALIZED,
    LifecycleState.VALIDATED,
    LifecycleState.SEALED,
)

#: The ONLY reference namespaces a dataset state record may point at. Every key
#: is an EXISTING identity; this contract never mints a new one.
IDENTITY_REF_NAMESPACES: tuple[str, ...] = (
    "dataset_sha256",
    "dataset_identity_fingerprint",
    "dataset_declaration_fingerprint",
    "measurement_dataset_identity",
    "manifest_id",
)

#: Reason codes that may justify an INVALID finding. Nothing else may.
INTEGRITY_REASON_CODES: tuple[str, ...] = (
    "IDENTITY_NOT_RECOMPUTABLE",
    "MANIFEST_FINGERPRINT_MISMATCH",
    "UNDERLYING_BYTE_MISMATCH",
    "ARTIFACT_UNREADABLE",
)

REASON_PARTIAL_SYMBOLS_MISSING = "PARTIAL_SYMBOLS_MISSING"
REASON_UNSEALED_NO_MANIFEST = "UNSEALED_NO_MANIFEST"
REASON_GAP_ABOVE_REQUIREMENT = "GAP_ABOVE_REQUIREMENT"


class DatasetStateError(RuntimeError):
    """Fail-closed dataset state error."""


class DatasetQualifiers(BaseModel):
    """Orthogonal degradations; none of them implies INVALID."""

    model_config = ConfigDict(frozen=True)

    partial: bool = False
    gapped: bool = False
    unsealed: bool = False

    def as_payload(self) -> dict[str, bool]:
        return {
            "partial": bool(self.partial),
            "gapped": bool(self.gapped),
            "unsealed": bool(self.unsealed),
        }


class DatasetStateRecord(BaseModel):
    """One append-only observation of a dataset's state (never an identity)."""

    model_config = ConfigDict(frozen=True)

    kind: Literal["l1_dataset_state"] = STATE_KIND
    version: str = STATE_VERSION
    dataset_ref: str
    lifecycle: LifecycleState
    qualifiers: DatasetQualifiers = DatasetQualifiers()
    integrity: IntegrityStatus = IntegrityStatus.UNKNOWN
    reasons: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    identity_refs: dict[str, str] = {}
    observed_at_utc: str
    producer_identity: str

    @field_validator("dataset_ref", "producer_identity", mode="before")
    @classmethod
    def _identifiers(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="l1_dataset_state")

    @field_validator("version", mode="before")
    @classmethod
    def _version(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="version")

    @field_validator("observed_at_utc", mode="before")
    @classmethod
    def _observed(cls, value: Any) -> str:
        return coerce(canonical_timestamp, value, field="observed_at_utc")

    @field_validator("reasons", "evidence_refs", mode="before")
    @classmethod
    def _tuples(cls, value: Any) -> tuple[str, ...]:
        if value in (None, (), []):
            return ()
        return coerce(
            lambda v, field="": canonical_identifier_tuple(
                v, field=field, allow_empty=True
            ),
            value,
            field="l1_dataset_state_tuples",
        )

    @field_validator("identity_refs", mode="before")
    @classmethod
    def _identity_refs(cls, value: Any) -> dict[str, str]:
        if value in (None, {}):
            return {}
        if not isinstance(value, dict):
            raise ValueError("identity_refs must be a mapping")
        out: dict[str, str] = {}
        for key, ref in value.items():
            name = canonical_identifier(str(key), field="identity_refs.key")
            if name not in IDENTITY_REF_NAMESPACES:
                raise ValueError(
                    f"identity_refs key {name!r} is not an existing identity "
                    "namespace (this contract mints no new identity)"
                )
            out[name] = canonical_identifier(str(ref), field=f"identity_refs.{name}")
        return out

    @model_validator(mode="after")
    def _seal_consistency(self) -> "DatasetStateRecord":
        """SEALED + unsealed is a contradiction; the inverse is too."""
        if self.lifecycle is LifecycleState.SEALED and self.qualifiers.unsealed:
            raise ValueError("SEALED dataset cannot carry the unsealed qualifier")
        if self.lifecycle is not LifecycleState.SEALED and not self.qualifiers.unsealed:
            raise ValueError("a non-SEALED dataset must carry the unsealed qualifier")
        return self

    @model_validator(mode="after")
    def _integrity_requires_failure(self) -> "DatasetStateRecord":
        """INVALID only ever follows a real identity/integrity failure."""
        if self.integrity is IntegrityStatus.INVALID:
            if not any(code in self.reasons for code in INTEGRITY_REASON_CODES):
                raise ValueError(
                    "INVALID requires an integrity reason code from "
                    f"{list(INTEGRITY_REASON_CODES)}"
                )
        return self

    @property
    def is_sealed(self) -> bool:
        return self.lifecycle is LifecycleState.SEALED

    @property
    def degradations(self) -> tuple[str, ...]:
        """Qualifiers that a Research Requirement must decide about."""
        return tuple(
            name
            for name, flag in (
                ("partial", self.qualifiers.partial),
                ("gapped", self.qualifiers.gapped),
                ("unsealed", self.qualifiers.unsealed),
            )
            if flag
        )

    def artifact_payload(self) -> dict[str, Any]:
        payload = self.model_dump(mode="json")
        payload["lifecycle"] = str(self.lifecycle)
        payload["integrity"] = str(self.integrity)
        return payload


def lifecycle_rank(state: LifecycleState) -> int:
    """Rank for forward-only comparison (a lower rank may never overwrite a higher)."""
    return LIFECYCLE_ORDER.index(state)


__all__ = [
    "DatasetQualifiers",
    "DatasetStateError",
    "DatasetStateRecord",
    "IDENTITY_REF_NAMESPACES",
    "INTEGRITY_REASON_CODES",
    "IntegrityStatus",
    "LIFECYCLE_ORDER",
    "LifecycleState",
    "REASON_GAP_ABOVE_REQUIREMENT",
    "REASON_PARTIAL_SYMBOLS_MISSING",
    "REASON_UNSEALED_NO_MANIFEST",
    "STATE_KIND",
    "STATE_VERSION",
    "lifecycle_rank",
]
