from __future__ import annotations

from decimal import Decimal

from sigforge.application.strategy_engine.contract import (
    EconomicOpportunityContext,
    MarketContext,
    ResearchAlphaContext,
    RiskContext,
    StrategyAction,
    StrategyContext,
    StrategyDecision,
    StrategyRejectionReason,
)
from sigforge.application.strategy_engine.engine import StrategyEngine
from sigforge.layer7_evolution.alpha.strategy_candidate import StrategyCandidate


def evaluate_strategy_authority(
    *,
    candidate: StrategyCandidate | None,
    market: MarketContext,
    risk: RiskContext,
    engine: StrategyEngine | None = None,
    risk_budget_pct: Decimal | None = None,
    stop_distance_pct: Decimal | None = None,
    take_profit_pct: Decimal | None = None,
) -> StrategyDecision:
    """Normal production strategy authority: candidate -> StrategyEngine."""
    if candidate is None:
        return StrategyDecision(
            action=StrategyAction.REJECT,
            decision_reason="no certified economic opportunity",
            rejection_reason=StrategyRejectionReason.CERTIFICATION_REQUIRED,
        )

    opportunity = EconomicOpportunityContext(
        candidate_id=candidate.candidate_id,
        certification_status=candidate.status.value if candidate.status else None,
        ci_low_bps=candidate.net_ci_low_bps,
        ci_high_bps=candidate.net_ci_high_bps,
        net_edge_bps=candidate.expected_net_edge_bps,
        sample_count=candidate.sample_count,
        scope_symbol=candidate.symbol,
        scope_horizon=candidate.horizon,
        scope_regime=candidate.regime_scope,
        scope_direction=candidate.direction,
        evidence_id=candidate.evidence_id,
        risk_budget_pct=risk_budget_pct,
        stop_distance_pct=stop_distance_pct,
        take_profit_pct=take_profit_pct,
    )
    research = ResearchAlphaContext(
        expected_gross_edge_bps=candidate.expected_gross_edge_bps,
        expected_cost_bps=candidate.expected_cost_bps,
        expected_net_edge_bps=candidate.expected_net_edge_bps,
        horizon=candidate.horizon,
        model_version=candidate.model_version,
        feature_version=candidate.feature_version,
        evidence_ref=candidate.evidence_id,
        confidence=candidate.confidence,
    )
    context = StrategyContext(
        market=market,
        research=research,
        opportunity=opportunity,
        risk=risk,
        strategy_id=candidate.strategy_id,
    )
    return (engine or StrategyEngine()).decide(context)
