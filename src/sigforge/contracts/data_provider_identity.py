"""Data-layer provider identity contract (C-L1-05 + HG-L1-5).

Provider-specific truth, explicit identity, immutable provenance. A fallback is
legal but must be DECLARED here and carried into provenance; the downstream
layer may never keep presenting the original provider.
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


class ProviderType(StrEnum):
    VENDOR_MIRROR = "VENDOR_MIRROR"
    VENUE_NATIVE_ARCHIVE = "VENUE_NATIVE_ARCHIVE"
    VENUE_SELF_COLLECTED = "VENUE_SELF_COLLECTED"
    VENUE_REST = "VENUE_REST"
    THIRD_PARTY = "THIRD_PARTY"


class AcquisitionMethod(StrEnum):
    WS_SELF = "ws_self"
    VENDOR_CSV = "vendor_csv"
    OFFICIAL_ARCHIVE = "official_archive"
    REST = "rest"


class ProviderIdentityError(RuntimeError):
    """Fail-closed provider identity error."""


class ProviderIdentity(BaseModel):
    """One declared provider; ``fallback_from`` is empty when no substitution."""

    model_config = ConfigDict(frozen=True)

    provider_id: str
    provider_type: ProviderType
    provider_version: str
    default_source: str
    acquisition_method: AcquisitionMethod
    fallback_from: tuple[str, ...] = ()
    notes: str = ""

    @field_validator("provider_id", "provider_version", "default_source", mode="before")
    @classmethod
    def _text(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="provider_identity")

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_identifier, value, field="provider_identity.notes")

    @field_validator("fallback_from", mode="before")
    @classmethod
    def _fallback(cls, value: Any) -> tuple[str, ...]:
        if value in (None, (), []):
            return ()
        return coerce(
            lambda v, field="": canonical_identifier_tuple(
                v, field=field, allow_empty=True
            ),
            value,
            field="provider_fallback_from",
        )

    @model_validator(mode="after")
    def _no_self_fallback(self) -> "ProviderIdentity":
        if self.provider_id in self.fallback_from:
            raise ValueError("PROVIDER_CANNOT_FALL_BACK_TO_ITSELF")
        return self

    @property
    def is_substituting(self) -> bool:
        """True when this provider identity replaces another one."""
        return bool(self.fallback_from)

    def to_payload(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_type": str(self.provider_type),
            "provider_version": self.provider_version,
            "default_source": self.default_source,
            "acquisition_method": str(self.acquisition_method),
            "fallback_from": list(self.fallback_from),
            "is_substituting": self.is_substituting,
        }


__all__ = [
    "AcquisitionMethod",
    "ProviderIdentity",
    "ProviderIdentityError",
    "ProviderType",
]
