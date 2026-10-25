"""Candidate-free EvidenceIdentityV1 derived from the HG-13 substrate."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_identifier,
    canonical_identifier_tuple,
    coerce,
    fingerprint,
    is_hex64,
)

FINGERPRINT_TARGET: Literal["evidence_identity_v1"] = "evidence_identity_v1"
PRODUCER_CONTRACT_VERSION = "evidence-identity-v1"


class EvidenceIdentityV1(BaseModel):
    """Immutable evidence identity independent of Candidate and Qualification."""

    model_config = ConfigDict(frozen=True)

    research_run_id: str
    run_fingerprint: str
    sequence_id: str
    sequence_fingerprint: str
    research_unit_ref: str
    lock_sha256: str
    dataset_identity_fingerprint: str
    hypothesis_identity_fingerprint: str
    production_hypothesis_id: str
    execution_model_ref_fingerprint: str = ""
    economic_unit_version: str
    evidence_type: str
    horizon: int
    sample_n: int
    validation_trace_ids: tuple[str, ...] = ()
    economic_sample_ids: tuple[str, ...] = ()
    net_bps_series: tuple[str, ...] = ()
    producer_contract_version: str = PRODUCER_CONTRACT_VERSION

    @field_validator(
        "research_run_id",
        "run_fingerprint",
        "sequence_id",
        "sequence_fingerprint",
        "lock_sha256",
        "dataset_identity_fingerprint",
        "hypothesis_identity_fingerprint",
        mode="before",
    )
    @classmethod
    def _hex(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("evidence identity fingerprints must be 64-char lowercase hex")
        return value

    @field_validator(
        "research_unit_ref",
        "production_hypothesis_id",
        "economic_unit_version",
        "evidence_type",
        "producer_contract_version",
        mode="before",
    )
    @classmethod
    def _identifier(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="evidence_identity")

    @field_validator(
        "validation_trace_ids",
        "economic_sample_ids",
        mode="before",
    )
    @classmethod
    def _id_tuple(cls, value: Any) -> tuple[str, ...]:
        if value in (None, ()):
            return ()
        return coerce(
            lambda items, field="": canonical_identifier_tuple(
                items, field=field, allow_empty=True
            ),
            value,
            field="evidence_identity_ids",
        )

    @field_validator("net_bps_series", mode="before")
    @classmethod
    def _bps_tuple(cls, value: Any) -> tuple[str, ...]:
        if value in (None, ()):
            return ()
        try:
            return tuple(canonical_decimal(item, field="net_bps") for item in value)
        except Exception as exc:  # noqa: BLE001 - pydantic boundary
            raise ValueError(str(exc)) from exc

    @field_validator("horizon", "sample_n")
    @classmethod
    def _counts(cls, value: int) -> int:
        if value < 0:
            raise ValueError("evidence identity counts cannot be negative")
        return value

    @model_validator(mode="after")
    def _consistent(self) -> "EvidenceIdentityV1":
        if self.sequence_id != self.sequence_fingerprint:
            raise ValueError("sequence_id and sequence_fingerprint must match")
        return self

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "producer_contract_version": self.producer_contract_version,
            "research_run_id": self.research_run_id,
            "run_fingerprint": self.run_fingerprint,
            "sequence_id": self.sequence_id,
            "sequence_fingerprint": self.sequence_fingerprint,
            "research_unit_ref": self.research_unit_ref,
            "lock_sha256": self.lock_sha256,
            "dataset_identity_fingerprint": self.dataset_identity_fingerprint,
            "hypothesis_identity_fingerprint": self.hypothesis_identity_fingerprint,
            "production_hypothesis_id": self.production_hypothesis_id,
            "execution_model_ref_fingerprint": self.execution_model_ref_fingerprint,
            "economic_unit_version": self.economic_unit_version,
            "evidence_type": self.evidence_type,
            "horizon": self.horizon,
            "sample_n": self.sample_n,
            "validation_trace_ids": list(self.validation_trace_ids),
            "economic_sample_ids": list(self.economic_sample_ids),
            "net_bps_series": list(self.net_bps_series),
        }

    @property
    def evidence_identity_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    @property
    def identity_id(self) -> str:
        return self.evidence_identity_fingerprint

    @property
    def evidence_content_fingerprint(self) -> str:
        return fingerprint(
            {
                "fingerprint_target": "evidence_content_v1",
                "economic_sample_ids": list(self.economic_sample_ids),
                "net_bps_series": list(self.net_bps_series),
            }
        )

    @classmethod
    def from_substrate(
        cls,
        *,
        run: Any,
        sequence: Any,
        evidence_type: str,
        horizon: int,
        verify: Any,
        validation_trace_ids: tuple[str, ...] = (),
    ) -> "EvidenceIdentityV1":
        """Derive identity from a verified ResearchRun / CanonicalSequence pair.

        ``verify(run, sequence) -> (ok, reasons)`` is the run-binding verifier
        (``application.research_run_store.verify_run_binding``), injected so
        contracts never import application (OI-13). It is required: an
        identity is never derived from an unverified pair.
        """
        if verify is None:
            raise ValueError("EVIDENCE_SUBSTRATE_VERIFIER_REQUIRED")
        ok, reasons = verify(run, sequence)
        if not ok:
            raise ValueError("EVIDENCE_SUBSTRATE_INVALID:" + ",".join(reasons))
        complete = [
            sample for sample in sequence.samples if sample.state == "COMPLETE"
        ]
        if not complete:
            raise ValueError("EVIDENCE_COMPLETE_SAMPLES_MISSING")
        ordered = sorted(complete, key=lambda sample: sample.economic_sample_id)
        return cls(
            research_run_id=run.research_run_id,
            run_fingerprint=run.run_fingerprint,
            sequence_id=sequence.sequence_id,
            sequence_fingerprint=sequence.sequence_fingerprint,
            research_unit_ref=run.research_unit_ref,
            lock_sha256=run.lock_sha256,
            dataset_identity_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
            hypothesis_identity_fingerprint=run.hypothesis_identity.mapping_fingerprint,
            production_hypothesis_id=run.hypothesis_identity.production_hypothesis_id,
            execution_model_ref_fingerprint=(
                run.execution_model_ref.ref_fingerprint
                if run.execution_model_ref is not None
                else ""
            ),
            economic_unit_version=run.economic_unit_version,
            evidence_type=evidence_type,
            horizon=int(horizon),
            sample_n=len(ordered),
            validation_trace_ids=validation_trace_ids,
            economic_sample_ids=tuple(
                sample.economic_sample_id for sample in ordered
            ),
            net_bps_series=tuple(
                canonical_decimal(sample.net_bps, field="net_bps")
                for sample in ordered
            ),
        )
