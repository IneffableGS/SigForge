"""Replay contracts aligned with M2 §8 / Design §6.2 (C-M5-15…19)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class GapReason(StrEnum):
    MISSING_EVENT = "MISSING_EVENT"
    SCHEMA_DOWNGRADE = "SCHEMA_DOWNGRADE"
    LEGACY_UNMAPPED = "LEGACY_UNMAPPED"
    VERSION_UNAVAILABLE = "VERSION_UNAVAILABLE"
    PROVENANCE_MISSING = "PROVENANCE_MISSING"


class VersionRef(BaseModel):
    name: str
    version: str = "unavailable"
    source: str = ""

    @field_validator("version", mode="before")
    @classmethod
    def _coerce_unavailable(cls, value: object) -> str:
        if value is None or value == "":
            return "unavailable"
        return str(value)


class ReplayRequest(BaseModel):
    correlation_id: str
    from_occurred_at: datetime | None = None
    to_occurred_at: datetime | None = None
    event_types: list[str] | None = None
    schema_version: str | None = None
    model_refs: list[VersionRef | dict[str, Any]] = Field(default_factory=list)
    plugin_refs: list[VersionRef | dict[str, Any]] = Field(default_factory=list)
    config_refs: list[VersionRef | dict[str, Any]] = Field(default_factory=list)
    include_commands: bool = False
    include_oms_snapshot_refs: bool = True
    include_ledger_view: bool = False


class ReplayStep(BaseModel):
    sequence: int | None = None
    occurred_at: datetime | None = None
    event_id: str
    event_type: str
    producer: str
    plane: str | None = None
    schema_version: str = "unavailable"
    payload_summary: dict[str, Any] = Field(default_factory=dict)
    payload_ref: dict[str, Any] | None = None
    aggregate_type: str | None = None
    aggregate_id: str | None = None
    contract_refs: dict[str, Any] = Field(default_factory=dict)
    provenance: dict[str, Any] = Field(default_factory=dict)


class GapMarker(BaseModel):
    expected_spine_node: str
    reason: GapReason
    detail: str = ""


class ReplayNarrative(BaseModel):
    correlation_id: str
    steps: list[ReplayStep] = Field(default_factory=list)
    gaps: list[GapMarker] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    spine_coverage: dict[str, bool] = Field(default_factory=dict)
    provenance_summary: dict[str, Any] = Field(default_factory=dict)
    ledger_view: list[dict[str, Any]] | None = None
    read_only: bool = True
    produces_facts: bool = False
    is_decision: bool = False
