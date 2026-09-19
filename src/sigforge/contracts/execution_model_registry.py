"""HG-13 ExecutionModelRegistry contract (Human Gate A5 / section 14).

This module defines the **registry contract only**. It deliberately does NOT
define any production execution semantics (VWAP / close / mid / BBO / slippage
/ fee models): those belong to HG-01 / HG-11 and must not be invented here.

A ``HISTORICAL_OOS_RECONSTRUCTED`` execution event may only be built from an
ACTIVE, fingerprint-verified model record. Anything else → FAIL (the run
produces no canonical sequence), never a silent substitute.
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

FINGERPRINT_TARGET: Literal["execution_model_record_v1"] = "execution_model_record_v1"
EXECUTION_MODEL_STATUSES = ("ACTIVE", "SUPERSEDED", "REVOKED")


class ExecutionModelRef(BaseModel):
    """A pointer to one registered execution model version."""

    model_config = ConfigDict(frozen=True)

    model_id: str
    version: str
    parameter_fingerprint: str
    implementation_fingerprint: str

    @field_validator("model_id", "version", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="execution_model_ref")

    @field_validator("parameter_fingerprint", "implementation_fingerprint", mode="before")
    @classmethod
    def _hex(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("execution model fingerprints must be 64-char lowercase hex")
        return value

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "version": self.version,
            "parameter_fingerprint": self.parameter_fingerprint,
            "implementation_fingerprint": self.implementation_fingerprint,
        }

    @property
    def ref_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())


class ExecutionModelRecord(BaseModel):
    """One registered execution model version (append-only registry row)."""

    model_config = ConfigDict(frozen=True)

    model_id: str
    version: str
    parameter_fingerprint: str
    implementation_fingerprint: str
    status: Literal["ACTIVE", "SUPERSEDED", "REVOKED"] = "ACTIVE"
    effective_from: str = ""
    effective_to: str | None = None

    @field_validator("model_id", "version", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="execution_model_record")

    @field_validator("parameter_fingerprint", "implementation_fingerprint", mode="before")
    @classmethod
    def _hex(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("execution model fingerprints must be 64-char lowercase hex")
        return value

    @field_validator("status", mode="before")
    @classmethod
    def _status(cls, value: Any) -> str:
        text = str(getattr(value, "value", value))
        if text not in EXECUTION_MODEL_STATUSES:
            raise ValueError(f"status must be one of {EXECUTION_MODEL_STATUSES}")
        return text

    @field_validator("effective_from", mode="before")
    @classmethod
    def _from(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_timestamp, value, field="effective_from")

    @field_validator("effective_to", mode="before")
    @classmethod
    def _to(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        return coerce(canonical_timestamp, value, field="effective_to")

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "model_id": self.model_id,
            "version": self.version,
            "parameter_fingerprint": self.parameter_fingerprint,
            "implementation_fingerprint": self.implementation_fingerprint,
            "status": self.status,
            "effective_from": self.effective_from,
            "effective_to": self.effective_to,
        }

    @property
    def record_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    def ref(self) -> ExecutionModelRef:
        return ExecutionModelRef(
            model_id=self.model_id,
            version=self.version,
            parameter_fingerprint=self.parameter_fingerprint,
            implementation_fingerprint=self.implementation_fingerprint,
        )


def validate_execution_model_ref(
    ref: ExecutionModelRef | None,
    records: tuple[ExecutionModelRecord, ...] | list[ExecutionModelRecord],
    *,
    at_utc: str | None = None,
) -> tuple[bool, tuple[str, ...]]:
    """Fail-closed validation of an execution-model reference.

    Any failure means the reconstructed event may not be built (FAIL, no
    canonical sequence). A missing ref is invalid for reconstructed provenance.
    """
    if ref is None:
        return False, ("EXECUTION_MODEL_REF_MISSING",)
    matches = [
        record
        for record in records or ()
        if record.model_id == ref.model_id and record.version == ref.version
    ]
    if not matches:
        return False, ("EXECUTION_MODEL_UNKNOWN",)
    # Append-only status log: the LATEST row for (model_id, version) is the
    # effective one (an ACTIVE row followed by a REVOKED row is revoked).
    effective = matches[-1]
    reasons: list[str] = []
    if (
        effective.parameter_fingerprint != ref.parameter_fingerprint
        or effective.implementation_fingerprint != ref.implementation_fingerprint
    ):
        reasons.append("EXECUTION_MODEL_FINGERPRINT_MISMATCH")
    if effective.status != "ACTIVE":
        reasons.append("EXECUTION_MODEL_NOT_ACTIVE")
    if at_utc is not None and effective.status == "ACTIVE":
        moment = canonical_timestamp(at_utc, field="at_utc")
        covered = True
        if effective.effective_from and moment < effective.effective_from:
            covered = False
        if effective.effective_to and moment > effective.effective_to:
            covered = False
        if not covered:
            reasons.append("EXECUTION_MODEL_NOT_EFFECTIVE")
    return (not reasons), tuple(reasons)
