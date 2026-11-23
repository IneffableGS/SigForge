from __future__ import annotations

from pydantic import BaseModel, Field

from sigforge.core.config.center import ConfigCenter
from sigforge.layer5_execution.risk.leverage_engine import ABSOLUTE_MAX_LEVERAGE


class WeeklyRebalanceLimits(BaseModel):
    """Dynamic risk constraints for the redesigned weekly rebalance strategy."""

    enabled: bool = True
    system_max_leverage: int = Field(default=ABSOLUTE_MAX_LEVERAGE, ge=1, le=ABSOLUTE_MAX_LEVERAGE)
    max_risk_per_trade_pct: float = 0.015
    max_portfolio_risk_budget_pct: float = 0.06
    max_portfolio_gross_leverage: float = 3.0
    min_free_margin_buffer_pct: float = 0.30
    max_single_margin_pct: float = 0.35
    max_correlated_cluster_pct: float = 0.50
    max_pairwise_correlation: float = 0.75
    max_open_positions: int | None = None
    max_stop_loss_pct: float = 0.10
    liquidation_buffer_pct: float = 0.20
    de_risk_margin_utilization_pct: float = 0.70
    emergency_margin_utilization_pct: float = 0.85
    max_weekly_drawdown_pct: float = 0.08
    taker_fee_bps: float = 5.0
    slippage_bps: float = 5.0
    funding_cost_weekly_bps: float = 10.0


class RiskLimits(BaseModel):
    max_position_pct: float
    max_risk_per_trade_pct: float
    max_daily_loss_pct: float
    max_open_positions: int
    approval_timeout_sec: int
    price_drift_pct: float
    max_leverage: int = 1
    liquidation_buffer_pct: float = 0.2
    weekly_rebalance: WeeklyRebalanceLimits | None = None

    @property
    def dynamic_weekly(self) -> WeeklyRebalanceLimits:
        if self.weekly_rebalance is not None:
            return self.weekly_rebalance.model_copy(
                update={
                    "system_max_leverage": min(
                        ABSOLUTE_MAX_LEVERAGE,
                        max(1, int(self.weekly_rebalance.system_max_leverage)),
                    )
                }
            )
        return WeeklyRebalanceLimits(
            system_max_leverage=min(ABSOLUTE_MAX_LEVERAGE, max(1, int(self.max_leverage))),
            max_risk_per_trade_pct=self.max_risk_per_trade_pct,
            liquidation_buffer_pct=self.liquidation_buffer_pct,
        )


def load_risk_limits(config: ConfigCenter) -> RiskLimits:
    return RiskLimits(**config.load("sigforge_risk"))
