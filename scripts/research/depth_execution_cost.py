"""Size-dependent execution cost from Binance bookDepth + recorded quotes (OI-06 extension, research only).

``measure_execution_cost.py`` uses top-of-book quotes only, so any size beyond
the best level is "unfilled". This estimates the cost of a market order of a
given notional from the cumulative depth curve that Binance Data Vision
publishes (data/binance_vision/vision.db, book_depth_5m at +-0.2/1/2 % of the
mid, 5-minute samples):

  one-way cost (bps) = half spread + average price impact + taker fee

* half spread: median (ask - bid) / mid / 2 over the recorded per-second quotes
  (data/market_streams/stream_1s.db), per symbol;
* average impact: the depth curve is taken as linear in notional between the
  published levels (0 at the mid); the average execution price of a sweep of N
  is the notional-weighted mean percentage, i.e. the integral of pct dn / N;
  a size beyond the 2 % level is reported as ``beyond_2pct`` (not filled);
* buys use the ask side (positive percentages), sells the bid side.

Round trip = buy + sell of the same notional, compared with
PRODUCTION_CONSERVATIVE_TCA_BPS, which is already an all-in round-trip cost
(application.cost_semantics: 10 fee + 1.5 spread + 3 slippage + 1.5 funding +
0.5 impact + 0.5 precision). Assumptions (not verified here): the
published percentages are relative to the mid, depth is consumed instantly,
no resilience or queue effects; fees at the configured taker rate.

Usage:
    python scripts/research/depth_execution_cost.py --out data/research/depth_execution_cost_20261026.json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import statistics
from datetime import datetime, timezone
from pathlib import Path

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS

LEVELS = (0.2, 1.0, 2.0)


def average_impact_pct(curve: list[tuple[float, float]], notional: float) -> float | None:
    """Notional-weighted mean price distance (%) of sweeping ``notional`` through ``curve``.

    ``curve``: [(pct, cumulative notional)] ascending, starting at (0, 0).
    Within a segment notional grows linearly with pct, so pct(n) is linear too.
    """
    if notional <= 0:
        return 0.0
    area = 0.0
    for (p0, n0), (p1, n1) in zip(curve, curve[1:]):
        if n1 <= n0:
            continue
        take = min(notional, n1) - n0
        if take <= 0:
            continue
        p_end = p0 + (p1 - p0) * take / (n1 - n0)
        area += (p0 + p_end) / 2 * take
        if notional <= n1:
            return area / notional
    return None  # beyond the deepest published level


def _quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1) + 0.5))]


def half_spread_bps(stream_db: Path, symbol: str) -> float | None:
    if not stream_db.is_file():
        return None
    with sqlite3.connect(f"file:{stream_db.as_posix()}?mode=ro", uri=True) as conn:
        rows = conn.execute("SELECT bid, ask FROM stream_1s WHERE symbol=? AND bid IS NOT NULL AND ask IS NOT NULL "
                            "AND ask > bid", (symbol,)).fetchall()
    if not rows:
        return None
    return statistics.median((a - b) / ((a + b) / 2) / 2 * 1e4 for b, a in rows)


def curves(vision_db: Path, symbol: str) -> list[tuple[list[tuple[float, float]], list[tuple[float, float]]]]:
    """(ask curve, bid curve) per 5-minute snapshot that has all six levels."""
    with sqlite3.connect(f"file:{vision_db.as_posix()}?mode=ro", uri=True) as conn:
        rows = conn.execute("SELECT ts_ms, percentage, notional FROM book_depth_5m WHERE symbol=? ORDER BY ts_ms",
                            (symbol,)).fetchall()
    by_ts: dict[int, dict[float, float]] = {}
    for ts, pct, notional in rows:
        by_ts.setdefault(ts, {})[float(pct)] = float(notional)
    out = []
    for levels in by_ts.values():
        if all(p in levels and -p in levels for p in LEVELS):
            ask = [(0.0, 0.0)] + [(p, levels[p]) for p in LEVELS]
            bid = [(0.0, 0.0)] + [(p, levels[-p]) for p in LEVELS]
            out.append((ask, bid))
    return out


def estimate(symbol: str, snapshots, half_spread: float, notional: float, taker_bps: float) -> dict:
    trips, beyond = [], 0
    for ask, bid in snapshots:
        buy, sell = average_impact_pct(ask, notional), average_impact_pct(bid, notional)
        if buy is None or sell is None:
            beyond += 1
            continue
        trips.append(2 * (half_spread + taker_bps) + (buy + sell) * 100)  # pct -> bps
    if not trips:
        return {"notional": notional, "samples": 0, "beyond_2pct": beyond}
    return {"notional": notional, "samples": len(trips), "beyond_2pct": beyond,
            "round_trip_bps_median": round(statistics.median(trips), 2),
            "round_trip_bps_p90": round(_quantile(trips, 0.9), 2),
            "impact_share_of_median": round(1 - 2 * (half_spread + taker_bps) / statistics.median(trips), 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vision-db", type=Path, default=Path("data/binance_vision/vision.db"))
    ap.add_argument("--stream-db", type=Path, default=Path("data/market_streams/stream_1s.db"))
    ap.add_argument("--notionals", nargs="+", type=float, default=[1_000, 10_000, 100_000, 1_000_000])
    ap.add_argument("--taker-bps", type=float, default=5.0)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    with sqlite3.connect(f"file:{args.vision_db.as_posix()}?mode=ro", uri=True) as conn:
        symbols = [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM book_depth_5m ORDER BY symbol")]
    report = {"generated_at_utc": datetime.now(timezone.utc).isoformat(), "governed": False,
              "assumption_round_trip_bps": PRODUCTION_CONSERVATIVE_TCA_BPS, "taker_bps": args.taker_bps,
              "symbols": {}}
    for symbol in symbols:
        hs = half_spread_bps(args.stream_db, symbol)
        snaps = curves(args.vision_db, symbol)
        if hs is None or not snaps:
            report["symbols"][symbol] = {"error": "no quotes or depth"}
            continue
        rows = [estimate(symbol, snaps, hs, n, args.taker_bps) for n in args.notionals]
        report["symbols"][symbol] = {"half_spread_bps": round(hs, 3), "snapshots": len(snaps), "by_notional": rows}
        print(symbol, f"half_spread={hs:.2f}bps", [(int(r["notional"]), r.get("round_trip_bps_median"),
                                                     r.get("round_trip_bps_p90")) for r in rows], flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
