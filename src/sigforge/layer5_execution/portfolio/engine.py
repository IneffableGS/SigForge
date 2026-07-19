from __future__ import annotations

from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.execution_quote import ExecutionQuote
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
        execution_quote: ExecutionQuote | None = None,
        execution_quote_v0: bool = False,
    ) -> PortfolioSizingResult:
        size_pct = (
            intent.entry.size_pct_equity if intent.entry is not None else Decimal("0")
        )
        leverage = intent.leverage
        leverage_cap: int | None = None
        if pre is not None and "leverage_cap" in pre.constraints:
            leverage_cap = int(pre.constraints["leverage_cap"])
            leverage = min(leverage, leverage_cap)

        price = context.current_price
        quote_id: str | None = None
        if execution_quote_v0 and execution_quote is not None:
            price = execution_quote.price
            quote_id = execution_quote.quote_id

        authorized_quantity: Decimal | None = None
        notional: Decimal | None = None
        if size_pct > 0 and price > 0:
            authorized_quantity = compute_order_amount(
                context.equity_usdt,
                size_pct,
                price,
                leverage,
            )
            notional = context.equity_usdt * size_pct * Decimal(leverage)

        return PortfolioSizingResult(
            method="equity_pct_v0",
            target_size_pct=size_pct if size_pct > 0 else None,
            authorized_quantity=authorized_quantity,
            notional=notional,
            leverage_cap=leverage_cap,
            quote_id=quote_id,
        )


class PositionSizer:
    """Sizing-only role — wraps PortfolioEngine; never vetoes or qualifies."""

    def __init__(
        self,
        engine: PortfolioEngine | None = None,
        *,
        execution_quote_v0: bool = False,
    ) -> None:
        self._engine = engine or PortfolioEngine()
        self.execution_quote_v0 = bool(execution_quote_v0)

    def size(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        pre: RiskVerdict | None = None,
        execution_quote: ExecutionQuote | None = None,
    ) -> PortfolioSizingResult:
        return self._engine.size(
            intent,
            context,
            pre=pre,
            execution_quote=execution_quote,
            execution_quote_v0=self.execution_quote_v0,
        )
