"""Frozen-Zone-independent contracts for Binance USDⓈ-M measurement.

These models describe observed/declarative facts only.  They do not submit
orders, mutate production state, or promote any governance flag.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from sigforge.contracts.canonical_serialization import is_hex64


class ProvenanceClass(str, Enum):
    DECLARED = "DECLARED"
    OBSERVED = "OBSERVED"
    DERIVED = "DERIVED"
    UNKNOWN = "UNKNOWN"


#: Governed venue floors (exchange minimum notional per USDⓈ-M contract). The
#: values are a governance constant, not a caller choice: a filter below its
#: floor is rejected at construction time.
GOVERNED_MIN_NOTIONAL: dict[str, Decimal] = {
    "BTCUSDT": Decimal("50"),
    "ETHUSDT": Decimal("20"),
    # HG-1 Human Decision 2026-09-25: SOLUSDT floor = fresh Binance mainnet
    # exchangeInfo MIN_NOTIONAL observation (5 USDT), approved for inclusion
    # under the same Gate-1 governed-venue-floor semantics as BTC/ETH.
    "SOLUSDT": Decimal("5"),
}

#: Single source of truth for the supported USDⓈ-M measurement symbols: a symbol
#: is supported exactly when it carries a governed venue floor.
SUPPORTED_FUTURES_SYMBOLS: frozenset[str] = frozenset(GOVERNED_MIN_NOTIONAL)

#: The default research universe of a measurement identity (Gate 1: BTC/ETH).
#: Deliberately NOT the same thing as :data:`SUPPORTED_FUTURES_SYMBOLS`: a symbol
#: may be *governed/supportable* (it has a venue floor and may be authorized by a
#: declaration) without joining every unit's default universe.  The historical
#: Gate-1 universe is never widened by adding a governed floor.
DEFAULT_RESEARCH_UNIVERSE: tuple[str, ...] = ("BTCUSDT", "ETHUSDT")


class ProvenanceFact(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    value: Any = None
    classification: ProvenanceClass
    source: str = ""

    @model_validator(mode="after")
    def _unknown_is_explicit(self) -> "ProvenanceFact":
        if self.classification == ProvenanceClass.UNKNOWN and self.value is not None:
            raise ValueError("UNKNOWN provenance cannot carry a value")
        if self.classification != ProvenanceClass.UNKNOWN and self.value is None:
            raise ValueError("known provenance requires a value")
        return self

    @classmethod
    def unknown(cls, *, source: str = "") -> "ProvenanceFact":
        return cls(classification=ProvenanceClass.UNKNOWN, source=source)


def _decimal(value: Any) -> Decimal:
    if isinstance(value, float):
        raise ValueError("FLOAT_NOT_ALLOWED")
    result = value if isinstance(value, Decimal) else Decimal(str(value))
    if not result.is_finite():
        raise ValueError("DECIMAL_MUST_BE_FINITE")
    return result


class VenueFilter(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    symbol: str
    min_notional: Decimal
    min_qty: Decimal
    qty_step: Decimal
    status: str = "TRADING"

    @field_validator("min_notional", "min_qty", "qty_step", mode="before")
    @classmethod
    def _numbers(cls, value: Any) -> Decimal:
        return _decimal(value)

    @field_validator("symbol", mode="before")
    @classmethod
    def _symbol(cls, value: Any) -> str:
        symbol = str(value).upper().replace("/", "")
        if symbol not in SUPPORTED_FUTURES_SYMBOLS:
            raise ValueError("UNSUPPORTED_FUTURES_SYMBOL")
        return symbol

    @model_validator(mode="after")
    def _positive(self) -> "VenueFilter":
        if self.min_notional <= 0 or self.min_qty <= 0 or self.qty_step <= 0:
            raise ValueError("VENUE_FILTER_VALUES_MUST_BE_POSITIVE")
        floor = GOVERNED_MIN_NOTIONAL[self.symbol]
        if self.min_notional < floor:
            raise ValueError(f"{self.symbol}_MIN_NOTIONAL_BELOW_GOVERNED_FLOOR")
        return self

    def accepts(self, *, quantity: Decimal, notional: Decimal) -> bool:
        if quantity < self.min_qty or notional < self.min_notional:
            return False
        units = quantity / self.qty_step
        return units == units.to_integral_value()


class FuturesScope(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    venue: str = "binance"
    market_type: str = "USDT-M_FUTURES"
    settlement_asset: str = "USDT"
    symbols: tuple[str, ...] = DEFAULT_RESEARCH_UNIVERSE
    leverage: int = 20
    margin_mode: Literal["CROSS", "ISOLATED"] = "CROSS"
    position_mode: Literal["HEDGE", "ONE_WAY"] = "HEDGE"

    @field_validator("symbols", mode="before")
    @classmethod
    def _symbols(cls, value: Any) -> tuple[str, ...]:
        symbols = tuple(sorted({str(item).upper().replace("/", "") for item in value}))
        if not symbols or not set(symbols) <= SUPPORTED_FUTURES_SYMBOLS:
            raise ValueError("UNSUPPORTED_FUTURES_SYMBOL")
        return symbols

    @model_validator(mode="after")
    def _scope(self) -> "FuturesScope":
        if self.leverage < 1:
            raise ValueError("LEVERAGE_MUST_BE_POSITIVE")
        return self


class AccountSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    environment: str
    account_scope: ProvenanceFact
    credential_fingerprint: str
    futures_permission: bool
    can_trade: bool
    wallet_usdt: Decimal
    available_margin_usdt: Decimal
    position_mode: ProvenanceFact = ProvenanceFact.unknown(source="not-probed")
    margin_mode: ProvenanceFact = ProvenanceFact.unknown(source="not-probed")

    @field_validator("account_scope", mode="before")
    @classmethod
    def _scope_fact(cls, value: Any) -> ProvenanceFact:
        if value is None:
            return ProvenanceFact.unknown(source="account_scope_declaration")
        if isinstance(value, ProvenanceFact):
            return value
        return ProvenanceFact(
            value=str(value), classification=ProvenanceClass.OBSERVED, source="runtime"
        )

    @field_validator("wallet_usdt", "available_margin_usdt", mode="before")
    @classmethod
    def _balance(cls, value: Any) -> Decimal:
        return _decimal(value)


class OrderSubmission(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    client_order_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    position_side: Literal["LONG", "SHORT"]
    quantity: Decimal
    submitted_at: str

    @field_validator("quantity", mode="before")
    @classmethod
    def _quantity(cls, value: Any) -> Decimal:
        return _decimal(value)

    @model_validator(mode="after")
    def _valid(self) -> "OrderSubmission":
        if not self.client_order_id.strip() or self.quantity <= 0:
            raise ValueError("ORDER_SUBMISSION_INVALID")
        return self


class OrderAcknowledgement(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    client_order_id: str
    exchange_order_id: str
    acknowledged_at: str


class TradeFill(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fill_id: str
    order_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    position_side: Literal["LONG", "SHORT"]
    quantity: Decimal
    price: Decimal
    venue_timestamp: str
    local_timestamp: str
    commission_amount: Decimal | None = None
    commission_asset: str = ""
    arrival_bbo_observation_id: str = ""
    arrival_slippage_usdt: Decimal | None = None

    @field_validator(
        "quantity",
        "price",
        "commission_amount",
        "arrival_slippage_usdt",
        mode="before",
    )
    @classmethod
    def _numeric(cls, value: Any) -> Decimal | None:
        return None if value is None else _decimal(value)

    @model_validator(mode="after")
    def _valid(self) -> "TradeFill":
        if (
            not self.fill_id.strip()
            or not self.order_id.strip()
            or self.quantity <= 0
            or self.price <= 0
        ):
            raise ValueError("TRADE_FILL_INVALID")
        return self


class FillReconciliation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ok: bool
    fill_id: str = ""
    reasons: tuple[str, ...] = ()


class FeeProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    amount: Decimal
    asset: str
    trade_id: str
    classification: ProvenanceClass = ProvenanceClass.OBSERVED
    source: str = "REAL_EXCHANGE_FILL"

    @field_validator("amount", mode="before")
    @classmethod
    def _amount(cls, value: Any) -> Decimal:
        return _decimal(value)

    @model_validator(mode="after")
    def _valid(self) -> "FeeProvenance":
        if self.amount < 0 or not self.asset.strip() or not self.trade_id.strip():
            raise ValueError("FEE_PROVENANCE_INVALID")
        if self.classification != ProvenanceClass.OBSERVED:
            raise ValueError("FEE_PROVENANCE_MUST_BE_OBSERVED")
        return self


class FundingProvenance(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["REALIZED", "NONE_OBSERVED", "UNKNOWN"]
    entry_timestamp: str
    exit_timestamp: str
    amount_usdt: Decimal | None = None
    event_ids: tuple[str, ...] = ()
    classification: ProvenanceClass
    source: str = ""

    @field_validator("amount_usdt", mode="before")
    @classmethod
    def _amount(cls, value: Any) -> Decimal | None:
        return None if value is None else _decimal(value)

    @classmethod
    def none_observed(cls, *, entry_timestamp: str, exit_timestamp: str) -> "FundingProvenance":
        return cls(
            status="NONE_OBSERVED",
            entry_timestamp=entry_timestamp,
            exit_timestamp=exit_timestamp,
            amount_usdt=Decimal("0"),
            classification=ProvenanceClass.OBSERVED,
            source="BINANCE_REALIZED_INCOME_WINDOW",
        )

    @classmethod
    def unknown(cls, *, entry_timestamp: str, exit_timestamp: str) -> "FundingProvenance":
        return cls(
            status="UNKNOWN",
            entry_timestamp=entry_timestamp,
            exit_timestamp=exit_timestamp,
            classification=ProvenanceClass.UNKNOWN,
            source="MISSING_REALIZED_INCOME_WINDOW",
        )

    @classmethod
    def realized(
        cls,
        *,
        entry_timestamp: str,
        exit_timestamp: str,
        amount_usdt: Decimal,
        event_ids: tuple[str, ...],
    ) -> "FundingProvenance":
        if not event_ids:
            raise ValueError("REALIZED_FUNDING_REQUIRES_EVENT")
        return cls(
            status="REALIZED",
            entry_timestamp=entry_timestamp,
            exit_timestamp=exit_timestamp,
            amount_usdt=amount_usdt,
            event_ids=event_ids,
            classification=ProvenanceClass.OBSERVED,
            source="BINANCE_REALIZED_INCOME_WINDOW",
        )


class HedgeExitRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    symbol: str
    side: Literal["BUY", "SELL"]
    position_side: Literal["LONG", "SHORT"]
    quantity: Decimal
    reduce_only_semantics: bool = True


class FlatVerification(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    symbol: str
    position_side: Literal["LONG", "SHORT"]
    quantity: Decimal
    is_flat: bool
    observed_at: str

    @field_validator("quantity", mode="before")
    @classmethod
    def _quantity(cls, value: Any) -> Decimal:
        return _decimal(value)


class MeasurementIdentity(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    research_unit_ref: str
    lock_sha256: str
    dataset_identity_fingerprint: str
    hypothesis_identity_fingerprint: str

    @field_validator(
        "lock_sha256",
        "dataset_identity_fingerprint",
        "hypothesis_identity_fingerprint",
        mode="before",
    )
    @classmethod
    def _fingerprint(cls, value: Any) -> str:
        if not is_hex64(value):
            raise ValueError("IDENTITY_FINGERPRINT_INVALID")
        return str(value)

    @field_validator("research_unit_ref", mode="before")
    @classmethod
    def _research_unit(cls, value: Any) -> str:
        text = str(value).strip()
        if not text:
            raise ValueError("RESEARCH_UNIT_REF_MISSING")
        return text

    def canonical_payload(self) -> dict[str, str]:
        return {
            "research_unit_ref": self.research_unit_ref,
            "lock_sha256": self.lock_sha256,
            "dataset_identity_fingerprint": self.dataset_identity_fingerprint,
            "hypothesis_identity_fingerprint": self.hypothesis_identity_fingerprint,
        }

    @property
    def identity(self) -> str:
        payload = json.dumps(
            self.canonical_payload(), sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()
