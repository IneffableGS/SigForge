"""Canonical M2 ResearchResult measurement contract."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_decimal,
    canonical_timestamp,
    coerce,
    fingerprint,
    is_hex64,
)

FINGERPRINT_TARGET = "research_result_v1"
MEASUREMENT_STATUSES = ("MEASURED", "KILLED", "BACKLOG", "SKIPPED", "BLOCKED")


class ResearchResult(BaseModel):
    """One immutable measurement projection of a canonical ResearchRun."""

    model_config = ConfigDict(frozen=True)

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
    oos_artifact_refs: dict[str, str] = {}
    window_returns_source: str = ""
    injected_measurement: bool = False
    measurement_source_fingerprint: str = ""
    skip_or_failure_reason: str = ""
    #: Measurement-plane multi-sample membership (HG-MQ-MEASUREMENT-2026-09-26-R8
    #: CONTRACT-EXTENSION).  Sorted, deduplicated EconomicSample identities of the
    #: valid samples this measurement result carries; empty for the legacy
    #: single-sample projection (whose identity must stay byte-stable).
    sample_membership: tuple[str, ...] = ()
    producer_identity: str
    produced_at_utc: str = ""

    @field_validator(
        "research_run_id",
        "research_unit_ref",
        "hypothesis_ref",
        "validation_contract_ref",
        "producer_identity",
        mode="before",
    )
    @classmethod
    def _identifiers(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="research_result")

    @field_validator("research_run_id", "dataset_identity_fingerprint")
    @classmethod
    def _hex64(cls, value: str) -> str:
        if not is_hex64(value):
            raise ValueError("ResearchResult identity fields must be 64-char hex")
        return value

    @field_validator("validation_trace_ids")
    @classmethod
    def _traces(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or any(not str(item).strip() for item in value):
            raise ValueError("validation_trace_ids must be non-empty")
        return tuple(sorted(dict.fromkeys(str(item) for item in value)))

    @field_validator("sample_membership")
    @classmethod
    def _membership(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not str(item).strip() for item in value):
            raise ValueError("sample_membership entries must be non-empty")
        return tuple(sorted(dict.fromkeys(str(item) for item in value)))

    @field_validator("measurement_status", mode="before")
    @classmethod
    def _status(cls, value: Any) -> str:
        text = str(getattr(value, "value", value))
        if text not in MEASUREMENT_STATUSES:
            raise ValueError(f"measurement_status must be one of {MEASUREMENT_STATUSES}")
        return text

    @field_validator("sample_count")
    @classmethod
    def _samples(cls, value: int) -> int:
        if value < 0:
            raise ValueError("sample_count cannot be negative")
        return value

    @field_validator("returns_fingerprint", "measurement_source_fingerprint")
    @classmethod
    def _optional_hex64(cls, value: str) -> str:
        if value and not is_hex64(value):
            raise ValueError("optional fingerprints must be 64-char lowercase hex")
        return value

    @field_validator("produced_at_utc", mode="before")
    @classmethod
    def _produced_at(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_timestamp, value, field="produced_at_utc")

    def canonical_payload(self) -> dict[str, Any]:
        """Identity-bearing content; producer/time metadata are excluded."""
        payload = {
            "fingerprint_target": FINGERPRINT_TARGET,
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
            "oos_artifact_refs": dict(sorted(self.oos_artifact_refs.items())),
            "window_returns_source": self.window_returns_source,
            "injected_measurement": self.injected_measurement,
            "measurement_source_fingerprint": self.measurement_source_fingerprint,
            "skip_or_failure_reason": self.skip_or_failure_reason,
        }
        # Conditional additive identity key (same discipline as the T4 declaration's
        # optional measurement_direction): absent for legacy single-sample results so
        # they keep their exact byte-identity, present when the measurement plane
        # carries an explicit multi-sample membership, so two different sample sets
        # can never share one canonical identity.
        if self.sample_membership:
            payload["sample_membership"] = list(self.sample_membership)
        return payload

    @property
    def research_result_id(self) -> str:
        return fingerprint(self.canonical_payload())

    @property
    def result_id(self) -> str:
        return self.research_result_id

    def artifact_payload(self) -> dict[str, Any]:
        return {
            "schema_version": FINGERPRINT_TARGET,
            "research_result_id": self.research_result_id,
            "result": self.model_dump(mode="json"),
        }


def _metric_value(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, float):
        return canonical_decimal(str(value), field="research_result.metric")
    if isinstance(value, (int, str)):
        return canonical_decimal(value, field="research_result.metric")
    raise TypeError(f"unsupported metric type: {type(value).__name__}")


def _metric_mapping(value: dict[str, Any]) -> dict[str, Any]:
    return {
        str(key): _metric_value(item) if not isinstance(item, dict) else _metric_mapping(item)
        for key, item in sorted(value.items())
    }
