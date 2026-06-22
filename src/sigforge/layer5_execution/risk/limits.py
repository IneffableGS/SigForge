from __future__ import annotations

from pydantic import BaseModel

from sigforge.core.config.center import ConfigCenter


class RiskLimits(BaseModel):
    max_position_pct: float
    max_risk_per_trade_pct: float
    max_daily_loss_pct: float
    max_open_positions: int
    approval_timeout_sec: int
    price_drift_pct: float
    max_leverage: int = 1
    liquidation_buffer_pct: float = 0.2


def load_risk_limits(config: ConfigCenter) -> RiskLimits:
    return RiskLimits(**config.load("sigforge_risk"))
