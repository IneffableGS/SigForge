"""Economic truth production path: Research Evidence + EconomicScenario -> EconomicModel -> EconomicQualified."""
from __future__ import annotations
from decimal import Decimal
from typing import Any
from sigforge.contracts.economic_model import EconomicModel
from sigforge.contracts.economic_qualified import EconomicQualified, derive_economic_qualified
from sigforge.contracts.economic_scenario import EconomicScenario
# Layered certification standard (CHG-2026-11-012): the economic qualification only asks that
# the net CI low under the declared cost model is not negative; deflation, annualized Sharpe,
# 2x cost and capacity are judged by certification_standard. 22 bps (17 cost + 5 buffer) is a
# per-trade gross requirement, no longer a net CI hurdle here (that double-counted the cost).
NET_CI_LOW_HURDLE_REF = "NET_CI_LOW_NON_NEGATIVE"
NET_CI_LOW_HURDLE_BPS = Decimal("0")
ECONOMIC_MODEL_VERSION_DEFAULT = "v1"
def _dec(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None
def build_economic_model(*, evidence: Any, scenario: EconomicScenario, economic_model_id: str = "", economic_model_version: str = ECONOMIC_MODEL_VERSION_DEFAULT, symbol: str = "", venue: str = "") -> EconomicModel | None:
    if evidence is None or scenario is None:
        return None
    if scenario.source_class in ("EXECUTION_TRUTH", "ACCOUNTING_TRUTH"):
        return None
    model_id = str(economic_model_id or scenario.scenario_id or "").strip()
    if not model_id:
        return None
    return EconomicModel(economic_model_id=model_id, economic_model_version=economic_model_version, venue=venue or scenario.venue, symbol=symbol or scenario.symbol_scope, market_type=scenario.market_type, direction_scope=scenario.direction_scope, fee_bps=scenario.fee_bps, spread_bps=scenario.spread_bps, slippage_bps=scenario.slippage_bps, impact_bps=scenario.impact_bps, funding_bps=scenario.funding_bps, precision_bps=scenario.precision_bps, position_size_ref=scenario.position_size_ref or None, holding_period_bars=scenario.holding_period_bars, turnover_assumption=scenario.turnover_assumption or None, scenario_id=scenario.scenario_id, cost_provenance=scenario.cost_provenance, source_class=scenario.source_class, policy_ref=scenario.policy_ref, policy_version=scenario.policy_version)
def _gross(value: Any, *names: str) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, dict):
        for n in names:
            if value.get(n) is not None:
                return _dec(value.get(n))
        return None
    for n in names:
        v = getattr(value, n, None)
        if v is not None:
            return _dec(v)
    return None
def qualify_evidence(*, evidence: Any, scenario: EconomicScenario, model: EconomicModel | None = None, evidence_ref: str = "", validation_scope: str = "", symbol: str = "", venue: str = "") -> EconomicQualified | None:
    if evidence is None or scenario is None:
        return None
    gross_edge = _gross(evidence, "gross_edge_bps")
    gross_low = _gross(evidence, "gross_ci_low_bps", "research_ci_low_bps")
    gross_high = _gross(evidence, "gross_ci_high_bps", "research_ci_high_bps")
    active = model or build_economic_model(evidence=evidence, scenario=scenario, symbol=symbol, venue=venue)
    if active is None:
        return None
    return derive_economic_qualified(model=active, gross_edge_bps=gross_edge, gross_ci_low_bps=gross_low, gross_ci_high_bps=gross_high, evidence_ref=evidence_ref or str(getattr(evidence, "evidence_fingerprints", {}).get("validation_trace_id", "") or ""), hurdle_ref=NET_CI_LOW_HURDLE_REF, hurdle_bps=NET_CI_LOW_HURDLE_BPS, policy_ref=scenario.policy_ref, policy_version=scenario.policy_version, validation_scope=validation_scope)
def economic_qualified_to_artifact_payload(eq: EconomicQualified) -> dict[str, Any]:
    return {"kind": "economic_qualified", "economic_model_id": eq.economic_model_id, "economic_model_version": eq.economic_model_version, "economic_model_fingerprint": eq.economic_model_fingerprint, "venue": eq.venue, "symbol": eq.symbol, "scenario_id": eq.scenario_id, "cost_provenance": eq.cost_provenance, "source_class": eq.source_class, "policy_ref": eq.policy_ref, "policy_version": eq.policy_version, "hurdle_ref": eq.hurdle_ref, "hurdle_bps": None if eq.hurdle_bps is None else str(eq.hurdle_bps), "evidence_ref": eq.evidence_ref, "verdict": eq.verdict, "net_edge_bps": None if eq.net_edge_bps is None else str(eq.net_edge_bps), "net_ci_low_bps": None if eq.net_ci_low_bps is None else str(eq.net_ci_low_bps), "net_ci_high_bps": None if eq.net_ci_high_bps is None else str(eq.net_ci_high_bps), "validation_scope": eq.validation_scope, "reason_codes": list(eq.reason_codes)}
