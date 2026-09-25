"""Canonical ResearchUnit contract for the M2 research plane."""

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

FINGERPRINT_TARGET = "research_unit_v1"


class ResearchUnit(BaseModel):
    """One locked/admitted research declaration.

    ``dataset_declaration_fingerprint`` is the lock/declaration identity.
    Byte-level dataset identity remains owned by ``DatasetIdentity`` and is
    recomputed when a ``ResearchRun`` is built.
    """

    model_config = ConfigDict(frozen=True)

    research_unit_ref: str
    research_unit_identity_sha256: str
    research_unit_lock_sha256: str
    hypothesis_ref: str
    hypothesis_identity_fingerprint: str
    dataset_declaration_fingerprint: str
    dataset_refs: tuple[str, ...]
    universe: dict[str, Any]
    research_timeframe: str
    strategy_timeframe: str
    cost_model_ref: str
    evaluation_contract_ref: str
    economic_unit_version: str
    lifecycle_state: Literal["LOCKED", "ADMITTED"]
    identity_payload: dict[str, Any]
    classification: str = ""
    producer_identity: str = ""
    produced_at_utc: str = ""

    @field_validator(
        "research_unit_ref",
        "hypothesis_ref",
        "research_timeframe",
        "strategy_timeframe",
        "cost_model_ref",
        "evaluation_contract_ref",
        "economic_unit_version",
        mode="before",
    )
    @classmethod
    def _identifiers(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="research_unit")

    @field_validator(
        "research_unit_identity_sha256",
        "research_unit_lock_sha256",
        "hypothesis_identity_fingerprint",
        "dataset_declaration_fingerprint",
    )
    @classmethod
    def _fingerprints(cls, value: str) -> str:
        if not is_hex64(value):
            raise ValueError("ResearchUnit fingerprints must be 64-char lowercase hex")
        return value

    @field_validator("dataset_refs")
    @classmethod
    def _dataset_refs(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if not value or any(not str(item).strip() for item in value):
            raise ValueError("ResearchUnit dataset_refs must be non-empty")
        return tuple(sorted(dict.fromkeys(str(item) for item in value)))

    @field_validator("universe")
    @classmethod
    def _universe(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("ResearchUnit universe must be non-empty")
        return dict(value)

    @field_validator("identity_payload")
    @classmethod
    def _identity_payload(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("ResearchUnit identity payload must be non-empty")
        return dict(value)

    @field_validator("produced_at_utc", mode="before")
    @classmethod
    def _produced_at(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_timestamp, value, field="produced_at_utc")

    def canonical_payload(self) -> dict[str, Any]:
        """Identity-bearing payload; metadata and filesystem paths are absent."""
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "identity_payload": self.identity_payload,
        }

    @property
    def computed_identity_sha256(self) -> str:
        return fingerprint(self.identity_payload)
