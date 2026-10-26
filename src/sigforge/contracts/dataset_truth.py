"""Data-layer dataset truth — reference-only aggregation (C-L1-01 + Refinement R-11).

Q-01 (Human Gate APPROVED): ``DatasetTruth`` is a **reference aggregation
layer**, NOT a new identity authority. It holds existing identity / provenance /
state references and mints nothing:

    existing data layer artifacts -> DatasetTruth -> references only

Consequently this module defines no fingerprint, no namespace and no
canonicalization authority. Every field is either a reference or an observation
that already exists elsewhere; an absent field is ``None`` and is reported by
``missing_fields()`` instead of being invented.

Fields are split by Refinement R-11:

    WHAT THE DATA IS        byte/logical identity, schema, window, clock semantics
    HOW IT WAS PRODUCED     provider identity, acquisition method, provenance refs
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    coerce,
)
from sigforge.contracts.dataset_identity import normalize_dataset_path
from sigforge.contracts.dataset_state import DatasetStateRecord

TRUTH_KIND = "l1_dataset_truth"
TRUTH_VERSION = "l1-dataset-truth-v1"

#: Identity reference keys this aggregation may carry. All of them already
#: exist in the repository; none of them is minted here.
IDENTITY_FIELDS: tuple[str, ...] = (
    "dataset_sha256",
    "dataset_identity_fingerprint",
    "dataset_declaration_fingerprint",
    "manifest_id",
)

#: Production-side references.
PROVENANCE_FIELDS: tuple[str, ...] = (
    "provider_id",
    "provider_version",
    "acquisition_method",
    "source_tag",
    "acquisition_manifest_ref",
    "entitlement_ref",
)

#: Facts about the data itself.
FACT_FIELDS: tuple[str, ...] = (
    "dataset_ref",
    "symbols",
    "window_start_utc",
    "window_end_utc",
    "clock_semantics",
    "schema_ref",
    "normalization_version",
    "observed_completeness",
    "gap_status",
    "ordering_status",
    "replay_binding_ref",
    "closed_candle_policy",
)

_HEX64_FIELDS = (
    "dataset_sha256",
    "dataset_identity_fingerprint",
    "dataset_declaration_fingerprint",
    "manifest_id",
)

_TEXT_FIELDS = (
    "clock_semantics",
    "schema_ref",
    "normalization_version",
    "gap_status",
    "ordering_status",
    "replay_binding_ref",
    "provider_id",
    "provider_version",
    "acquisition_method",
    "source_tag",
    "acquisition_manifest_ref",
    "entitlement_ref",
    "closed_candle_policy",
)


class DatasetTruth(BaseModel):
    """Reference aggregation over existing data layer artifacts (no new identity)."""

    model_config = ConfigDict(frozen=True)

    kind: str = TRUTH_KIND
    version: str = TRUTH_VERSION

    # -- what the data is ----------------------------------------------------
    dataset_ref: str
    dataset_sha256: str | None = None
    dataset_identity_fingerprint: str | None = None
    dataset_declaration_fingerprint: str | None = None
    manifest_id: str | None = None
    symbols: tuple[str, ...] = ()
    window_start_utc: str | None = None
    window_end_utc: str | None = None
    clock_semantics: str | None = None
    schema_ref: str | None = None
    normalization_version: str | None = None
    observed_completeness: float | None = None
    gap_status: str | None = None
    ordering_status: str | None = None
    replay_binding_ref: str | None = None
    closed_candle_policy: str | None = None

    # -- how it was produced -------------------------------------------------
    provider_id: str | None = None
    provider_version: str | None = None
    acquisition_method: str | None = None
    source_tag: str | None = None
    acquisition_manifest_ref: str | None = None
    entitlement_ref: str | None = None
    fallback_from: tuple[str, ...] = ()

    # -- state (reference to an appended DatasetStateRecord) -----------------
    state_record: DatasetStateRecord | None = None

    @field_validator("dataset_ref", mode="before")
    @classmethod
    def _ref(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="dataset_ref")

    @field_validator("kind", "version", mode="before")
    @classmethod
    def _labels(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="dataset_truth_label")

    @field_validator("window_start_utc", "window_end_utc", mode="before")
    @classmethod
    def _window(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        return coerce(canonical_timestamp, value, field="dataset_window")

    @field_validator("symbols", "fallback_from", mode="before")
    @classmethod
    def _tuples(cls, value: Any) -> tuple[str, ...]:
        if value in (None, (), []):
            return ()
        return tuple(
            sorted(
                dict.fromkeys(
                    canonical_identifier(str(item), field="dataset_truth_tuple")
                    for item in value
                )
            )
        )

    @field_validator(*_HEX64_FIELDS, mode="before")
    @classmethod
    def _hex(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        text = str(value)
        if len(text) != 64 or any(c not in "0123456789abcdef" for c in text):
            raise ValueError("identity references must be 64-char lowercase hex")
        return text

    @field_validator(*_TEXT_FIELDS, mode="before")
    @classmethod
    def _texts(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        return coerce(canonical_identifier, value, field="dataset_truth_text")

    def present_fields(self) -> dict[str, Any]:
        """Only the fields that are actually known (never fabricated)."""
        out: dict[str, Any] = {}
        for name in IDENTITY_FIELDS + PROVENANCE_FIELDS + FACT_FIELDS:
            value = getattr(self, name)
            if value in (None, (), ""):
                continue
            out[name] = list(value) if isinstance(value, tuple) else value
        return out

    def missing_fields(self) -> tuple[str, ...]:
        """Declared-but-absent fields; reported instead of invented."""
        missing: list[str] = []
        for name in IDENTITY_FIELDS + PROVENANCE_FIELDS + FACT_FIELDS:
            if getattr(self, name) in (None, (), ""):
                missing.append(name)
        if self.state_record is None:
            missing.append("state_record")
        return tuple(missing)

    def artifact_payload(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "version": self.version,
            "references": self.present_fields(),
            "missing_fields": list(self.missing_fields()),
            "state": (
                None
                if self.state_record is None
                else self.state_record.artifact_payload()
            ),
        }

    @property
    def has_byte_identity(self) -> bool:
        """True only when a real market-data byte identity is referenced."""
        return self.dataset_sha256 is not None

    def window(self) -> tuple[str, str] | None:
        if self.window_start_utc is None or self.window_end_utc is None:
            return None
        return (self.window_start_utc, self.window_end_utc)


def relative_dataset_path(value: str) -> str:
    """Re-export of the L0 dataset path rule (absolute paths are never truth)."""
    return normalize_dataset_path(value)


def utc_day_bounds(day: datetime) -> tuple[str, str]:
    """[start, end] UTC bounds of one calendar day in canonical timestamp form."""
    if day.tzinfo is None or day.utcoffset() is None:
        raise ValueError("day must be timezone-aware")
    start = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(hour=23, minute=59, second=59, microsecond=999999)
    return (
        canonical_timestamp(start.isoformat(), field="window_start_utc"),
        canonical_timestamp(end.isoformat(), field="window_end_utc"),
    )


__all__ = [
    "DatasetTruth",
    "FACT_FIELDS",
    "IDENTITY_FIELDS",
    "PROVENANCE_FIELDS",
    "TRUTH_KIND",
    "TRUTH_VERSION",
    "relative_dataset_path",
    "utc_day_bounds",
]
