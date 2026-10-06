"""M02 canonical EconomicQualified (Human Gate APPROVED shape)."""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal
from sigforge.contracts.economic_model import EconomicModel
VERDICTS = ("PASS", "FAIL", "UNKNOWN", "INSUFFICIENT")
@dataclass(frozen=True)
class EconomicQualified:
    verdict: str
    economic_model_id: str
    economic_model_version: str
    economic_model_fingerprint: str
    venue: str
    symbol: str
    scenario_id: str
    cost_provenance: str
    source_class: str
    policy_ref: str
    policy_version: str
    hurdle_ref: str
    hurdle_bps: Decimal | None
    evidence_ref: str
    net_edge_bps: Decimal | None
    net_ci_low_bps: Decimal | None
    net_ci_high_bps: Decimal | None
    validation_scope: str
    reason_codes: tuple[str, ...] = ()
def derive_economic_qualified(*, model: EconomicModel, gross_edge_bps: Decimal | None, gross_ci_low_bps: Decimal | None, gross_ci_high_bps: Decimal | None, evidence_ref: str = "", hurdle_ref: str = "PRODUCTION_MIN_EDGE_BPS", hurdle_bps: Decimal | None = Decimal("22"), policy_ref: str = "", policy_version: str = "", validation_scope: str = "", sizing_ref: str = "", holding_period_bars: int | None = None) -> EconomicQualified:
    base = dict(
        economic_model_id=model.economic_model_id,
        economic_model_version=model.economic_model_version,
        economic_model_fingerprint=model.economic_model_fingerprint,
        venue=model.venue,
        symbol=model.symbol,
        scenario_id=model.scenario_id,
        cost_provenance=model.cost_provenance,
        source_class=model.source_class,
        policy_ref=policy_ref or model.policy_ref,
        policy_version=policy_version or model.policy_version,
        hurdle_ref=hurdle_ref,
        hurdle_bps=hurdle_bps,
        evidence_ref=evidence_ref,
        validation_scope=validation_scope,
    )
    if not evidence_ref or model.total_cost_bps is None or gross_edge_bps is None or gross_ci_low_bps is None or gross_ci_high_bps is None or hurdle_bps is None:
        return EconomicQualified(verdict="UNKNOWN" if evidence_ref else "INSUFFICIENT", net_edge_bps=None, net_ci_low_bps=None, net_ci_high_bps=None, reason_codes=("ECONOMIC_UNKNOWN_COST",), **base)
    cost = model.total_cost_bps
    net = gross_edge_bps - cost
    low = gross_ci_low_bps - cost
    high = gross_ci_high_bps - cost
    ok = net > 0 and low >= hurdle_bps
    return EconomicQualified(verdict="PASS" if ok else "FAIL", net_edge_bps=net, net_ci_low_bps=low, net_ci_high_bps=high, reason_codes=() if ok else ("ECONOMIC_HURDLE_MISSED",), **base)
