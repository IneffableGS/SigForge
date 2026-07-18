from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult


@dataclass(frozen=True)
class ExposureSnapshot:
    equity_usdt: Decimal
    open_position_count: int
    daily_pnl_pct: Decimal
    requested_size_pct: Decimal | None
    authorized_size_pct: Decimal | None
    leverage: int
    current_price: Decimal
    trading_halted: bool
    api_failures: int
    pending_approval_symbols: frozenset[str]
    live_trading: bool


def _authorized_size_pct(
    sizing: PortfolioSizingResult | None,
    context: RiskContext,
) -> Decimal | None:
    if sizing is None:
        return None
    size_pct = sizing.target_size_pct
    if size_pct is None and sizing.authorized_quantity is not None:
        if context.equity_usdt > 0 and context.current_price > 0:
            size_pct = (
                sizing.authorized_quantity * context.current_price
            ) / context.equity_usdt
    return size_pct


def calculate_exposure(
    intent: TradeIntent,
    context: RiskContext,
    sizing: PortfolioSizingResult | None = None,
) -> ExposureSnapshot:
    requested: Decimal | None = None
    if intent.entry is not None:
        requested = Decimal(str(intent.entry.size_pct_equity))
    return ExposureSnapshot(
        equity_usdt=context.equity_usdt,
        open_position_count=context.open_position_count,
        daily_pnl_pct=context.daily_pnl_pct,
        requested_size_pct=requested,
        authorized_size_pct=_authorized_size_pct(sizing, context),
        leverage=intent.leverage,
        current_price=context.current_price,
        trading_halted=context.trading_halted,
        api_failures=context.api_failures,
        pending_approval_symbols=frozenset(context.pending_approval_symbols),
        live_trading=context.live_trading,
    )
