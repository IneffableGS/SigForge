"""HG-13 EconomicSample (Human Gate A1/A3 / sections 4, 9, 10).

``economic_sample_id`` is the lifecycle under one specific research/economic
interpretation: lifecycle identity **plus** research unit, lock, dataset
identity, hypothesis identity and the economic unit version.

``state`` and ``reason_code`` are deliberately EXCLUDED from the identity: a
sample whose cost was missing and later completed keeps the same economic
identity (same lifecycle, different state/result).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_identifier,
    canonical_text,
    coerce,
    fingerprint,
    is_hex64,
)
from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
from sigforge.contracts.lifecycle_identity import LifecycleIdentity

FINGERPRINT_TARGET: Literal["economic_sample_v1"] = "economic_sample_v1"
ECONOMIC_UNIT_VERSION_DEFAULT = "hg09-economic-unit-v1"

SAMPLE_STATES = ("COMPLETE", "INVALID", "EXCLUDE", "FAIL", "BLOCK")

_NUMERIC_FIELDS = ("entry_notional", "gross_pnl", "fee", "slippage", "funding", "net_pnl", "net_bps")


class EconomicSample(BaseModel):
    """One canonical economic sample (one position lifecycle)."""

    model_config = ConfigDict(frozen=True)

    # -- economic interpretation binding (feeds economic_sample_id) ----------
    research_unit_ref: str
    lock_sha256: str
    dataset_identity_fingerprint: str
    hypothesis_identity_fingerprint: str
    economic_unit_version: str = ECONOMIC_UNIT_VERSION_DEFAULT

    # -- the objective lifecycle ---------------------------------------------
    lifecycle_identity: LifecycleIdentity
    entry_event: EconomicExecutionEvent
    exit_event: EconomicExecutionEvent | None = None

    # -- settled economics (measurement, never identity) ----------------------
    entry_notional: Decimal | None = None
    gross_pnl: Decimal | None = None
    fee: Decimal | None = None
    slippage: Decimal | None = None
    funding: Decimal | None = None
    net_pnl: Decimal | None = None
    net_bps: Decimal | None = None

    # -- lifecycle/result state (NOT identity) --------------------------------
    state: Literal["COMPLETE", "INVALID", "EXCLUDE", "FAIL", "BLOCK"] = "INVALID"
    reason_code: str = ""
    provenance: Literal[
        "REAL_EXCHANGE_FILL", "PAPER_SIMULATION", "HISTORICAL_OOS_RECONSTRUCTED"
    ] = "REAL_EXCHANGE_FILL"

    @field_validator(
        "research_unit_ref",
        "economic_unit_version",
        mode="before",
    )
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="economic_sample")

    @field_validator(
        "lock_sha256",
        "dataset_identity_fingerprint",
        "hypothesis_identity_fingerprint",
        mode="before",
    )
    @classmethod
    def _hex(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("identity fingerprints must be 64-char lowercase hex")
        return value

    @field_validator(*_NUMERIC_FIELDS, mode="before")
    @classmethod
    def _decimal(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, float):
            raise ValueError(
                "float is not allowed for identity-bearing numerics; use Decimal or a decimal string"
            )
        return value

    @field_validator("state", mode="before")
    @classmethod
    def _state(cls, value: Any) -> str:
        text = str(getattr(value, "value", value))
        if text not in SAMPLE_STATES:
            raise ValueError(f"state must be one of {SAMPLE_STATES}")
        return text

    @field_validator("reason_code", mode="before")
    @classmethod
    def _reason(cls, value: Any) -> str:
        text = coerce(canonical_text, value if value is not None else "", field="reason_code")
        return text.strip()

    @model_validator(mode="after")
    def _consistency(self) -> "EconomicSample":
        if self.entry_event.event_role != "ENTRY":
            raise ValueError("entry_event.event_role must be ENTRY")
        if self.exit_event is not None:
            if self.exit_event.event_role != "EXIT":
                raise ValueError("exit_event.event_role must be EXIT")
            if self.exit_event.provenance != self.entry_event.provenance:
                raise ValueError(
                    "MIXED_PROVENANCE: entry and exit legs must share one provenance class"
                )
            if self.provenance != self.entry_event.provenance:
                raise ValueError("provenance must match the leg provenance")
        elif self.provenance != self.entry_event.provenance:
            raise ValueError("provenance must match the entry leg provenance")

        if self.state == "COMPLETE":
            if self.exit_event is None:
                raise ValueError("COMPLETE requires an exit event")
            missing = [name for name in _NUMERIC_FIELDS if getattr(self, name) is None]
            if missing:
                raise ValueError(f"COMPLETE requires all economics: missing {missing}")
            if self.entry_notional is None or self.entry_notional <= 0:
                raise ValueError("COMPLETE requires a positive entry_notional")
            if self.reason_code:
                raise ValueError("COMPLETE must not carry a reason_code")
        else:
            if not self.reason_code:
                raise ValueError(f"{self.state} requires a reason_code")
            closed = (
                self.exit_event is not None
                and self.exit_event.qty == self.entry_event.qty
            )
            if self.state == "EXCLUDE" and closed:
                raise ValueError(
                    "EXCLUDE means an incomplete lifecycle "
                    "(missing exit, or an exit that does not fully close the position)"
                )
            if self.state == "FAIL" and not closed:
                raise ValueError(
                    "FAIL means settlement was expected on a complete close; "
                    "an incomplete lifecycle is EXCLUDE"
                )
        for name in _NUMERIC_FIELDS:
            value = getattr(self, name)
            if isinstance(value, Decimal) and not value.is_finite():
                raise ValueError(f"{name} must be finite")
        return self

    # -- identity -------------------------------------------------------------

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "lifecycle_identity": self.lifecycle_identity.identity,
            "research_unit_ref": self.research_unit_ref,
            "lock_sha256": self.lock_sha256,
            "dataset_identity_fingerprint": self.dataset_identity_fingerprint,
            "hypothesis_identity_fingerprint": self.hypothesis_identity_fingerprint,
            "economic_unit_version": self.economic_unit_version,
        }

    @property
    def economic_sample_id(self) -> str:
        return fingerprint(self.canonical_payload())

    # -- derived --------------------------------------------------------------

    @property
    def is_complete(self) -> bool:
        return self.state == "COMPLETE"

    def economics_payload(self) -> dict[str, Any]:
        """Measurement projection (metadata; never identity-bearing)."""
        out: dict[str, Any] = {}
        for name in _NUMERIC_FIELDS:
            value = getattr(self, name)
            out[name] = (
                canonical_decimal(value, field=name) if isinstance(value, Decimal) else None
            )
        out["entry_event_id"] = self.entry_event.event_id
        out["exit_event_id"] = self.exit_event.event_id if self.exit_event else None
        return out
