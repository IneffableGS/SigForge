"""Canonical immutable Candidate contract (CORE-CONVERGENCE C02)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    coerce,
    fingerprint,
    is_hex64,
)

CANDIDATE_FINGERPRINT_TARGET = "candidate_v1"


class Candidate(BaseModel):
    """Candidate identity/content artifact; certification is a separate plane."""

    model_config = ConfigDict(frozen=True)

    research_unit_ref: str
    research_unit_identity_sha256: str = ""
    research_unit_lock_sha256: str = ""
    hypothesis_ref: str
    strategy_identity: str
    strategy_version: str
    evidence_identity_ref: str
    evidence_identity_fingerprint: str
    economic_unit_version: str = ""
    symbol: str = ""
    horizon: int = 0
    direction: Literal["long", "short"] | None = None
    regime_scope: str = ""
    candidate_id: str = ""

    @field_validator(
        "research_unit_ref",
        "hypothesis_ref",
        "strategy_identity",
        "strategy_version",
        "evidence_identity_ref",
        "economic_unit_version",
        "symbol",
        "regime_scope",
        mode="before",
    )
    @classmethod
    def _text(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_identifier, value, field="candidate")

    @field_validator(
        "research_unit_identity_sha256",
        "research_unit_lock_sha256",
        "evidence_identity_fingerprint",
        mode="before",
    )
    @classmethod
    def _hex(cls, value: Any) -> str:
        if not value and value != "":
            raise ValueError("candidate fingerprint must be text")
        if value == "":
            return ""
        if not is_hex64(value):
            raise ValueError("candidate fingerprints must be 64-char lowercase hex")
        return value

    @field_validator("horizon")
    @classmethod
    def _horizon(cls, value: int) -> int:
        if value < 0:
            raise ValueError("candidate horizon cannot be negative")
        return value

    def canonical_payload(self) -> dict[str, Any]:
        """Identity/content payload; downstream provenance stays external."""
        return {
            "fingerprint_target": CANDIDATE_FINGERPRINT_TARGET,
            "research_unit_ref": self.research_unit_ref,
            "research_unit_identity_sha256": self.research_unit_identity_sha256,
            "research_unit_lock_sha256": self.research_unit_lock_sha256,
            "hypothesis_ref": self.hypothesis_ref,
            "strategy_identity": self.strategy_identity,
            "strategy_version": self.strategy_version,
            "economic_unit_version": self.economic_unit_version,
            "symbol": self.symbol,
            "horizon": self.horizon,
            "direction": self.direction,
            "regime_scope": self.regime_scope,
        }

    @property
    def candidate_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    @model_validator(mode="after")
    def _identity(self) -> "Candidate":
        expected = self.candidate_fingerprint
        if self.candidate_id and self.candidate_id != expected:
            raise ValueError("candidate_id must equal candidate_fingerprint")
        object.__setattr__(self, "candidate_id", expected)
        return self
