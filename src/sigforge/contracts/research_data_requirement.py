"""Research Requirement contract (C-L1-03 + HG-L1-1 + Q-02).

The right-hand side of ``Eligibility = Dataset Truth x Research Requirement``.
Every Research Unit declares its own requirement when it LOCKs; there is no
global dataset allow/deny rule.

The numeric coverage-audit threshold is deliberately NOT a requirement field:
it belongs to the data layer producer (``coverage-audit-v1``) and is referenced through
evidence, not restated here. The requirement only states whether gaps are
tolerated at all.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_identifier_tuple,
    coerce,
)

ANY_PROVIDER = "*"


class SealRequirement(StrEnum):
    """How far below SEALED a unit is willing to go."""

    SEALED_REQUIRED = "SEALED_REQUIRED"
    PARTIAL_ALLOWED = "PARTIAL_ALLOWED"
    UNSEALED_ALLOWED = "UNSEALED_ALLOWED"


class ByteIdentityRequirement(StrEnum):
    BYTE_IDENTITY_REQUIRED = "BYTE_IDENTITY_REQUIRED"
    DECLARATION_IDENTITY_ONLY = "DECLARATION_IDENTITY_ONLY"


class OrderingRequirement(StrEnum):
    MONOTONIC_REQUIRED = "MONOTONIC_REQUIRED"
    ANY = "ANY"


class ResearchRequirement(BaseModel):
    """One Research Unit's declared data requirement (frozen at LOCK)."""

    model_config = ConfigDict(frozen=True)

    requirement_id: str
    research_unit_ref: str
    required_provider: str = ANY_PROVIDER
    required_schema_ref: str | None = None
    required_normalization_version: str | None = None
    required_clock_semantics: str | None = None
    required_completeness: float | None = None
    required_ordering: OrderingRequirement = OrderingRequirement.ANY
    required_seal: SealRequirement = SealRequirement.SEALED_REQUIRED
    required_provenance: bool = True
    required_byte_identity: ByteIdentityRequirement = (
        ByteIdentityRequirement.BYTE_IDENTITY_REQUIRED
    )
    required_replay_semantics: bool = True
    #: H03 closed-candle policy opt-in (default False preserves v1 semantics).
    required_closed_candles: bool = False
    gaps_tolerated: bool = False
    #: Mandatory whenever this requirement accepts a degradation.
    tolerance_constraints: tuple[str, ...] = ()

    @field_validator("requirement_id", "research_unit_ref", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="research_requirement.id")

    @field_validator("required_provider", mode="before")
    @classmethod
    def _provider(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="required_provider")

    @field_validator(
        "required_schema_ref",
        "required_normalization_version",
        "required_clock_semantics",
        mode="before",
    )
    @classmethod
    def _optional(cls, value: Any) -> str | None:
        if value in (None, ""):
            return None
        return coerce(canonical_identifier, value, field="research_requirement")

    @field_validator("tolerance_constraints", mode="before")
    @classmethod
    def _constraints(cls, value: Any) -> tuple[str, ...]:
        if value in (None, (), []):
            return ()
        return coerce(
            lambda v, field="": canonical_identifier_tuple(
                v, field=field, allow_empty=True
            ),
            value,
            field="tolerance_constraints",
        )

    @field_validator("required_completeness")
    @classmethod
    def _completeness(cls, value: float | None) -> float | None:
        if value is None:
            return None
        if not 0.0 <= float(value) <= 1.0:
            raise ValueError("required_completeness must be within [0, 1]")
        return float(value)

    @model_validator(mode="after")
    def _degradation_needs_constraints(self) -> "ResearchRequirement":
        """Accepting a degradation requires naming the resulting constraint."""
        accepts_degradation = (
            self.required_seal is not SealRequirement.SEALED_REQUIRED
            or self.gaps_tolerated
        )
        if accepts_degradation and not self.tolerance_constraints:
            raise ValueError(
                "a requirement that accepts a degradation must declare "
                "tolerance_constraints (partial/gapped acceptance always "
                "constrains the downstream consumption)"
            )
        return self

    def to_payload(self) -> dict[str, Any]:
        payload = self.model_dump(mode="json")
        payload["required_ordering"] = str(self.required_ordering)
        payload["required_seal"] = str(self.required_seal)
        payload["required_byte_identity"] = str(self.required_byte_identity)
        return payload


__all__ = [
    "ANY_PROVIDER",
    "ByteIdentityRequirement",
    "OrderingRequirement",
    "ResearchRequirement",
    "SealRequirement",
]
