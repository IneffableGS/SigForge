"""Quote-based simulated fills on per-second book data (research / paper only).

The idea follows Hummingbot's paper-trade exchange: a market order is filled
against the live book, a resting limit order only when the tape trades through
it. SigForge stores one row per (symbol, second) (``layer1_data.stream_accumulation``:
best bid/ask with sizes, the second's trade high/low), so:

- market order: the first quote at or after ``decision + latency`` fills up to
  the top-of-book size at the best price; anything beyond that size is reported
  unfilled, never priced at an invented deeper level;
- limit order: marketable at submission -> taker at the touch; otherwise filled
  as maker at the limit only when a trade prints strictly through it within the
  time to live (equal prints do not count: the queue position is unknown).

Fees default to Binance USDT-M regular-tier rates (maker 2 bps, taker 5 bps), an
explicit assumption to override per account. Simulated fills are research /
paper evidence only; they never become Execution truth.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal

Side = Literal["buy", "sell"]


@dataclass(frozen=True)
class Quote:
    ts_s: int
    bid: float | None
    bid_qty: float | None
    ask: float | None
    ask_qty: float | None
    high: float | None = None
    low: float | None = None


@dataclass(frozen=True)
class FeeSchedule:
    maker_bps: float = 2.0
    taker_bps: float = 5.0


@dataclass(frozen=True)
class SimFill:
    side: Side
    requested_qty: float
    filled_qty: float
    unfilled_qty: float
    avg_price: float | None
    fee: float
    liquidity: Literal["maker", "taker"] | None
    ts_s: int | None
    reason: str


def _check(side: str, qty: float) -> None:
    if side not in ("buy", "sell"):
        raise ValueError(f"side must be buy or sell: {side!r}")
    if not qty > 0:
        raise ValueError(f"quantity must be positive: {qty!r}")


def _none(side: Side, qty: float, reason: str) -> SimFill:
    return SimFill(side, qty, 0.0, qty, None, 0.0, None, None, reason)


def _take(side: Side, qty: float, quote: Quote, fees: FeeSchedule) -> SimFill:
    price = quote.ask if side == "buy" else quote.bid
    depth = quote.ask_qty if side == "buy" else quote.bid_qty
    filled = min(qty, depth) if depth is not None else qty
    return SimFill(
        side, qty, filled, qty - filled, price, filled * price * fees.taker_bps / 10_000, "taker",
        quote.ts_s, "TOP_OF_BOOK_DEPTH_EXHAUSTED" if filled < qty else "FILLED",
    )


def simulate_market_order(
    side: Side,
    qty: float,
    quotes: Iterable[Quote],
    *,
    decision_ts_s: int,
    latency_s: int = 1,
    fees: FeeSchedule = FeeSchedule(),
) -> SimFill:
    _check(side, qty)
    for quote in quotes:
        price = quote.ask if side == "buy" else quote.bid
        if quote.ts_s >= decision_ts_s + latency_s and price is not None:
            return _take(side, qty, quote, fees)
    return _none(side, qty, "NO_QUOTE_AFTER_LATENCY")


def simulate_limit_order(
    side: Side,
    qty: float,
    limit_price: float,
    quotes: Iterable[Quote],
    *,
    decision_ts_s: int,
    ttl_s: int,
    latency_s: int = 1,
    fees: FeeSchedule = FeeSchedule(),
) -> SimFill:
    _check(side, qty)
    arrival = decision_ts_s + latency_s
    resting = False
    for quote in quotes:
        if quote.ts_s < arrival:
            continue
        if quote.ts_s > arrival + ttl_s:
            break
        if not resting:
            touch = quote.ask if side == "buy" else quote.bid
            if touch is None:
                continue
            if (side == "buy" and touch <= limit_price) or (side == "sell" and touch >= limit_price):
                return _take(side, qty, quote, fees)
            resting = True
            continue
        through = (side == "buy" and quote.low is not None and quote.low < limit_price) or (
            side == "sell" and quote.high is not None and quote.high > limit_price
        )
        if through:
            return SimFill(side, qty, qty, 0.0, limit_price, qty * limit_price * fees.maker_bps / 10_000,
                           "maker", quote.ts_s, "FILLED")
    return _none(side, qty, "LIMIT_EXPIRED")
