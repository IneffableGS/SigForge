from __future__ import annotations

from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.execution_quote import ExecutionQuote
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult, RiskVerdict
from sigforge.layer5_execution.risk.sizing import compute_order_amount
from sigforge.layer5_execution.risk.risk_budget_sizing import (
    RiskBudgetSizingInputs,
    risk_budget_position_size,
)
from sigforge.layer5_execution.risk.leverage_engine import safe_max_leverage


# Governance assumptions for the leverage constraint (documented sources):
# Binance USDT-M maintenance margin 0.5% (isolated, tier 1) and a 20%
# liquidation buffer. When real venue margin data is available, these should be
# provided per symbol via RiskGuard constraints.
_MAINTENANCE_MARGIN_RATE = Decimal("0.005")
_LIQUIDATION_BUFFER_PCT = Decimal("0.2")


class PortfolioEngine:
    """Hard sizing authority for Policy segment.

    Normal production sizing is risk-budget based (equity * risk_pct / stop
    distance, capped by leverage and other constraints). equity_pct_v0 is a
    backtest-only path and must be requested explicitly.
    """

    def size(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        pre: RiskVerdict | None = None,
        execution_quote: ExecutionQuote | None = None,
        execution_quote_v0: bool = False,
        method: str | None = None,
    ) -> PortfolioSizingResult:
        entry = intent.entry
        exit_ = intent.exit
        if entry is not None and entry.notional_usdt is not None:
            return self._size_fixed_notional(
                intent,
                context,
                pre=pre,
                execution_quote=execution_quote,
                execution_quote_v0=execution_quote_v0,
            )
        has_risk_budget = (
            entry is not None
            and entry.risk_budget_pct is not None
            and exit_ is not None
            and exit_.stop_loss_pct is not None
        )
        if method == "risk_budget_v1" or (method is None and has_risk_budget):
            return self.size_risk_budget(
                intent,
                context,
                pre=pre,
                execution_quote=execution_quote,
                execution_quote_v0=execution_quote_v0,
            )
        if method == "equity_pct_v0":
            return self._size_equity_pct(
                intent,
                context,
                pre=pre,
                execution_quote=execution_quote,
                execution_quote_v0=execution_quote_v0,
            )
        # FAIL-CLOSED: no silent equity-pct fallback when the risk-budget
        # contract is missing.
        return PortfolioSizingResult(method="rejected")

    def _size_fixed_notional(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        pre: RiskVerdict | None = None,
        execution_quote: ExecutionQuote | None = None,
        execution_quote_v0: bool = False,
    ) -> PortfolioSizingResult:
        """Fixed-notional sizing for pilot manual/HITL intents.

        The absolute requested notional (``entry.notional_usdt``) is preserved
        regardless of live account-equity drift; amount = notional / price.
        This keeps the risk gate and the OMS order amount consistent and above
        the venue min-notional.
        """
        entry = intent.entry
        if entry is None or entry.notional_usdt is None:
            return PortfolioSizingResult(method="rejected")
        price = context.current_price
        quote_id: str | None = None
        if execution_quote_v0 and execution_quote is not None:
            price = execution_quote.price
            quote_id = execution_quote.quote_id
        if price <= 0:
            return PortfolioSizingResult(method="rejected")
        notional = Decimal(entry.notional_usdt) * Decimal(intent.leverage or 1)
        amount = (notional / price).quantize(Decimal("0.00001"))
        return PortfolioSizingResult(
            method="fixed_notional_v1",
            target_size_pct=entry.size_pct_equity,
            authorized_quantity=amount,
            notional=notional,
            leverage_cap=max(1, int(intent.leverage or 1)),
            quote_id=quote_id,
        )

    def size_risk_budget(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        pre: RiskVerdict | None = None,
        execution_quote: ExecutionQuote | None = None,
        execution_quote_v0: bool = False,
    ) -> PortfolioSizingResult:
        """Risk-budget sizing: notional = equity * risk_pct / stop_distance."""
        entry = intent.entry
        exit_ = intent.exit
        if entry is None or entry.risk_budget_pct is None or exit_ is None or exit_.stop_loss_pct is None:
            return PortfolioSizingResult(method="rejected")
        leverage = intent.leverage
        leverage_cap: int | None = None
        if pre is not None and "leverage_cap" in pre.constraints:
            leverage_cap = int(pre.constraints["leverage_cap"])
            leverage = min(leverage, leverage_cap)
        theoretical_safe = safe_max_leverage(
            stop_distance_pct=exit_.stop_loss_pct,
            maintenance_margin_rate=_MAINTENANCE_MARGIN_RATE,
            liquidation_buffer_pct=_LIQUIDATION_BUFFER_PCT,
        )
        safe_int = int(theoretical_safe)
        if safe_int < 1:
            safe_int = 1
        leverage = min(leverage, safe_int)
        leverage_cap = leverage
        price = context.current_price
        quote_id: str | None = None
        if execution_quote_v0 and execution_quote is not None:
            price = execution_quote.price
            quote_id = execution_quote.quote_id
        result = risk_budget_position_size(
            RiskBudgetSizingInputs(
                equity_usdt=context.equity_usdt,
                risk_budget_pct=entry.risk_budget_pct,
                stop_distance_pct=exit_.stop_loss_pct,
                price=price,
                allowed_leverage=leverage,
            )
        )
        return PortfolioSizingResult(
            method="risk_budget_v1",
            target_size_pct=entry.risk_budget_pct,
            authorized_quantity=result.quantity if not result.rejected else None,
            notional=result.position_notional_usdt if not result.rejected else None,
            leverage_cap=leverage_cap,
            quote_id=quote_id,
        )

    def _size_equity_pct(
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
        method: str | None = None,
    ) -> PortfolioSizingResult:
        return self._engine.size(
            intent,
            context,
            pre=pre,
            execution_quote=execution_quote,
            execution_quote_v0=self.execution_quote_v0,
            method=method,
        )
