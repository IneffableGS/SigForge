"""Measured round-trip execution cost from recorded per-second quotes (research only).

Samples a decision every ``--every-s`` seconds per symbol, simulates a long and a
short market round trip (``application.quote_paper_simulator``) and reports the
execution cost (mid move minus net return: spread + latency + fees) next to the
research cost assumption (``contracts.production_costs.PRODUCTION_CONSERVATIVE_TCA_BPS``).
Market orders only, top-of-book depth only: a size beyond the best level is
reported unfilled, so the notional should stay small.

Each decision only sees the quotes that can still pass the freshness filter
(``decision - max_stale`` .. ``decision + 1 + hold + 2 * max_stale + 1``), so a
multi-day store is processed in linear time; costs are identical to simulating
over the whole series (``tests/test_measure_execution_cost.py``).

Usage:
    python scripts/research/measure_execution_cost.py --out data/research/execution_cost.json
"""
from __future__ import annotations

import argparse
import bisect
import json
import sqlite3
import statistics
from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.quote_fill_model import FeeSchedule, Quote
from sigforge.application.quote_paper_simulator import PaperIntent, simulate_round_trip
from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer1_data.stream_accumulation import MarketStreamStore


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1) + 0.5))]


def measure_symbol(
    symbol: str,
    quotes: list[Quote],
    *,
    every_s: int,
    hold_s: int,
    notional: float,
    max_stale_s: int,
    fees: FeeSchedule,
    windowed: bool = True,
) -> dict:
    """Round-trip costs and skip counters for one symbol's quotes (sorted by ts_s)."""
    costs, fees_bps, unfilled, stale, thin = [], [], 0, 0, 0
    if not quotes:
        return {"costs": costs, "fees_bps": fees_bps, "unfilled": 0, "stale": 0, "thin": 0}
    start, end = quotes[0].ts_s, quotes[-1].ts_s
    ts = [q.ts_s for q in quotes]
    by_ts = {q.ts_s: q for q in quotes}
    span_after = 1 + hold_s + 2 * max_stale_s + 1  # latest fresh exit relative to decision
    for decision in range(start + 1, end - hold_s - 5, every_s):
        lo = bisect.bisect_left(ts, decision - max_stale_s)
        hi = bisect.bisect_right(ts, decision + span_after) if windowed else len(quotes)
        window = quotes[lo:hi] if windowed else quotes
        before = [q for q in window if decision - max_stale_s <= q.ts_s <= decision][-1:]
        if not before:
            stale += 1
            continue
        mid = (before[0].bid + before[0].ask) / 2
        qty = notional / mid
        for side in ("buy", "sell"):
            trade = simulate_round_trip(
                PaperIntent(symbol=symbol, side=side, qty=qty, decision_ts_s=decision, hold_s=hold_s),
                window, fees=fees)
            if trade.status != "COMPLETED" or trade.execution_cost_bps is None:
                # Not completed inside the window while later quotes exist: over the
                # whole series the fill would come too late, i.e. stale, not unfilled.
                if windowed and hi < len(quotes) and trade.status in {"ENTRY_NOT_FILLED", "EXIT_NOT_FILLED"}:
                    stale += 1
                else:
                    unfilled += 1
                continue
            if (trade.entry.ts_s - decision > 1 + max_stale_s
                    or trade.exit.ts_s - (trade.entry.ts_s + hold_s) > max_stale_s):
                stale += 1
                continue
            entry_quote = by_ts[trade.entry.ts_s]
            depth = entry_quote.ask_qty if side == "buy" else entry_quote.bid_qty
            if depth is not None and depth < qty:
                thin += 1
                continue
            costs.append(trade.execution_cost_bps)
            fees_bps.append(trade.fee_bps)
    return {"costs": costs, "fees_bps": fees_bps, "unfilled": unfilled, "stale": stale, "thin": thin}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=Path("data/market_streams/stream_1s.db"))
    ap.add_argument("--every-s", type=int, default=600)
    ap.add_argument("--hold-s", type=int, default=300)
    ap.add_argument("--notional", type=float, default=1000.0)
    ap.add_argument("--maker-bps", type=float, default=2.0)
    ap.add_argument("--taker-bps", type=float, default=5.0)
    ap.add_argument("--max-stale-s", type=int, default=3,
                    help="decision and fill quotes must be this fresh (collector gaps otherwise leak price moves into 'cost')")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    store = MarketStreamStore(args.db)
    with sqlite3.connect(args.db) as conn:
        spans = conn.execute("SELECT symbol, MIN(ts_s), MAX(ts_s) FROM stream_1s GROUP BY symbol").fetchall()
    fees = FeeSchedule(maker_bps=args.maker_bps, taker_bps=args.taker_bps)

    per_symbol = {}
    for symbol, start, end in spans:
        quotes = [Quote(ts_s=r["ts_s"], bid=r["bid"], bid_qty=r["bid_qty"], ask=r["ask"], ask_qty=r["ask_qty"],
                        high=r["high"], low=r["low"]) for r in store.load(symbol, start_s=start, end_s=end)]
        quotes = sorted((q for q in quotes if q.bid is not None and q.ask is not None), key=lambda q: q.ts_s)
        m = measure_symbol(symbol, quotes, every_s=args.every_s, hold_s=args.hold_s, notional=args.notional,
                           max_stale_s=args.max_stale_s, fees=fees)
        costs, fees_bps = m["costs"], m["fees_bps"]
        if costs:
            per_symbol[symbol] = {
                "round_trips": len(costs),
                "not_completed": m["unfilled"],
                "skipped_stale_quotes": m["stale"],
                "skipped_top_of_book_too_thin": m["thin"],
                "execution_cost_bps_median": statistics.median(costs),
                "execution_cost_bps_p90": _quantile(costs, 0.9),
                "fee_bps_median": statistics.median(fees_bps),
                "spread_and_latency_bps_median": statistics.median(c - f for c, f in zip(costs, fees_bps)),
                "data_hours": round((end - start) / 3600, 2),
            }

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "params": vars(args) | {"db": str(args.db), "out": str(args.out)},
        "research_cost_assumption_bps": PRODUCTION_CONSERVATIVE_TCA_BPS,
        "per_symbol": per_symbol,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for symbol, row in sorted(per_symbol.items(), key=lambda kv: kv[1]["execution_cost_bps_median"]):
        print(f"{symbol:10s} n={row['round_trips']:4d} cost_median={row['execution_cost_bps_median']:6.2f}bps "
              f"p90={row['execution_cost_bps_p90']:6.2f} fee={row['fee_bps_median']:5.2f} "
              f"spread+latency={row['spread_and_latency_bps_median']:6.2f} hours={row['data_hours']}")
    print(f"research assumption: {PRODUCTION_CONSERVATIVE_TCA_BPS} bps; wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
