from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import (
    EconomicOpportunityContext,
    MarketContext,
    ResearchAlphaContext,
    RiskContext,
    StrategyContext,
)


class LegacyPortfolioDecisionAdapter:
    """Map a legacy PortfolioManagerAgent TradeDecision into StrategyContext.

    This adapter is explicitly LEGACY_UNVALIDATED / NOT_CERTIFIED /
    NOT_PRODUCTION_AUTHORITY. It never fabricates evidence or certification,
    so the StrategyEngine must reject its output until real alpha/certification
    is provided.
    """

    legacy_status = "LEGACY_UNVALIDATED"
    certification_status = None

    def to_strategy_context(self, decision) -> StrategyContext:
        direction = "long" if "short" not in str(getattr(decision, "action", "")) else "short"
        return StrategyContext(
            market=MarketContext(
                symbol=decision.symbol,
                timestamp=datetime.now(timezone.utc),
                regime=None,
            ),
            research=ResearchAlphaContext(
                probability=Decimal(str(decision.confidence)),
                confidence=Decimal(str(decision.confidence)),
                expected_gross_edge_bps=None,
                expected_cost_bps=None,
                expected_net_edge_bps=None,
                horizon=None,
                evidence_ref=None,
            ),
            opportunity=EconomicOpportunityContext(
                candidate_id=None,
                certification_status=None,
                scope_symbol=decision.symbol,
                scope_direction=direction,
                evidence_id=None,
            ),
            risk=RiskContext(equity_usdt=Decimal("0")),
        )
