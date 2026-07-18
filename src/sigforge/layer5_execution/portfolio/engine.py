from __future__ import annotations

from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult, RiskVerdict
from sigforge.layer5_execution.risk.sizing import compute_order_amount


class PortfolioEngine:
    """Hard sizing authority for Policy segment (v0: equity-pct wrapping)."""

    def size(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        pre: RiskVerdict | None = None,
    ) -> PortfolioSizingResult:
        size_pct = (
            intent.entry.size_pct_equity if intent.entry is not None else Decimal("0")
        )
        leverage = intent.leverage
        leverage_cap: int | None = None
        if pre is not None and "leverage_cap" in pre.constraints:
            leverage_cap = int(pre.constraints["leverage_cap"])
            leverage = min(leverage, leverage_cap)

        authorized_quantity: Decimal | None = None
        notional: Decimal | None = None
        if size_pct > 0 and context.current_price > 0:
            authorized_quantity = compute_order_amount(
                context.equity_usdt,
                size_pct,
                context.current_price,
                leverage,
            )
            notional = context.equity_usdt * size_pct * Decimal(leverage)

        return PortfolioSizingResult(
            method="equity_pct_v0",
            target_size_pct=size_pct if size_pct > 0 else None,
            authorized_quantity=authorized_quantity,
            notional=notional,
            leverage_cap=leverage_cap,
        )
