"""M02 canonical EconomicModel (Human Gate APPROVED shape).

Modeled / declared only. Never execution truth. Never Research truth.
UNKNOWN (None) is never coerced to zero. 22 bps hurdle lives in
EconomicQualified policy, never in this model.
"""
from __future__ import annotations
from decimal import Decimal
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, field_validator
from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_identifier,
    coerce,
    fingerprint,
)
FINGERPRINT_TARGET: Literal["economic_model_v1"] = "economic_model_v1"
MODEL_SOURCE_CLASSES = ("CONSERVATIVE_MODEL", "MARKET_DATA", "DERIVED")
FORBIDDEN_MODEL_SOURCES = ("EXECUTION_TRUTH", "ACCOUNTING_TRUTH")
MARKET_TYPES = ("spot", "futures")
DIRECTION_SCOPES = ("long", "short", "both")
_COST_FIELDS = ("fee_bps", "spread_bps", "slippage_bps", "impact_bps", "funding_bps", "precision_bps")
class EconomicModel(BaseModel):
    model_config = ConfigDict(frozen=True)
    economic_model_id: str
    economic_model_version: str
    venue: str
    symbol: str
    market_type: str = "futures"
    direction_scope: str = "long"
    maker_taker: str | None = None
    fee_bps: Decimal | None = None
    spread_bps: Decimal | None = None
    slippage_bps: Decimal | None = None
    impact_bps: Decimal | None = None
    funding_bps: Decimal | None = None
    precision_bps: Decimal | None = None
    position_size_ref: str | None = None
    holding_period_bars: int | None = None
    turnover_assumption: str | None = None
    scenario_id: str = "base"
    cost_provenance: str = "CONSERVATIVE_MODEL"
    source_class: str = "CONSERVATIVE_MODEL"
    assumptions: dict[str, str] = {}
    policy_ref: str = ""
    policy_version: str = ""
    @field_validator("economic_model_id", "economic_model_version", "venue", "symbol", "scenario_id", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="economic_model")
    @field_validator("market_type", mode="before")
    @classmethod
    def _market(cls, value: Any) -> str:
        text = str(value).strip().lower()
        if text not in MARKET_TYPES:
            raise ValueError(f"market_type must be one of {MARKET_TYPES}")
        return text
    @field_validator("direction_scope", mode="before")
    @classmethod
    def _direction(cls, value: Any) -> str:
        text = str(value).strip().lower()
        if text not in DIRECTION_SCOPES:
            raise ValueError(f"direction_scope must be one of {DIRECTION_SCOPES}")
        return text
    @field_validator(*_COST_FIELDS, mode="before")
    @classmethod
    def _cost(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, bool):
            raise ValueError("cost components must be Decimal/str/int or None, never bool")
        if isinstance(value, float):
            raise ValueError("float is not allowed for cost; use Decimal or decimal string")
        return value
    @field_validator("source_class", "cost_provenance", mode="before")
    @classmethod
    def _source(cls, value: Any) -> str:
        text = str(value).strip()
        if text in FORBIDDEN_MODEL_SOURCES:
            raise ValueError(f"EconomicModel source must never be execution/accounting truth: {text}")
        return text
    @property
    def total_cost_bps(self) -> Decimal | None:
        comps = [getattr(self, n) for n in _COST_FIELDS]
        if any(c is None for c in comps):
            return None
        total: Decimal = sum(comps)
        return total
    def canonical_payload(self) -> dict[str, Any]:
        costs = {}
        for n in _COST_FIELDS:
            v = getattr(self, n)
            costs[n] = canonical_decimal(v, field=n) if isinstance(v, Decimal) else None
        return {
            "fingerprint_target": FINGERPRINT_TARGET,
            "economic_model_id": self.economic_model_id,
            "economic_model_version": self.economic_model_version,
            "venue": self.venue,
            "symbol": self.symbol,
            "market_type": self.market_type,
            "direction_scope": self.direction_scope,
            "costs": costs,
            "scenario_id": self.scenario_id,
            "cost_provenance": self.cost_provenance,
            "source_class": self.source_class,
        }
    @property
    def economic_model_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())
