"""HG-13 ResearchRun (Human Gate A2 / sections 4, 5, 6).

``research_run_id`` is CONTENT-ADDRESSED: its hash inputs are exactly

    run_kind · research_unit_ref · lock_sha256 · dataset_identity_fingerprint ·
    hypothesis_identity_fingerprint · economic_unit_version · execution_model_ref

Re-running the same declaration over the same dataset / hypothesis / unit
version / execution model therefore yields the SAME ``research_run_id`` — a
physical re-execution is represented by a separate attempt provenance, never by
mutating this identity. ``produced_at_utc`` / ``producer_identity`` are metadata
and never identity-bearing.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    coerce,
    fingerprint,
    is_hex64,
)
from sigforge.contracts.dataset_identity import DatasetIdentity
from sigforge.contracts.execution_model_registry import ExecutionModelRef
from sigforge.contracts.hypothesis_identity import HypothesisIdentity
from sigforge.contracts.research_eligibility import ResearchDataAdmission

FINGERPRINT_TARGET: Literal["research_run_v1"] = "research_run_v1"
RUN_KINDS = ("RESEARCH_DECLARATION", "HISTORICAL_REMEASUREMENT", "PAPER_SIMULATION_RUN")


class SequenceRef(BaseModel):
    """Pointer to the run's canonical sequence."""

    model_config = ConfigDict(frozen=True)

    sequence_id: str
    sequence_fingerprint: str

    @field_validator("sequence_id", "sequence_fingerprint", mode="before")
    @classmethod
    def _hex(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("sequence identity must be 64-char lowercase hex")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> "SequenceRef":
        if self.sequence_id != self.sequence_fingerprint:
            raise ValueError("sequence_id and sequence_fingerprint must match")
        return self


def run_identity_payload(
    *,
    run_kind: str,
    research_unit_ref: str,
    lock_sha256: str,
    dataset_identity_fingerprint: str,
    hypothesis_identity_fingerprint: str,
    economic_unit_version: str,
    execution_model_ref: ExecutionModelRef | None = None,
) -> dict[str, Any]:
    """The frozen identity inputs of a ResearchRun (no self-reference, no metadata)."""
    kind = str(getattr(run_kind, "value", run_kind))
    if kind not in RUN_KINDS:
        raise ValueError(f"run_kind must be one of {RUN_KINDS}")
    if not is_hex64(lock_sha256):
        raise ValueError("lock_sha256 must be 64-char lowercase hex")
    if not is_hex64(dataset_identity_fingerprint):
        raise ValueError("dataset_identity_fingerprint must be 64-char lowercase hex")
    if not is_hex64(hypothesis_identity_fingerprint):
        raise ValueError("hypothesis_identity_fingerprint must be 64-char lowercase hex")
    return {
        "fingerprint_target": FINGERPRINT_TARGET,
        "run_kind": kind,
        "research_unit_ref": canonical_identifier(
            research_unit_ref, field="research_unit_ref"
        ),
        "lock_sha256": lock_sha256,
        "dataset_identity_fingerprint": dataset_identity_fingerprint,
        "hypothesis_identity_fingerprint": hypothesis_identity_fingerprint,
        "economic_unit_version": canonical_identifier(
            economic_unit_version, field="economic_unit_version"
        ),
        "execution_model_ref": (
            execution_model_ref.canonical_payload()
            if execution_model_ref is not None
            else None
        ),
    }


def compute_research_run_id(
    *,
    run_kind: str,
    research_unit_ref: str,
    lock_sha256: str,
    dataset_identity_fingerprint: str,
    hypothesis_identity_fingerprint: str,
    economic_unit_version: str,
    execution_model_ref: ExecutionModelRef | None = None,
) -> str:
    """Content-addressed run id (computable before the sequence exists)."""
    return fingerprint(
        run_identity_payload(
            run_kind=run_kind,
            research_unit_ref=research_unit_ref,
            lock_sha256=lock_sha256,
            dataset_identity_fingerprint=dataset_identity_fingerprint,
            hypothesis_identity_fingerprint=hypothesis_identity_fingerprint,
            economic_unit_version=economic_unit_version,
            execution_model_ref=execution_model_ref,
        )
    )


class ResearchRun(BaseModel):
    """One canonical, reproducible research execution."""

    model_config = ConfigDict(frozen=True)

    run_kind: Literal[
        "RESEARCH_DECLARATION", "HISTORICAL_REMEASUREMENT", "PAPER_SIMULATION_RUN"
    ]
    research_unit_ref: str
    lock_sha256: str
    dataset_identity: DatasetIdentity
    hypothesis_identity: HypothesisIdentity
    economic_unit_version: str
    execution_model_ref: ExecutionModelRef | None = None
    sequence_ref: SequenceRef

    # -- metadata (never identity-bearing) ------------------------------------
    produced_at_utc: str = ""
    producer_identity: str = ""

    # -- research-unit layer canonical-entry references (never identity-bearing) ---------------
    # Populated ONLY by the canonical entry (``build_canonical_research_run``).
    # Empty on a legacy/unbound run, which stays readable/auditable but is not
    # admissible as a new canonical consumption input.
    admission: ResearchDataAdmission | None = None
    admission_dataset_ref: str = ""
    admission_requirement_id: str = ""
    replay_manifest_ref: str = ""
    research_config_ref: str = ""

    @field_validator("run_kind", mode="before")
    @classmethod
    def _kind(cls, value: Any) -> str:
        text = str(getattr(value, "value", value))
        if text not in RUN_KINDS:
            raise ValueError(f"run_kind must be one of {RUN_KINDS}")
        return text

    @field_validator("research_unit_ref", "economic_unit_version", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="research_run")

    @field_validator("lock_sha256", mode="before")
    @classmethod
    def _lock(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("lock_sha256 must be 64-char lowercase hex")
        return value

    @field_validator("produced_at_utc", mode="before")
    @classmethod
    def _produced(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_timestamp, value, field="produced_at_utc")

    @field_validator(
        "admission_dataset_ref",
        "admission_requirement_id",
        "replay_manifest_ref",
        "research_config_ref",
        mode="before",
    )
    @classmethod
    def _optional_refs(cls, value: Any) -> str:
        """References may be empty (legacy run) but are never paths."""
        if value in (None, ""):
            return ""
        return coerce(canonical_identifier, value, field="run_reference")

    @model_validator(mode="after")
    def _admission_binding_consistency(self) -> "ResearchRun":
        refs = (
            self.admission_dataset_ref,
            self.admission_requirement_id,
            self.replay_manifest_ref,
        )
        if self.admission is None:
            # Historical reference-only runs remain readable as unbound.
            return self
        if not all(refs):
            raise ValueError("ResearchRun admission object requires complete references")
        if not self.admission.admitted:
            raise ValueError("a rejected admission cannot bind a ResearchRun")
        if (
            self.admission.dataset_ref != self.admission_dataset_ref
            or self.admission.dataset_ref != self.dataset_identity.dataset_ref
            or self.admission.requirement_id != self.admission_requirement_id
            or self.admission.replay_manifest_ref != self.replay_manifest_ref
            or self.admission.dataset_truth.dataset_identity_fingerprint
            != self.dataset_identity.dataset_identity_fingerprint
        ):
            raise ValueError("ResearchRun admission binding does not match its inputs")
        return self

    # -- identity -------------------------------------------------------------

    def identity_inputs(self) -> dict[str, Any]:
        return run_identity_payload(
            run_kind=self.run_kind,
            research_unit_ref=self.research_unit_ref,
            lock_sha256=self.lock_sha256,
            dataset_identity_fingerprint=self.dataset_identity.dataset_identity_fingerprint,
            hypothesis_identity_fingerprint=self.hypothesis_identity.mapping_fingerprint,
            economic_unit_version=self.economic_unit_version,
            execution_model_ref=self.execution_model_ref,
        )

    @property
    def research_run_id(self) -> str:
        return fingerprint(self.identity_inputs())

    @property
    def run_fingerprint(self) -> str:
        payload = self.identity_inputs()
        payload["sequence_fingerprint"] = self.sequence_ref.sequence_fingerprint
        return fingerprint(payload)

    @property
    def has_admission_binding(self) -> bool:
        """True when the run carries its admitted data layer object and references.

        Legacy/unbound runs return False; they remain readable but are not a
        canonical consumption input.
        """
        return bool(
            self.admission is not None
            and self.admission.admitted
            and self.admission_dataset_ref
            and self.admission_requirement_id
            and self.replay_manifest_ref
        )

    def canonical_payload(self) -> dict[str, Any]:
        """Canonical run payload (identity inputs + sequence binding)."""
        payload = self.identity_inputs()
        payload["sequence_fingerprint"] = self.sequence_ref.sequence_fingerprint
        return payload
