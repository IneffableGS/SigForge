from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ExecutionQuote(BaseModel):
    """Execution-facing quote bound to TradingContext.venue — not for strategy pricing."""

    quote_id: str = Field(min_length=1)
    symbol: str
    venue: str = Field(min_length=1)
    price: Decimal
    mark_price: Decimal | None = None
    ts: datetime
    source: str
    stale: bool = False
