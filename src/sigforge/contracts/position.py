from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class Position(BaseModel):
    position_id: str
    symbol: str
    side: Literal["long", "short"]
    size: Decimal
    entry_price: Decimal
    stop_loss_order_id: str | None = None
    take_profit_order_ids: list[str] = Field(default_factory=list)
    stop_loss_price: Decimal | None = None
    take_profit_price: Decimal | None = None
    trailing_pct: Decimal | None = None
    trailing_anchor: Decimal | None = None
    signal_id: str
    status: Literal["open", "closed"] = "open"
    opened_at: datetime
    closed_at: datetime | None = None
    leverage: int = Field(default=1, ge=1)
    liquidation_price: Decimal | None = None
    # T1 (ADR-0515): additive truth fields. None = not yet derived (PARTIAL);
    # filled by the single PnL derivation from fills+fees+funding. These are
    # projections, never producer-authored.
    fees_usdt: Decimal | None = None
    funding_usdt: Decimal | None = None
    realized_pnl_usdt: Decimal | None = None
    unrealized_pnl_usdt: Decimal | None = None
