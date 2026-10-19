"""Versioned, non-dispatchable records for human-gated economic feedback.

These records preserve an exact EconomicSample snapshot and its evaluation
lineage. They are audit/pending-review records, not canonical_research_entry
ResearchIntent objects and not authorization to start research.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import fingerprint, is_hex64
from sigforge.contracts.economic_sample import EconomicSample

FINDING_SCHEMA_VERSION = "economic_feedback_finding_v1"
INTENT_SCHEMA_VERSION = "economic_feedback_intent_v1"
TARGET_BASIS_SCHEMA_VERSION = "economic_feedback_target_basis_v1"
_TIMEFRAMES = ("1h", "4h", "1d")


def sample_snapshot_fingerprint(sample: EconomicSample) -> str:
    """Fingerprint the full sample state/measurements, not only its lifecycle ID."""
    if not isinstance(sample, EconomicSample):
        raise TypeError("ECONOMIC_SAMPLE_NON_CANONICAL")
    return fingerprint(
        {
            "fingerprint_target": "economic_sample_snapshot_v1",
            "sample": sample.model_dump(mode="json"),
        }
    )


class EconomicFeedbackFindingV1(BaseModel):
    """Immutable evaluation result bound to one exact sample snapshot."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["economic_feedback_finding_v1"] = FINDING_SCHEMA_VERSION
    finding_id: str = ""
    source_evaluation_identity: str
    boundary_version: str
    evaluation_policy_reference: str
    economic_sample_id: str
    sample_snapshot_fingerprint: str = ""
    sample_snapshot: EconomicSample
    status: Literal["SUCCESS", "FAIL", "INSUFFICIENT", "UNKNOWN"]
    reason_codes: tuple[str, ...]

    @field_validator("economic_sample_id", mode="before")
    @classmethod
    def _sample_id(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("ECONOMIC_SAMPLE_ID_INVALID")
        return value

    @field_validator("finding_id", "sample_snapshot_fingerprint", mode="before")
    @classmethod
    def _optional_fingerprint(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        if not is_hex64(value):
            raise ValueError("ECONOMIC_FEEDBACK_FINGERPRINT_INVALID")
        return value

    @field_validator(
        "source_evaluation_identity",
        "boundary_version",
        "evaluation_policy_reference",
        mode="before",
    )
    @classmethod
    def _required_text(cls, value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("ECONOMIC_FEEDBACK_PROVENANCE_MISSING")
        return value.strip()

    @model_validator(mode="after")
    def _identity_and_snapshot(self) -> "EconomicFeedbackFindingV1":
        if self.source_evaluation_identity != self.boundary_version:
            raise ValueError("ECONOMIC_FEEDBACK_BOUNDARY_VERSION_MISMATCH")
        if self.sample_snapshot.economic_sample_id != self.economic_sample_id:
            raise ValueError("ECONOMIC_FEEDBACK_SAMPLE_ID_MISMATCH")
        expected_snapshot = sample_snapshot_fingerprint(self.sample_snapshot)
        if (
            self.sample_snapshot_fingerprint
            and self.sample_snapshot_fingerprint != expected_snapshot
        ):
            raise ValueError("ECONOMIC_FEEDBACK_SAMPLE_SNAPSHOT_MISMATCH")
        object.__setattr__(self, "sample_snapshot_fingerprint", expected_snapshot)
        expected_id = fingerprint(self.identity_payload())
        if self.finding_id and self.finding_id != expected_id:
            raise ValueError("ECONOMIC_FEEDBACK_FINDING_ID_MISMATCH")
        object.__setattr__(self, "finding_id", expected_id)
        return self

    def identity_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINDING_SCHEMA_VERSION,
            "source_evaluation_identity": self.source_evaluation_identity,
            "boundary_version": self.boundary_version,
            "evaluation_policy_reference": self.evaluation_policy_reference,
            "economic_sample_id": self.economic_sample_id,
            "sample_snapshot_fingerprint": self.sample_snapshot_fingerprint,
            "status": self.status,
            "reason_codes": list(self.reason_codes),
        }

    @classmethod
    def from_boundary_projection(
        cls, *, sample: EconomicSample, projection: dict[str, Any]
    ) -> "EconomicFeedbackFindingV1":
        """Bind the existing boundary projection to a full immutable sample."""
        if not isinstance(sample, EconomicSample) or not isinstance(projection, dict):
            raise ValueError("ECONOMIC_FEEDBACK_INPUT_INVALID")
        lineage = projection.get("lineage")
        sample_id = projection.get("economic_sample_identity")
        boundary_version = projection.get("source_evaluation_identity")
        if (
            sample_id != sample.economic_sample_id
            or not isinstance(lineage, dict)
            or lineage.get("sample_id") != sample_id
            or lineage.get("boundary_version") != boundary_version
        ):
            raise ValueError("ECONOMIC_FEEDBACK_LINEAGE_MISMATCH")
        reasons = projection.get("reason_codes")
        if not isinstance(reasons, (list, tuple)) or not reasons:
            raise ValueError("ECONOMIC_FEEDBACK_REASONS_MISSING")
        return cls(
            source_evaluation_identity=str(boundary_version),
            boundary_version=str(lineage["boundary_version"]),
            evaluation_policy_reference=str(projection.get("policy_reference") or ""),
            economic_sample_id=sample_id,
            sample_snapshot=sample,
            status=projection.get("status"),
            reason_codes=tuple(str(reason) for reason in reasons),
        )


class EconomicFeedbackTargetBasisV1(BaseModel):
    """Traceable target-selection claim; not a verified authorization."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["economic_feedback_target_basis_v1"] = TARGET_BASIS_SCHEMA_VERSION
    mapping_ref: str
    mapping_fingerprint: str
    hypothesis_id: str
    symbol: str
    timeframe: str
    bars: int
    research_unit_ref: str
    basis_fingerprint: str = ""

    @field_validator(
        "mapping_ref",
        "hypothesis_id",
        "symbol",
        "research_unit_ref",
        mode="before",
    )
    @classmethod
    def _nonempty_target_text(cls, value: Any) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("ECONOMIC_FEEDBACK_TARGET_FIELD_MISSING")
        return value.strip()

    @field_validator("mapping_fingerprint", "basis_fingerprint", mode="before")
    @classmethod
    def _target_fingerprints(cls, value: Any) -> str:
        if value == "":
            return ""
        if not is_hex64(value):
            raise ValueError("ECONOMIC_FEEDBACK_TARGET_FINGERPRINT_INVALID")
        return value

    @field_validator("symbol")
    @classmethod
    def _symbol_scope(cls, value: str) -> str:
        if "/" not in value:
            raise ValueError("ECONOMIC_FEEDBACK_TARGET_SYMBOL_INVALID")
        return value

    @field_validator("timeframe")
    @classmethod
    def _timeframe_scope(cls, value: str) -> str:
        if value not in _TIMEFRAMES:
            raise ValueError("ECONOMIC_FEEDBACK_TARGET_TIMEFRAME_INVALID")
        return value

    @field_validator("bars")
    @classmethod
    def _bars_scope(cls, value: int) -> int:
        if isinstance(value, bool) or value < 60 or value > 1000:
            raise ValueError("ECONOMIC_FEEDBACK_TARGET_BARS_INVALID")
        return value

    @model_validator(mode="after")
    def _basis_integrity(self) -> "EconomicFeedbackTargetBasisV1":
        if not is_hex64(self.mapping_fingerprint):
            raise ValueError("ECONOMIC_FEEDBACK_TARGET_MAPPING_FINGERPRINT_INVALID")
        expected = fingerprint(self.identity_payload())
        if self.basis_fingerprint and self.basis_fingerprint != expected:
            raise ValueError("ECONOMIC_FEEDBACK_TARGET_BASIS_MISMATCH")
        object.__setattr__(self, "basis_fingerprint", expected)
        return self

    def identity_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": TARGET_BASIS_SCHEMA_VERSION,
            "mapping_ref": self.mapping_ref,
            "mapping_fingerprint": self.mapping_fingerprint,
            "hypothesis_id": self.hypothesis_id,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "bars": self.bars,
            "research_unit_ref": self.research_unit_ref,
        }


class EconomicFeedbackIntentV1(BaseModel):
    """Durable pending proposal; deliberately not a runnable ResearchIntent."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal["economic_feedback_intent_v1"] = INTENT_SCHEMA_VERSION
    intent_id: str = ""
    finding_id: str
    economic_sample_id: str
    sample_snapshot_fingerprint: str
    target_resolution_status: Literal["UNRESOLVED", "UNVERIFIED"] = "UNRESOLVED"
    target_resolution_basis: EconomicFeedbackTargetBasisV1 | None = None
    human_review_status: Literal["PENDING_HUMAN_REVIEW"] = "PENDING_HUMAN_REVIEW"
    review_record_ref: None = None
    release_record_ref: None = None

    @field_validator(
        "finding_id", "economic_sample_id", "sample_snapshot_fingerprint", mode="before"
    )
    @classmethod
    def _intent_source_ids(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("ECONOMIC_FEEDBACK_INTENT_SOURCE_INVALID")
        return value

    @field_validator("intent_id", mode="before")
    @classmethod
    def _intent_id(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        if not is_hex64(value):
            raise ValueError("ECONOMIC_FEEDBACK_INTENT_ID_INVALID")
        return value

    @model_validator(mode="after")
    def _pending_identity(self) -> "EconomicFeedbackIntentV1":
        expected_resolution = (
            "UNVERIFIED" if self.target_resolution_basis is not None else "UNRESOLVED"
        )
        if self.target_resolution_status != expected_resolution:
            raise ValueError("ECONOMIC_FEEDBACK_TARGET_STATUS_MISMATCH")
        expected_id = fingerprint(self.identity_payload())
        if self.intent_id and self.intent_id != expected_id:
            raise ValueError("ECONOMIC_FEEDBACK_INTENT_ID_MISMATCH")
        object.__setattr__(self, "intent_id", expected_id)
        return self

    def identity_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": INTENT_SCHEMA_VERSION,
            "finding_id": self.finding_id,
            "economic_sample_id": self.economic_sample_id,
            "sample_snapshot_fingerprint": self.sample_snapshot_fingerprint,
            "target_resolution_status": self.target_resolution_status,
            "target_resolution_basis": (
                None
                if self.target_resolution_basis is None
                else self.target_resolution_basis.identity_payload()
            ),
            "human_review_status": self.human_review_status,
        }

    @classmethod
    def from_finding(
        cls,
        finding: EconomicFeedbackFindingV1,
        *,
        target_resolution_basis: EconomicFeedbackTargetBasisV1 | None = None,
    ) -> "EconomicFeedbackIntentV1":
        if not isinstance(finding, EconomicFeedbackFindingV1):
            raise ValueError("ECONOMIC_FEEDBACK_FINDING_NON_CANONICAL")
        return cls(
            finding_id=finding.finding_id,
            economic_sample_id=finding.economic_sample_id,
            sample_snapshot_fingerprint=finding.sample_snapshot_fingerprint,
            target_resolution_status=(
                "UNVERIFIED" if target_resolution_basis is not None else "UNRESOLVED"
            ),
            target_resolution_basis=target_resolution_basis,
        )
