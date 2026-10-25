"""Measured round-trip execution cost from recorded per-second quotes (research only).

Samples a decision every ``--every-s`` seconds per symbol, simulates a long and a
short market round trip (``application.quote_paper_simulator``) and reports the
execution cost (mid move minus net return: spread + latency + fees) next to the
research cost assumption (``contracts.production_costs.PRODUCTION_CONSERVATIVE_TCA_BPS``).
Market orders only, top-of-book depth only: a size beyond the best level is
reported unfilled, so the notional should stay small.

Usage:
    python scripts/research/measure_execution_cost.py --out data/research/execution_cost.json
"""
from __future__ import annotations

import argparse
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
        quotes = [q for q in quotes if q.bid is not None and q.ask is not None]
        costs, fees_bps, unfilled, stale, thin = [], [], 0, 0, 0
        by_ts = {q.ts_s: q for q in quotes}
        for decision in range(start + 1, end - args.hold_s - 5, args.every_s):
            before = [q for q in quotes if decision - args.max_stale_s <= q.ts_s <= decision][-1:]
            if not before:
                stale += 1
                continue
            mid = (before[0].bid + before[0].ask) / 2
            qty = args.notional / mid
            for side in ("buy", "sell"):
                trade = simulate_round_trip(
                    PaperIntent(symbol=symbol, side=side, qty=qty, decision_ts_s=decision, hold_s=args.hold_s),
                    quotes, fees=fees)
                if trade.status != "COMPLETED" or trade.execution_cost_bps is None:
                    unfilled += 1
                    continue
                if (trade.entry.ts_s - decision > 1 + args.max_stale_s
                        or trade.exit.ts_s - (trade.entry.ts_s + args.hold_s) > args.max_stale_s):
                    stale += 1
                    continue
                entry_quote = by_ts[trade.entry.ts_s]
                depth = entry_quote.ask_qty if side == "buy" else entry_quote.bid_qty
                if depth is not None and depth < qty:
                    thin += 1
                    continue
                costs.append(trade.execution_cost_bps)
                fees_bps.append(trade.fee_bps)
        if costs:
            per_symbol[symbol] = {
                "round_trips": len(costs),
                "not_completed": unfilled,
                "skipped_stale_quotes": stale,
                "skipped_top_of_book_too_thin": thin,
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
