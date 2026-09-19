"""HG-13 EconomicExecutionEvent (Human Gate A5 / sections 11).

An *economic execution event* is the entry or exit leg of a position lifecycle.
It is deliberately NOT "a real exchange fill": three provenance classes are
frozen, and a reconstructed historical/OOS event must never masquerade as a
real fill.

Multi-fill legs aggregate by VWAP / summed quantity / summed fee (HG-09 L4).
This module implements no execution model and no cost policy whatsoever.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_identifier,
    canonical_identifier_tuple,
    canonical_timestamp,
    coerce,
    fingerprint,
)
from sigforge.contracts.execution_model_registry import ExecutionModelRef

FINGERPRINT_TARGET: Literal["economic_execution_event_v1"] = "economic_execution_event_v1"
EVENT_ROLES = ("ENTRY", "EXIT")
EVENT_PROVENANCES = (
    "REAL_EXCHANGE_FILL",
    "PAPER_SIMULATION",
    "HISTORICAL_OOS_RECONSTRUCTED",
)


class EconomicExecutionEvent(BaseModel):
    """One economic execution leg (entry or exit)."""

    model_config = ConfigDict(frozen=True)

    event_role: Literal["ENTRY", "EXIT"]
    provenance: Literal[
        "REAL_EXCHANGE_FILL", "PAPER_SIMULATION", "HISTORICAL_OOS_RECONSTRUCTED"
    ]
    event_ts: str
    price_vwap: Decimal
    qty: Decimal
    components: tuple[str, ...]
    source_ref: dict[str, str]
    execution_model_ref: ExecutionModelRef | None = None

    @field_validator("event_role", mode="before")
    @classmethod
    def _role(cls, value: Any) -> str:
        text = str(getattr(value, "value", value))
        if text not in EVENT_ROLES:
            raise ValueError(f"event_role must be one of {EVENT_ROLES}")
        return text

    @field_validator("provenance", mode="before")
    @classmethod
    def _provenance(cls, value: Any) -> str:
        text = str(getattr(value, "value", value))
        if text not in EVENT_PROVENANCES:
            raise ValueError(f"provenance must be one of {EVENT_PROVENANCES}")
        return text

    @field_validator("event_ts", mode="before")
    @classmethod
    def _ts(cls, value: Any) -> str:
        return coerce(canonical_timestamp, value, field="event_ts")

    @field_validator("price_vwap", "qty", mode="before")
    @classmethod
    def _decimal(cls, value: Any) -> Any:
        if isinstance(value, float):
            raise ValueError(
                "float is not allowed for identity-bearing numerics; use Decimal or a decimal string"
            )
        return value

    @field_validator("price_vwap")
    @classmethod
    def _price(cls, value: Decimal) -> Decimal:
        # Non-negative (not strictly positive): a degenerate leg must stay
        # representable so the *sample* can classify it INVALID. Negative
        # values indicate corrupted source data and are rejected here.
        if not value.is_finite() or value < 0:
            raise ValueError("price_vwap must be a non-negative finite decimal")
        return value

    @field_validator("qty")
    @classmethod
    def _qty(cls, value: Decimal) -> Decimal:
        if not value.is_finite() or value < 0:
            raise ValueError("qty must be a non-negative finite decimal")
        return value

    @field_validator("components", mode="before")
    @classmethod
    def _components(cls, value: Any) -> tuple[str, ...]:
        return coerce(
            lambda v, field="": canonical_identifier_tuple(v, field=field),
            value,
            field="components",
        )

    @field_validator("source_ref", mode="before")
    @classmethod
    def _source_ref(cls, value: Any) -> dict[str, str]:
        if not isinstance(value, dict) or not value:
            raise ValueError("source_ref must be a non-empty mapping")
        out: dict[str, str] = {}
        for key in sorted(value):
            out[coerce(canonical_identifier, key, field="source_ref.key")] = coerce(
                canonical_identifier, value[key], field="source_ref.value"
            )
        return out

    @model_validator(mode="after")
    def _reconstructed_requires_model(self) -> "EconomicExecutionEvent":
        if (
            self.provenance == "HISTORICAL_OOS_RECONSTRUCTED"
            and self.execution_model_ref is None
        ):
            raise ValueError(
                "HISTORICAL_OOS_RECONSTRUCTED requires an execution_model_ref "
                "(reconstructed identity must be reproducible)"
            )
        return self

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "event_role": self.event_role,
            "provenance": self.provenance,
            "event_ts": self.event_ts,
            "price_vwap": canonical_decimal(self.price_vwap, field="price_vwap"),
            "qty": canonical_decimal(self.qty, field="qty"),
            "components": list(self.components),
            "source_ref": dict(self.source_ref),
            "execution_model_ref": (
                self.execution_model_ref.canonical_payload()
                if self.execution_model_ref is not None
                else None
            ),
        }

    @property
    def event_id(self) -> str:
        return fingerprint(self.canonical_payload())
