"""Round-trip paper simulation on recorded per-second quotes, with cost attribution.

Answers "what would this signal have earned after crossing the real spread and
paying fees?": the entry is filled by ``quote_fill_model`` (market or limit),
the exit is a market order ``hold_s`` seconds after the entry fill, and the
result is split into

- ``mid_move_bps``: signed mid-price change from the decision to the exit fill
  second (what a mid-to-mid research backtest sees);
- ``gross_bps``: signed fill-to-fill return (adds spread and latency);
- ``fee_bps``: entry + exit fees over the entry notional;
- ``net_bps`` = gross - fees, and ``execution_cost_bps`` = mid move - net.

Research / paper evidence only: never Execution truth, never an order.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from sigforge.application.quote_fill_model import (
    FeeSchedule,
    Quote,
    SimFill,
    simulate_limit_order,
    simulate_market_order,
)


@dataclass(frozen=True)
class PaperIntent:
    symbol: str
    side: Literal["buy", "sell"]
    qty: float
    decision_ts_s: int
    hold_s: int
    order_type: Literal["market", "limit"] = "market"
    limit_price: float | None = None
    ttl_s: int = 60


@dataclass(frozen=True)
class PaperTrade:
    intent: PaperIntent
    status: str
    entry: SimFill
    exit: SimFill | None = None
    mid_at_decision: float | None = None
    mid_move_bps: float | None = None
    gross_bps: float | None = None
    fee_bps: float | None = None
    net_bps: float | None = None
    execution_cost_bps: float | None = None


def _mid(quote: Quote) -> float | None:
    if quote.bid is None or quote.ask is None:
        return None
    return (quote.bid + quote.ask) / 2


def simulate_round_trip(
    intent: PaperIntent,
    quotes: list[Quote],
    *,
    fees: FeeSchedule = FeeSchedule(),
    latency_s: int = 1,
) -> PaperTrade:
    quotes = sorted(quotes, key=lambda q: q.ts_s)
    before = [q for q in quotes if q.ts_s <= intent.decision_ts_s and _mid(q) is not None]
    mid0 = _mid(before[-1]) if before else None

    if intent.order_type == "limit":
        if intent.limit_price is None:
            raise ValueError("limit order needs limit_price")
        entry = simulate_limit_order(intent.side, intent.qty, intent.limit_price, quotes,
                                     decision_ts_s=intent.decision_ts_s, ttl_s=intent.ttl_s,
                                     latency_s=latency_s, fees=fees)
    else:
        entry = simulate_market_order(intent.side, intent.qty, quotes,
                                      decision_ts_s=intent.decision_ts_s, latency_s=latency_s, fees=fees)
    if entry.filled_qty <= 0 or entry.ts_s is None:
        return PaperTrade(intent, "ENTRY_NOT_FILLED", entry, mid_at_decision=mid0)

    exit_side = "sell" if intent.side == "buy" else "buy"
    exit_fill = simulate_market_order(exit_side, entry.filled_qty, quotes,
                                      decision_ts_s=entry.ts_s + intent.hold_s - latency_s,
                                      latency_s=latency_s, fees=fees)
    if exit_fill.filled_qty <= 0 or exit_fill.ts_s is None:
        return PaperTrade(intent, "EXIT_NOT_FILLED", entry, exit_fill, mid_at_decision=mid0)

    sign = 1.0 if intent.side == "buy" else -1.0
    qty = exit_fill.filled_qty
    gross = sign * (exit_fill.avg_price - entry.avg_price) / entry.avg_price * 1e4
    entry_fee = entry.fee * qty / entry.filled_qty
    fee_bps = (entry_fee + exit_fill.fee) / (qty * entry.avg_price) * 1e4
    exit_quote = next(q for q in quotes if q.ts_s == exit_fill.ts_s)
    mid1 = _mid(exit_quote)
    mid_move = sign * (mid1 - mid0) / mid0 * 1e4 if mid0 and mid1 else None
    net = gross - fee_bps
    return PaperTrade(
        intent,
        "COMPLETED" if exit_fill.unfilled_qty == 0 else "EXIT_PARTIAL",
        entry,
        exit_fill,
        mid_at_decision=mid0,
        mid_move_bps=mid_move,
        gross_bps=gross,
        fee_bps=fee_bps,
        net_bps=net,
        execution_cost_bps=(mid_move - net) if mid_move is not None else None,
    )
