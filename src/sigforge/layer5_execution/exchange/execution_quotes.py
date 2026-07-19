"""ExecutionQuote source — venue ticker → quote + quote_id (WP-07)."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from decimal import Decimal
from typing import Protocol

from sigforge.contracts.execution_quote import ExecutionQuote

DEFAULT_EXECUTION_QUOTE_MAX_AGE_MS = 5000


class _TickerPriceClient(Protocol):
    def fetch_ticker_price(self, symbol: str) -> Decimal: ...


def make_quote_id(venue: str, symbol: str, ts: datetime) -> str:
    """Stable-enough quote id for audit binding (not a market-data cache key)."""
    epoch_ms = int(ts.timestamp() * 1000)
    raw = f"{venue}|{symbol}|{epoch_ms}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"eq-{digest}"


def evaluate_quote_staleness(
    quote: ExecutionQuote,
    *,
    max_age_ms: int = DEFAULT_EXECUTION_QUOTE_MAX_AGE_MS,
    now: datetime | None = None,
) -> ExecutionQuote:
    """Mark quote stale when age exceeds max_age_ms (preserves existing stale=True)."""
    if quote.stale:
        return quote
    now = now or datetime.now(timezone.utc)
    ts = quote.ts
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    age_ms = (now - ts).total_seconds() * 1000.0
    if age_ms > float(max_age_ms):
        return quote.model_copy(update={"stale": True})
    return quote


def fetch_execution_quote(
    exchange: _TickerPriceClient,
    *,
    symbol: str,
    venue: str,
    max_age_ms: int = DEFAULT_EXECUTION_QUOTE_MAX_AGE_MS,
    now: datetime | None = None,
    source: str | None = None,
    ticker_ts: datetime | None = None,
) -> ExecutionQuote:
    """Pull last price from venue adapter and bind venue + quote_id.

    Adapter/venue fetch only — never writes fills, positions, or Outcome.
    """
    now = now or datetime.now(timezone.utc)
    price = exchange.fetch_ticker_price(symbol)
    ts = ticker_ts or now
    quote = ExecutionQuote(
        quote_id=make_quote_id(venue, symbol, ts),
        symbol=symbol,
        venue=venue,
        price=price,
        ts=ts,
        source=source or f"{venue}:ticker",
        stale=False,
    )
    return evaluate_quote_staleness(quote, max_age_ms=max_age_ms, now=now)
