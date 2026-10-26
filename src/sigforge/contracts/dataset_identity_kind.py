"""Data-layer dataset identity kinds + measurement binding (C-L1-07, HG-L1-3, Q-07).

The declaration hash MUST NOT be presented as a market-data byte hash. The
binding below answers the two Q-07 questions separately and explicitly:

    Q1  what is this measurement declaration itself?   -> declaration_identity
    Q2  which market data did the measurement use?     -> market_data_*
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import canonical_identifier, coerce


class DatasetIdentityKind(StrEnum):
    """The five identity kinds data layer distinguishes (none of them interchangeable)."""

    MARKET_DATA_BYTE = "MARKET_DATA_BYTE"
    MARKET_DATA_LOGICAL = "MARKET_DATA_LOGICAL"
    MEASUREMENT_DATASET = "MEASUREMENT_DATASET"
    RESEARCH_DATASET = "RESEARCH_DATASET"
    REPLAY = "REPLAY"


def _hex64(value: object, *, field: str) -> str:
    text = str(value)
    if len(text) != 64 or any(c not in "0123456789abcdef" for c in text):
        raise ValueError(f"{field} must be 64-char lowercase hex")
    return text


class MeasurementDatasetBinding(BaseModel):
    """Separates a measurement declaration identity from market-data identity."""

    model_config = ConfigDict(frozen=True)

    measurement_dataset_ref: str
    declaration_identity: str
    binds_market_data: bool
    market_data_dataset_ref: str | None = None
    market_data_byte_identity: str | None = None
    market_data_provider_id: str | None = None
    note: str = ""

    @field_validator("measurement_dataset_ref", mode="before")
    @classmethod
    def _ref(cls, value: object) -> str:
        return coerce(canonical_identifier, value, field="measurement_dataset_ref")

    @field_validator("declaration_identity", mode="before")
    @classmethod
    def _declaration(cls, value: object) -> str:
        return _hex64(value, field="declaration_identity")

    @field_validator("market_data_byte_identity", mode="before")
    @classmethod
    def _byte(cls, value: object) -> str | None:
        if value in (None, ""):
            return None
        return _hex64(value, field="market_data_byte_identity")

    @field_validator(
        "market_data_dataset_ref", "market_data_provider_id", mode="before"
    )
    @classmethod
    def _optional_text(cls, value: object) -> str | None:
        if value in (None, ""):
            return None
        return coerce(canonical_identifier, value, field="measurement_binding")

    @model_validator(mode="after")
    def _binding_consistency(self) -> "MeasurementDatasetBinding":
        if self.binds_market_data:
            missing = [
                name
                for name, value in (
                    ("market_data_dataset_ref", self.market_data_dataset_ref),
                    ("market_data_byte_identity", self.market_data_byte_identity),
                    ("market_data_provider_id", self.market_data_provider_id),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    "a measurement declaration bound to market data must name "
                    f"{missing}"
                )
            if self.market_data_byte_identity == self.declaration_identity:
                raise ValueError(
                    "declaration identity must never equal the market-data byte "
                    "identity (HG-L1-3)"
                )
        else:
            if any(
                (
                    self.market_data_dataset_ref,
                    self.market_data_byte_identity,
                    self.market_data_provider_id,
                )
            ):
                raise ValueError(
                    "an unbound measurement declaration must not carry market "
                    "data references"
                )
        return self

    @property
    def declaration_is_not_byte_identity(self) -> bool:
        return self.market_data_byte_identity != self.declaration_identity

    def answers(self) -> dict[str, str | None]:
        """Q1 / Q2 answered independently, never merged."""
        return {
            "q1_what_is_the_declaration": self.declaration_identity,
            "q2_which_market_data_was_used": self.market_data_byte_identity,
        }


__all__ = ["DatasetIdentityKind", "MeasurementDatasetBinding"]
