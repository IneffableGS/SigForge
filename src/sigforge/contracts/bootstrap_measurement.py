"""HG-BM Bootstrap Measurement Authority contract (HG-BM-01 .. HG-BM-06A).

This module is a CONTRACT only. It creates no authority, executes nothing and
touches no execution / certification / candidate plane.

Governance-frozen constants (Human Gate HG-BM-04A / HG-BM-05 / HG-BM-06A):

* ``VALID_SAMPLE_TARGET = 50``  - valid COMPLETE Economic Samples
* ``ATTEMPT_CAP = 60``          - measurement entry-submission attempts
* ``MAXIMUM_CONCURRENT_MEASUREMENT = 1`` / ``MAXIMUM_OPEN_MEASUREMENT = 1``
* ``AUTOMATIC_LOOP_PERMITTED = False`` (permanently prohibited, never a switch)

``50 != 60`` and ``attempt != EconomicSample``: an attempt is counted when an
entry passes every Bootstrap guard and formally enters entry execution
submission (HG-BM-04B). A rejected request never consumes an attempt.

Identity boundary: the measurement identity lives in this contract namespace.
It is deliberately NOT part of ``EconomicExecutionEvent`` / ``EconomicSample``
canonical payloads, so ``economic_execution_event_v1`` / ``economic_sample_v1``
identity semantics are unchanged.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    coerce,
    is_hex64,
)

AUTHORITY_KIND_BOOTSTRAP_MEASUREMENT = "BOOTSTRAP_MEASUREMENT"
PURPOSE_MEASUREMENT = "MEASUREMENT"

# -- governance constants (not caller-tunable) --------------------------------
VALID_SAMPLE_TARGET = 50
ATTEMPT_CAP = 60
MAXIMUM_CONCURRENT_MEASUREMENT = 1
MAXIMUM_OPEN_MEASUREMENT = 1
AUTOMATIC_LOOP_PERMITTED = False

# -- exit authority taxonomy (HG-BM-06 / HG-BM-06A) ---------------------------
EXIT_AUTHORITY_NORMAL_MEASUREMENT = "NORMAL_MEASUREMENT"
EXIT_AUTHORITY_PROTECTOR_SAFETY = "PROTECTOR_SAFETY"
EXIT_AUTHORITY_OPERATIONAL_EMERGENCY = "OPERATIONAL_EMERGENCY"
EXIT_AUTHORITIES = (
    EXIT_AUTHORITY_NORMAL_MEASUREMENT,
    EXIT_AUTHORITY_PROTECTOR_SAFETY,
    EXIT_AUTHORITY_OPERATIONAL_EMERGENCY,
)

# -- measurement lifecycle states (only the authorization-half is new) --------
MEASUREMENT_STATES = (
    "AUTHORIZED",
    "READY",
    "ENTRY_PENDING_APPROVAL",
    "ENTRY_EXECUTED",
    "POSITION_OPEN",
    "EXIT_PENDING_APPROVAL",
    "EXIT_EXECUTED",
    "SAMPLE_EVALUATION",
    "COMPLETE",
    "EXCLUDE",
    "INVALID",
    "FAIL",
    "BLOCK",
)

AUTHORIZATION_STATUS_ACTIVE = "ACTIVE"
AUTHORIZATION_STATUS_NOT_YET_EFFECTIVE = "NOT_YET_EFFECTIVE"
AUTHORIZATION_STATUS_EXPIRED = "EXPIRED"
AUTHORIZATION_STATUS_REVOKED = "REVOKED"

# -- fail-closed guard reason codes -------------------------------------------
REASON_AUTHORIZATION_MISSING = "AUTHORIZATION_MISSING"
REASON_AUTHORIZATION_REVOKED = "AUTHORIZATION_REVOKED"
REASON_AUTHORIZATION_EXPIRED = "AUTHORIZATION_EXPIRED"
REASON_AUTHORIZATION_NOT_YET_EFFECTIVE = "AUTHORIZATION_NOT_YET_EFFECTIVE"
REASON_SYMBOL_NOT_ALLOWED = "SYMBOL_NOT_ALLOWED"
REASON_WINDOW_NOT_ACTIVE = "WINDOW_NOT_ACTIVE"
REASON_WINDOW_EXPIRED = "WINDOW_EXPIRED"
REASON_NOTIONAL_REQUIRED = "NOTIONAL_REQUIRED"
REASON_NOTIONAL_EXCEEDS_SCOPE = "NOTIONAL_EXCEEDS_SCOPE"
REASON_CAPITAL_EXCEEDS_SCOPE = "CAPITAL_EXCEEDS_SCOPE"
REASON_ATTEMPT_CAP_REACHED = "ATTEMPT_CAP_REACHED"
REASON_VALID_SAMPLE_TARGET_REACHED = "VALID_SAMPLE_TARGET_REACHED"
REASON_OPEN_MEASUREMENT_EXISTS = "OPEN_MEASUREMENT_EXISTS"
REASON_AUTO_CLOSE_REDUCE_NOT_DISABLED = "AUTO_CLOSE_REDUCE_NOT_DISABLED"
REASON_EXIT_AUTHORITY_NOT_NORMAL = "EXIT_AUTHORITY_NOT_NORMAL"
REASON_MEASUREMENT_NOT_FOUND = "MEASUREMENT_NOT_FOUND"
REASON_MEASUREMENT_ALREADY_CLOSED = "MEASUREMENT_ALREADY_CLOSED"
REASON_HITL_APPROVAL_NOT_CREATED = "HITL_APPROVAL_NOT_CREATED"
REASON_SAFETY_EXIT_EXCLUDED = "SAFETY_EXIT_EXCLUDED_FROM_VALID_N"


def _canonical_json(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _fingerprint(payload: dict[str, Any]) -> str:
    import hashlib

    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


class BootstrapMeasurementError(RuntimeError):
    """Contract / runtime violation in the Bootstrap Measurement plane."""


class MeasurementScope(BaseModel):
    """The authorization scope. Every field is REQUIRED; nothing is inferred."""

    model_config = ConfigDict(frozen=True)

    maximum_notional: Decimal
    maximum_capital: Decimal
    window_start: str
    window_end: str
    symbol_allowlist: tuple[str, ...]

    @field_validator("maximum_notional", "maximum_capital", mode="before")
    @classmethod
    def _positive_decimal(cls, value: Any) -> Any:
        if value is None or value == "":
            raise ValueError("scope bounds must be present (no unbounded default)")
        if isinstance(value, float):
            raise ValueError("scope bounds must be Decimal or decimal string, not float")
        return value

    @field_validator("maximum_notional", "maximum_capital")
    @classmethod
    def _finite_positive(cls, value: Decimal) -> Decimal:
        if not value.is_finite() or value <= 0:
            raise ValueError("scope bounds must be positive finite decimals")
        return value

    @field_validator("window_start", "window_end", mode="before")
    @classmethod
    def _ts(cls, value: Any) -> str:
        if value is None or value == "":
            raise ValueError("measurement window bounds are required")
        return coerce(canonical_timestamp, value, field="window")

    @field_validator("symbol_allowlist", mode="before")
    @classmethod
    def _allowlist(cls, value: Any) -> tuple[str, ...]:
        if not value:
            raise ValueError("symbol_allowlist must be non-empty (no 'all symbols')")
        return tuple(
            coerce(canonical_identifier, item, field="symbol_allowlist")
            for item in value
        )

    @model_validator(mode="after")
    def _window_order(self) -> "MeasurementScope":
        if self.window_start >= self.window_end:
            raise ValueError("window_start must be strictly before window_end")
        return self

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": "bootstrap_measurement_scope_v1",
            "maximum_notional": str(self.maximum_notional),
            "maximum_capital": str(self.maximum_capital),
            "window_start": self.window_start,
            "window_end": self.window_end,
            "symbol_allowlist": list(self.symbol_allowlist),
        }

    @property
    def scope_fingerprint(self) -> str:
        return _fingerprint(self.canonical_payload())


class MeasurementAuthorization(BaseModel):
    """One Human authorization to measure. Never created by code on its own."""

    model_config = ConfigDict(frozen=True)

    authorization_id: str
    authorizing_human: str
    authority_kind: str = AUTHORITY_KIND_BOOTSTRAP_MEASUREMENT
    purpose: str = PURPOSE_MEASUREMENT
    issued_at: str
    expires_at: str
    revoked_at: str = ""
    scope: MeasurementScope
    measurement_procedure_identity: str
    #: Research Unit binding required by HG-BM-04 (the authorization must name
    #: the unit it authorizes). Additive: an empty value keeps older
    #: constructions valid; a non-empty value must be a canonical identifier.
    research_unit_ref: str = ""
    # governance constants: a caller that tries to raise them fails closed
    valid_sample_target: int = VALID_SAMPLE_TARGET
    attempt_cap: int = ATTEMPT_CAP
    maximum_concurrent_measurement: int = MAXIMUM_CONCURRENT_MEASUREMENT
    maximum_open_measurement: int = MAXIMUM_OPEN_MEASUREMENT

    @field_validator("authority_kind")
    @classmethod
    def _authority_kind(cls, value: str) -> str:
        if value != AUTHORITY_KIND_BOOTSTRAP_MEASUREMENT:
            raise ValueError(
                f"authority_kind must be {AUTHORITY_KIND_BOOTSTRAP_MEASUREMENT}"
            )
        return value

    @field_validator("purpose")
    @classmethod
    def _purpose(cls, value: str) -> str:
        if value != PURPOSE_MEASUREMENT:
            raise ValueError(f"purpose must be {PURPOSE_MEASUREMENT}")
        return value

    @field_validator("valid_sample_target")
    @classmethod
    def _target(cls, value: int) -> int:
        if int(value) != VALID_SAMPLE_TARGET:
            raise ValueError(
                f"valid_sample_target is governance-frozen at {VALID_SAMPLE_TARGET}"
            )
        return int(value)

    @field_validator("attempt_cap")
    @classmethod
    def _cap(cls, value: int) -> int:
        if int(value) != ATTEMPT_CAP:
            raise ValueError(f"attempt_cap is governance-frozen at {ATTEMPT_CAP}")
        return int(value)

    @field_validator("maximum_concurrent_measurement")
    @classmethod
    def _concurrent(cls, value: int) -> int:
        if int(value) != MAXIMUM_CONCURRENT_MEASUREMENT:
            raise ValueError("maximum_concurrent_measurement is frozen at 1")
        return int(value)

    @field_validator("maximum_open_measurement")
    @classmethod
    def _open(cls, value: int) -> int:
        if int(value) != MAXIMUM_OPEN_MEASUREMENT:
            raise ValueError("maximum_open_measurement is frozen at 1")
        return int(value)

    @field_validator("authorization_id", "authorizing_human", "measurement_procedure_identity")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value or not str(value).strip():
            raise ValueError("identity fields must be non-empty")
        return str(value)

    @field_validator("issued_at", "expires_at", "revoked_at", mode="before")
    @classmethod
    def _timestamps(cls, value: Any) -> str:
        if value is None or value == "":
            return ""
        return coerce(canonical_timestamp, value, field="authorization timestamp")

    @field_validator("research_unit_ref", mode="before")
    @classmethod
    def _unit_ref(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_identifier, value, field="research_unit_ref")

    @model_validator(mode="after")
    def _ordering(self) -> "MeasurementAuthorization":
        if not self.issued_at or not self.expires_at:
            raise ValueError("issued_at and expires_at are required")
        if self.issued_at >= self.expires_at:
            raise ValueError("issued_at must be strictly before expires_at")
        return self

    # -- derived ---------------------------------------------------------------

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": "bootstrap_measurement_authorization_v1",
            "authorization_id": self.authorization_id,
            "authorizing_human": self.authorizing_human,
            "authority_kind": self.authority_kind,
            "purpose": self.purpose,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "revoked_at": self.revoked_at,
            "scope": self.scope.canonical_payload(),
            "measurement_procedure_identity": self.measurement_procedure_identity,
            "research_unit_ref": self.research_unit_ref,
            "valid_sample_target": self.valid_sample_target,
            "attempt_cap": self.attempt_cap,
            "maximum_concurrent_measurement": self.maximum_concurrent_measurement,
            "maximum_open_measurement": self.maximum_open_measurement,
        }

    @property
    def authorization_fingerprint(self) -> str:
        return _fingerprint(self.canonical_payload())

    def status(self, now: datetime | None = None) -> str:
        moment = now or datetime.now(timezone.utc)
        if moment.tzinfo is None or moment.utcoffset() is None:
            raise BootstrapMeasurementError("AUTHORIZATION_NOW_NAIVE")
        stamp = moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
        if self.revoked_at:
            return AUTHORIZATION_STATUS_REVOKED
        if stamp < self.issued_at:
            return AUTHORIZATION_STATUS_NOT_YET_EFFECTIVE
        if stamp > self.expires_at:
            return AUTHORIZATION_STATUS_EXPIRED
        return AUTHORIZATION_STATUS_ACTIVE

    def allows_symbol(self, symbol: str) -> bool:
        return str(symbol) in set(self.scope.symbol_allowlist)

    def window_contains(self, now: datetime | None = None) -> bool:
        moment = now or datetime.now(timezone.utc)
        stamp = moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
        return self.scope.window_start <= stamp <= self.scope.window_end


def assert_governance_constants() -> None:
    """Fail-closed self-check of the frozen constants (no side effects)."""
    if VALID_SAMPLE_TARGET != 50:
        raise BootstrapMeasurementError("VALID_SAMPLE_TARGET_CHANGED")
    if ATTEMPT_CAP != 60:
        raise BootstrapMeasurementError("ATTEMPT_CAP_CHANGED")
    if MAXIMUM_CONCURRENT_MEASUREMENT != 1 or MAXIMUM_OPEN_MEASUREMENT != 1:
        raise BootstrapMeasurementError("MEASUREMENT_CONCURRENCY_CHANGED")
    if AUTOMATIC_LOOP_PERMITTED:
        raise BootstrapMeasurementError("AUTOMATIC_LOOP_PERMITTED_CHANGED")


def is_hex64_or_empty(value: str) -> bool:
    return (not value) or is_hex64(value)
