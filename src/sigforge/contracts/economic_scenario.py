"""M14-B1 E1: explicit versioned EconomicScenario (Human APPROVED Option A)."""
from __future__ import annotations
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, ConfigDict, field_validator
from sigforge.contracts.canonical_serialization import canonical_decimal, canonical_identifier, coerce, fingerprint
FINGERPRINT_TARGET = "economic_scenario_v1"
SCENARIO_VERSION_DEFAULT = "scenario-v1"
class EconomicScenario(BaseModel):
    model_config = ConfigDict(frozen=True)
    scenario_id: str = "tca-conservative-v1"
    scenario_version: str = SCENARIO_VERSION_DEFAULT
    venue: str = "BINANCE"
    symbol_scope: str = "BTC/USDT"
    market_type: str = "futures"
    direction_scope: str = "long"
    fee_bps: Decimal | None = None
    spread_bps: Decimal | None = None
    slippage_bps: Decimal | None = None
    impact_bps: Decimal | None = None
    funding_bps: Decimal | None = None
    precision_bps: Decimal | None = None
    position_size_ref: str = ""
    holding_period_bars: int | None = None
    turnover_assumption: str = ""
    cost_provenance: str = "CONSERVATIVE_MODEL"
    source_class: str = "CONSERVATIVE_MODEL"
    policy_ref: str = "PRODUCTION_MIN_EDGE_BPS"
    policy_version: str = "v1"
    @field_validator("scenario_id", "scenario_version", "venue", "symbol_scope", mode="before")
    @classmethod
    def _ids(cls, value: Any) -> str:
        return coerce(canonical_identifier, value, field="economic_scenario")
    def canonical_payload(self) -> dict[str, Any]:
        from sigforge.contracts.economic_model import _COST_FIELDS
        costs = {}
        for n in _COST_FIELDS:
            v = getattr(self, n)
            costs[n] = canonical_decimal(v, field=n) if isinstance(v, Decimal) else None
        return {"fingerprint_target": FINGERPRINT_TARGET, "scenario_id": self.scenario_id, "scenario_version": self.scenario_version, "venue": self.venue, "symbol_scope": self.symbol_scope, "market_type": self.market_type, "direction_scope": self.direction_scope, "costs": costs, "cost_provenance": self.cost_provenance, "source_class": self.source_class, "policy_ref": self.policy_ref, "policy_version": self.policy_version}
    @property
    def scenario_fingerprint(self) -> str:
        return fingerprint(self.canonical_payload())
def conservative_scenario(*, venue: str = "BINANCE", symbol_scope: str = "BTC/USDT") -> EconomicScenario:
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_CONSERVATIVE_TCA_BPS
    total = Decimal(str(PRODUCTION_CONSERVATIVE_TCA_BPS))
    return EconomicScenario(venue=venue, symbol_scope=symbol_scope, fee_bps=Decimal("10"), spread_bps=Decimal("1.5"), slippage_bps=Decimal("3"), impact_bps=Decimal("0.5"), funding_bps=total - Decimal("15.5"), precision_bps=Decimal("0.5"))
