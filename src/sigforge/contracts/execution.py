from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.trading_state import TradingState


class RiskContext(BaseModel):
    equity_usdt: Decimal
    current_price: Decimal
    open_position_count: int = 0
    daily_pnl_pct: Decimal = Decimal("0")
    pending_approval_symbols: set[str] = Field(default_factory=set)
    trading_halted: bool = False
    trading_state: TradingState | None = None
    api_failures: int = 0
    live_trading: bool = False


class RiskCheckResult(BaseModel):
    passed: bool
    reasons: list[str] = Field(default_factory=list)
    phase: Literal["pre", "post"] = "pre"


class PendingApproval(BaseModel):
    approval_id: str
    intent: TradeIntent
    created_at: datetime
    status: Literal["pending", "confirmed", "rejected", "expired"] = "pending"


class OrderResult(BaseModel):
    success: bool
    order_id: str | None = None
    """Compatible venue/legacy order id (typically exchange id after ACK)."""
    client_order_id: str | None = None
    internal_order_id: str | None = None
    """OMS lifecycle primary key (oms_orders.order_id when lifecycle path is used)."""
    exchange_order_id: str | None = None
    """Venue-returned order id; never used as OMS lifecycle PK."""
    trade_id: str | None = None
    message: str = ""
    fill_price: Decimal | None = None
    amount: Decimal | None = None
    fee_usdt: Decimal | None = None
    """Real exchange fee charged for this execution (USDT), when known."""
    # HG12-C-LIVE-EXECUTION-TRUTH (Human Gate): additive execution-truth
    # provenance. Every field is optional and defaults to "unknown" so existing
    # constructors and callers are unaffected; a missing value stays None/""
    # and is never coerced to zero.
    venue_trade_id: str | None = None
    """Venue trade/fill id (distinct from ``order_id``); None when the venue
    response does not expose a single unambiguous trade."""
    venue_filled_at: str | None = None
    """Venue execution timestamp (canonical UTC ISO-8601); None when the venue
    provides no execution time. Never the local persistence clock."""
    fee_source: str = ""
    """Provenance of ``fee_usdt``: "EXECUTION_TRUTH" when resolved from the venue
    response, "UNKNOWN" when it could not be resolved. Never a model value."""
    stop_loss_order_id: str | None = None
    take_profit_order_id: str | None = None
    stop_loss_price: Decimal | None = None
    take_profit_price: Decimal | None = None
    position_id: str | None = None
    leverage: int = 1
    liquidation_price: Decimal | None = None
    close_execution_verified: bool | None = None
    """G6: True only when a reduce-only close verified the venue position
    actually decreased; False on an unverified/collided close attempt."""
