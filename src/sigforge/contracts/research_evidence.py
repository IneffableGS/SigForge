"""Canonical, candidate-free research evidence contract."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_identifier,
    canonical_identifier_tuple,
    canonical_timestamp,
    coerce,
    fingerprint,
    is_hex64,
)
from sigforge.contracts.research_result import ResearchResult

FINGERPRINT_TARGET = "research_evidence_v1"


class ResearchEvidence(BaseModel):
    """Immutable research-plane projection of one canonical ResearchResult."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    research_result_id: str
    research_result_fingerprint: str
    research_run_id: str
    research_unit_ref: str
    hypothesis_ref: str
    dataset_identity_fingerprint: str
    validation_trace_ids: tuple[str, ...]
    validation_contract_ref: str
    measurement_status: Literal[
        "MEASURED", "KILLED", "BACKLOG", "SKIPPED", "BLOCKED"
    ]
    ic_mean: float | None = None
    normalized_ic_mean: float | None = None
    ir: float | None = None
    sharpe: float | None = None
    max_drawdown: float | None = None
    calmar: float | None = None
    sample_count: int = 0
    returns_ref: str = ""
    returns_fingerprint: str = ""
    edge_metrics: dict[str, Any] = {}
    evidence_fingerprints: dict[str, str] = {}
    oos_artifact_refs: dict[str, str] = {}
    window_returns_source: str = ""
    injected_measurement: bool = False
    measurement_source_fingerprint: str = ""
    skip_or_failure_reason: str = ""
    producer_identity: str
    produced_at_utc: str = ""

    @field_validator(
        "research_result_id",
        "research_result_fingerprint",
        "research_run_id",
        "dataset_identity_fingerprint",
        mode="before",
    )
    @classmethod
    def _hex64(cls, value: Any) -> str:
        text = str(value or "")
        if not is_hex64(text):
            raise ValueError("research evidence fingerprints must be 64-char hex")
        return text

    @field_validator(
        "returns_fingerprint", "measurement_source_fingerprint", mode="before"
    )
    @classmethod
    def _optional_hex64(cls, value: Any) -> str:
        text = str(value or "")
        if text and not is_hex64(text):
            raise ValueError("optional research evidence fingerprints must be 64-char hex")
        return text

    @field_validator(
        "research_unit_ref",
        "hypothesis_ref",
        "validation_contract_ref",
        "producer_identity",
        mode="before",
    )
    @classmethod
    def _identifier(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="research_evidence")

    @field_validator("validation_trace_ids", mode="before")
    @classmethod
    def _traces(cls, value: Any) -> tuple[str, ...]:
        return coerce(
            canonical_identifier_tuple,
            value,
            field="validation_trace_ids",
        )

    @field_validator("sample_count")
    @classmethod
    def _sample_count(cls, value: int) -> int:
        if value < 0:
            raise ValueError("sample_count cannot be negative")
        return value

    @field_validator("produced_at_utc", mode="before")
    @classmethod
    def _produced_at(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_timestamp, value, field="produced_at_utc")

    @model_validator(mode="after")
    def _result_anchor(self) -> "ResearchEvidence":
        if self.research_result_id != self.research_result_fingerprint:
            raise ValueError("RESEARCH_RESULT_ANCHOR_MISMATCH")
        return self

    @classmethod
    def from_research_result(
        cls,
        result: ResearchResult,
        *,
        producer_identity: str,
        produced_at_utc: str = "",
    ) -> "ResearchEvidence":
        """Project a verified ResearchResult without changing its semantics."""
        return cls(
            research_result_id=result.research_result_id,
            research_result_fingerprint=result.research_result_id,
            research_run_id=result.research_run_id,
            research_unit_ref=result.research_unit_ref,
            hypothesis_ref=result.hypothesis_ref,
            dataset_identity_fingerprint=result.dataset_identity_fingerprint,
            validation_trace_ids=result.validation_trace_ids,
            validation_contract_ref=result.validation_contract_ref,
            measurement_status=result.measurement_status,
            ic_mean=result.ic_mean,
            normalized_ic_mean=result.normalized_ic_mean,
            ir=result.ir,
            sharpe=result.sharpe,
            max_drawdown=result.max_drawdown,
            calmar=result.calmar,
            sample_count=result.sample_count,
            returns_ref=result.returns_ref,
            returns_fingerprint=result.returns_fingerprint,
            edge_metrics=dict(result.edge_metrics),
            evidence_fingerprints={},
            oos_artifact_refs=dict(result.oos_artifact_refs),
            window_returns_source=result.window_returns_source,
            injected_measurement=result.injected_measurement,
            measurement_source_fingerprint=result.measurement_source_fingerprint,
            skip_or_failure_reason=result.skip_or_failure_reason,
            producer_identity=producer_identity,
            produced_at_utc=produced_at_utc,
        )

    def canonical_payload(self) -> dict[str, Any]:
        """Identity-bearing payload; producer/time are metadata only."""
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "research_result_id": self.research_result_id,
            "research_result_fingerprint": self.research_result_fingerprint,
            "research_run_id": self.research_run_id,
            "research_unit_ref": self.research_unit_ref,
            "hypothesis_ref": self.hypothesis_ref,
            "dataset_identity_fingerprint": self.dataset_identity_fingerprint,
            "validation_trace_ids": list(self.validation_trace_ids),
            "validation_contract_ref": self.validation_contract_ref,
            "measurement_status": self.measurement_status,
            "ic_mean": _metric_value(self.ic_mean),
            "normalized_ic_mean": _metric_value(self.normalized_ic_mean),
            "ir": _metric_value(self.ir),
            "sharpe": _metric_value(self.sharpe),
            "max_drawdown": _metric_value(self.max_drawdown),
            "calmar": _metric_value(self.calmar),
            "sample_count": self.sample_count,
            "returns_ref": self.returns_ref,
            "returns_fingerprint": self.returns_fingerprint,
            "edge_metrics": _metric_mapping(self.edge_metrics),
            "evidence_fingerprints": dict(sorted(self.evidence_fingerprints.items())),
            "oos_artifact_refs": dict(sorted(self.oos_artifact_refs.items())),
            "window_returns_source": self.window_returns_source,
            "injected_measurement": self.injected_measurement,
            "measurement_source_fingerprint": self.measurement_source_fingerprint,
            "skip_or_failure_reason": self.skip_or_failure_reason,
        }

    @property
    def research_evidence_id(self) -> str:
        return fingerprint(self.canonical_payload())

    @property
    def evidence_fingerprint(self) -> str:
        return self.research_evidence_id

    def artifact_payload(self) -> dict[str, Any]:
        return {
            "schema_version": FINGERPRINT_TARGET,
            "research_evidence_id": self.research_evidence_id,
            "evidence": self.model_dump(mode="json"),
        }


def _metric_value(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (float, int, str)):
        return canonical_decimal(str(value), field="research_evidence.metric")
    raise TypeError(f"unsupported metric type: {type(value).__name__}")


def _metric_mapping(value: dict[str, Any]) -> dict[str, Any]:
    return {
        str(key): (
            _metric_mapping(item) if isinstance(item, dict) else _metric_value(item)
        )
        for key, item in sorted(value.items())
    }
