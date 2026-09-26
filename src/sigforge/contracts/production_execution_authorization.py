"""D7 — ProductionExecutionAuthorization (canonical contract).

Semantic source of truth:
``docs/governance/2026-09-26-production-execution-authorization-decision.md``
(decision_id ``HG-D7-PRODUCTION-EXECUTION-AUTHORIZATION-001``).

One authorization binds exactly one ``StrategyDecision`` (Model A) and carries a
bounded, single-attempt, human-approved real-execution allowance:

```text
Production Execution Authorization  1 : 1  StrategyDecision
StrategyDecision                    1 : 1  canonical TradeIntent
canonical TradeIntent               1 : 1  at most one execution attempt
```

Identity follows the repository's established split (see
``ProductionStrategyRecord``): ``authorization_id`` is the content-addressed
identity of the *allowed scope*, while ``authorization_fingerprint`` protects the
whole record including its stored lifecycle ``status``. A revocation is an
append-only superseding record with the SAME ``authorization_id`` and a
different fingerprint — the original record is never rewritten.

Derived states (never stored, computed by the verifier):
``NOT_YET_EFFECTIVE`` · ``VALID`` · ``EXPIRED`` · ``REVOKED``.
Suspended / auto-renewed / auto-recovered states do not exist (D7 §17-§19).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_identifier,
    coerce,
    fingerprint,
    is_hex64,
)

AUTHORIZATION_IDENTITY_TARGET = "production_execution_authorization_identity_v1"
AUTHORIZATION_FINGERPRINT_TARGET = "production_execution_authorization_v1"

STATUS_APPROVED = "APPROVED"
STATUS_REVOKED = "REVOKED"

STATE_NOT_YET_EFFECTIVE = "NOT_YET_EFFECTIVE"
STATE_VALID = "VALID"
STATE_EXPIRED = "EXPIRED"
STATE_REVOKED = "REVOKED"

VENUE_BINANCE_FUTURES = "BINANCE_FUTURES"


class ProductionExecutionAuthorizationError(RuntimeError):
    """Fail-closed authorization contract / state error."""


class RiskScope(BaseModel):
    """Upper bounds the authorization allows (never a second risk engine)."""

    model_config = ConfigDict(frozen=True)

    maximum_position: Decimal = Field(gt=Decimal("0"))
    maximum_leverage: int = Field(ge=1)
    maximum_loss_usdt: Decimal = Field(gt=Decimal("0"))
    protection_required: bool = True

    @field_validator("maximum_position", "maximum_loss_usdt", mode="before")
    @classmethod
    def _decimal(cls, value: Any) -> Any:
        if isinstance(value, float):
            raise ValueError("float is not allowed for risk bounds; use Decimal or a decimal string")
        return value

    def canonical_payload(self) -> dict[str, Any]:
        return {
            "maximum_position": canonical_decimal(
                self.maximum_position, field="risk_scope.maximum_position"
            ),
            "maximum_leverage": int(self.maximum_leverage),
            "maximum_loss_usdt": canonical_decimal(
                self.maximum_loss_usdt, field="risk_scope.maximum_loss_usdt"
            ),
            "protection_required": bool(self.protection_required),
        }


class ProductionExecutionAuthorization(BaseModel):
    """One human-approved, scope-bounded production execution authorization."""

    model_config = ConfigDict(frozen=True)

    # -- identity ------------------------------------------------------------
    authorization_id: str = ""
    authorization_fingerprint: str = ""

    # -- approval provenance (D7 §2 item 2) ----------------------------------
    approved_by: str
    approved_at_utc: datetime
    provenance: str

    # -- strategy binding (D7 §2 items 4-5) ----------------------------------
    strategy_identity: str
    strategy_version: str
    strategy_definition_fingerprint: str
    strategy_decision_id: str
    authority_id: str
    certification_decision_ref: str
    candidate_id: str

    # -- scope (D7 §2 items 6-12) --------------------------------------------
    symbol: str
    venue: str = VENUE_BINANCE_FUTURES
    account_scope: str
    maximum_notional: Decimal = Field(gt=Decimal("0"))
    maximum_capital: Decimal = Field(gt=Decimal("0"))
    risk_scope: RiskScope
    valid_from: datetime
    valid_until: datetime
    attempt_cap: int = Field(default=1, ge=1)

    # -- stored lifecycle (D7 §2 items 15-16) --------------------------------
    status: Literal["APPROVED", "REVOKED"] = STATUS_APPROVED
    revoked_by: str = ""
    revoked_at_utc: datetime | None = None
    revocation_reason: str = ""

    @field_validator(
        "approved_by",
        "provenance",
        "strategy_identity",
        "strategy_version",
        "strategy_decision_id",
        "authority_id",
        "certification_decision_ref",
        "candidate_id",
        "symbol",
        "venue",
        "account_scope",
        "revoked_by",
        "revocation_reason",
        mode="before",
    )
    @classmethod
    def _text(cls, value: Any) -> str:
        if value in (None, ""):
            return ""
        return coerce(canonical_identifier, value, field="production_execution_authorization")

    @field_validator("strategy_definition_fingerprint", mode="before")
    @classmethod
    def _definition_fingerprint(cls, value: Any) -> str:
        text = str(value or "")
        if not is_hex64(text):
            raise ValueError("strategy_definition_fingerprint must be a 64-char lowercase hex sha256")
        return text

    @field_validator("maximum_notional", "maximum_capital", mode="before")
    @classmethod
    def _decimal(cls, value: Any) -> Any:
        if isinstance(value, float):
            raise ValueError("float is not allowed for capital bounds; use Decimal or a decimal string")
        return value

    @field_validator("approved_at_utc", "valid_from", "valid_until", "revoked_at_utc", mode="before")
    @classmethod
    def _aware(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except Exception as exc:  # noqa: BLE001 - malformed timestamp fails closed
                raise ValueError("timestamps must be ISO-8601 UTC") from exc
        if (
            isinstance(value, datetime)
            and value.tzinfo is not None
            and value.utcoffset() is not None
        ):
            return value.astimezone(timezone.utc)
        raise ValueError("timestamps must be timezone-aware (UTC)")

    @model_validator(mode="after")
    def _consistency(self) -> "ProductionExecutionAuthorization":
        required = (
            "approved_by",
            "provenance",
            "strategy_identity",
            "strategy_version",
            "strategy_decision_id",
            "authority_id",
            "certification_decision_ref",
            "candidate_id",
            "symbol",
            "venue",
            "account_scope",
        )
        missing = [name for name in required if not getattr(self, name)]
        if missing:
            raise ValueError(
                "AUTHORIZATION_REQUIRED_FIELDS_MISSING:" + ",".join(sorted(missing))
            )
        if not is_hex64(self.strategy_decision_id):
            raise ValueError("strategy_decision_id must be a 64-char lowercase hex sha256")
        if self.venue != VENUE_BINANCE_FUTURES:
            raise ValueError(f"venue must be {VENUE_BINANCE_FUTURES}")
        if self.valid_from >= self.valid_until:
            raise ValueError("AUTHORIZATION_WINDOW_INVERTED")
        if self.approved_at_utc > self.valid_until:
            raise ValueError("AUTHORIZATION_APPROVED_AFTER_EXPIRY")
        if self.status == STATUS_REVOKED:
            if not self.revoked_by or self.revoked_at_utc is None:
                raise ValueError("AUTHORIZATION_REVOCATION_PROVENANCE_MISSING")
        elif self.revoked_by or self.revoked_at_utc is not None:
            raise ValueError("AUTHORIZATION_REVOCATION_FIELDS_WITHOUT_REVOKED_STATUS")
        expected_id = self.compute_authorization_id()
        if self.authorization_id and self.authorization_id != expected_id:
            raise ValueError("AUTHORIZATION_ID_TAMPERED")
        object.__setattr__(self, "authorization_id", expected_id)
        expected_fingerprint = self.compute_authorization_fingerprint()
        if (
            self.authorization_fingerprint
            and self.authorization_fingerprint != expected_fingerprint
        ):
            raise ValueError("AUTHORIZATION_FINGERPRINT_TAMPERED")
        object.__setattr__(self, "authorization_fingerprint", expected_fingerprint)
        return self

    # -- identity ------------------------------------------------------------

    def identity_payload(self) -> dict[str, Any]:
        """The allowed scope: everything except lifecycle/approval-time metadata."""

        return {
            "fingerprint_target": AUTHORIZATION_IDENTITY_TARGET,
            "strategy_identity": self.strategy_identity,
            "strategy_version": self.strategy_version,
            "strategy_definition_fingerprint": self.strategy_definition_fingerprint,
            "strategy_decision_id": self.strategy_decision_id,
            "authority_id": self.authority_id,
            "certification_decision_ref": self.certification_decision_ref,
            "candidate_id": self.candidate_id,
            "symbol": self.symbol,
            "venue": self.venue,
            "account_scope": self.account_scope,
            "maximum_notional": canonical_decimal(
                self.maximum_notional, field="maximum_notional"
            ),
            "maximum_capital": canonical_decimal(
                self.maximum_capital, field="maximum_capital"
            ),
            "risk_scope": self.risk_scope.canonical_payload(),
            "valid_from": _utc_text(self.valid_from),
            "valid_until": _utc_text(self.valid_until),
            "attempt_cap": int(self.attempt_cap),
        }

    def compute_authorization_id(self) -> str:
        return fingerprint(self.identity_payload())

    def canonical_payload(self) -> dict[str, Any]:
        """Full record identity: allowed scope + approval + stored lifecycle."""

        return {
            "fingerprint_target": AUTHORIZATION_FINGERPRINT_TARGET,
            "authorization_id": self.compute_authorization_id(),
            "approved_by": self.approved_by,
            "approved_at_utc": _utc_text(self.approved_at_utc),
            "provenance": self.provenance,
            **self.identity_payload(),
            "status": self.status,
            "revoked_by": self.revoked_by,
            "revoked_at_utc": (
                _utc_text(self.revoked_at_utc) if self.revoked_at_utc else ""
            ),
            "revocation_reason": self.revocation_reason,
        }

    def compute_authorization_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())

    # -- derived -------------------------------------------------------------

    @property
    def execution_window(self) -> tuple[datetime, datetime]:
        """D7 §2 item 12: [valid_from, valid_until) — never a second time source."""

        return (self.valid_from, self.valid_until)

    def to_document(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    @classmethod
    def from_document(cls, document: dict[str, Any]) -> "ProductionExecutionAuthorization":
        return cls.model_validate(document)


def _utc_text(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ProductionExecutionAuthorizationError("AUTHORIZATION_TIMESTAMP_NAIVE")
    return value.astimezone(timezone.utc).isoformat()


def evaluate_authorization_state(
    record: ProductionExecutionAuthorization,
    now: datetime | None = None,
) -> str:
    """THE canonical lifecycle rule (single authority, UTC, fail-closed)."""

    if record.authorization_id != record.compute_authorization_id():
        raise ProductionExecutionAuthorizationError("AUTHORIZATION_ID_TAMPERED")
    if record.authorization_fingerprint != record.compute_authorization_fingerprint():
        raise ProductionExecutionAuthorizationError("AUTHORIZATION_FINGERPRINT_TAMPERED")
    if record.status == STATUS_REVOKED:
        return STATE_REVOKED
    if record.status != STATUS_APPROVED:
        raise ProductionExecutionAuthorizationError("AUTHORIZATION_STATUS_UNKNOWN")
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ProductionExecutionAuthorizationError("AUTHORIZATION_NOW_NAIVE")
    moment = moment.astimezone(timezone.utc)
    if moment < record.valid_from:
        return STATE_NOT_YET_EFFECTIVE
    if moment >= record.valid_until:
        return STATE_EXPIRED
    return STATE_VALID
