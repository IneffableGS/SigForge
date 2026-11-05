"""Maker-first execution cost study (EXEC-MAKER-FIRST-1105; HG-EXEC-INFRA-1105 step 1d). Research only.

Runs exactly the spec ``config/research/execution/2026-11-05-maker-first-cost.json`` (fixed and
committed before the first run; its sha256 goes into the result): per symbol and decision time, a
buy and a sell of the spec's notional, costed as a market order (TAKER) and as post-at-the-touch for
T seconds then market (MAKER_FIRST_T), on the recorded per-second mainnet quotes, under the strict
fill rule (``quote_fill_model``: a resting order fills only on a trade strictly through it) and the
optimistic one (a print at the price is enough). The decision uses the strict rule only.

Usage:
    python scripts/research/maker_first_cost.py --spec config/research/execution/2026-11-05-maker-first-cost.json \
        --db data/market_streams/stream_1s.db --out data/research/maker_first_cost_20261105.json
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import sqlite3
import statistics
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from sigforge.application.quote_fill_model import (
    FeeSchedule,
    Quote,
    SimFill,
    simulate_limit_order,
    simulate_market_order,
)
from sigforge.layer7_evolution.alpha.claim_stats import circular_block_bootstrap_means

MAX_GAP_S = 3


def _mid(q: Quote) -> float | None:
    return (q.bid + q.ask) / 2 if q.bid and q.ask else None


def _continuous(ts: list[int], start: int, end: int, max_gap: int = MAX_GAP_S) -> bool:
    inside = ts[bisect.bisect_left(ts, start):bisect.bisect_right(ts, end)]
    if not inside or inside[0] - start > max_gap or end - inside[-1] > max_gap:
        return False
    return all(b - a <= max_gap for a, b in zip(inside, inside[1:]))


def _optimistic_limit(side: str, qty: float, limit: float, quotes: list[Quote], *, decision_ts_s: int, ttl_s: int,
                      latency_s: int, fees: FeeSchedule) -> SimFill:
    """``simulate_limit_order`` with a print AT the limit counting as a fill (front of the queue)."""
    arrival = decision_ts_s + latency_s
    resting = False
    for quote in quotes:
        if quote.ts_s < arrival:
            continue
        if quote.ts_s > arrival + ttl_s:
            break
        if not resting:
            resting = True
            continue
        hit = (side == "buy" and quote.low is not None and quote.low <= limit) or (
            side == "sell" and quote.high is not None and quote.high >= limit)
        if hit:
            return SimFill(side, qty, qty, 0.0, limit, qty * limit * fees.maker_bps / 10_000, "maker", quote.ts_s,
                           "FILLED")
    return SimFill(side, qty, 0.0, qty, None, 0.0, None, None, "LIMIT_EXPIRED")


def _cost_bps(fill: SimFill, side: str, mid: float) -> float:
    sign = 1.0 if side == "buy" else -1.0
    fee_bps = fill.fee / (fill.filled_qty * fill.avg_price) * 10_000
    return sign * (fill.avg_price - mid) / mid * 10_000 + fee_bps


def _market(side: str, qty: float, quotes: list[Quote], decision_ts_s: int, latency_s: int,
            fees: FeeSchedule) -> SimFill | None:
    fill = simulate_market_order(side, qty, quotes, decision_ts_s=decision_ts_s, latency_s=latency_s, fees=fees)
    return fill if fill.reason == "FILLED" else None


def sample_costs(quotes: list[Quote], *, decision_s: int, side: str, notional: float, ttls: tuple[int, ...],
                 fees: FeeSchedule, latency_s: int, rule: str) -> dict[str, float] | None:
    """Cost (bps, fee included) of every policy for one decision, or ``None`` when the sample is invalid."""
    ts = [q.ts_s for q in quotes]
    end = decision_s + latency_s + max(ttls) + latency_s + MAX_GAP_S
    if not _continuous(ts, decision_s - MAX_GAP_S, end):
        return None
    before = [q for q in quotes if decision_s - MAX_GAP_S <= q.ts_s <= decision_s and _mid(q)]
    if not before:
        return None
    mid = _mid(before[-1])
    qty = notional / mid
    taker = _market(side, qty, quotes, decision_s, latency_s, fees)
    if taker is None:
        return None
    costs = {"TAKER": _cost_bps(taker, side, mid)}
    arrival = next((q for q in quotes if q.ts_s >= decision_s + latency_s), None)
    limit = arrival.bid if side == "buy" else arrival.ask
    for ttl in ttls:
        if rule == "strict":
            rest = simulate_limit_order(side, qty, limit, quotes, decision_ts_s=decision_s, ttl_s=ttl,
                                        latency_s=latency_s, fees=fees)
        else:
            rest = _optimistic_limit(side, qty, limit, quotes, decision_ts_s=decision_s, ttl_s=ttl,
                                     latency_s=latency_s, fees=fees)
        if rest.liquidity is not None:
            costs[f"MAKER_FIRST_{ttl}"] = _cost_bps(rest, side, mid)
            costs[f"FILLED_{ttl}"] = 1.0 if rest.liquidity == "maker" else 0.0
            continue
        fallback = _market(side, qty, quotes, decision_s + latency_s + ttl, latency_s, fees)
        if fallback is None:
            return None
        costs[f"MAKER_FIRST_{ttl}"] = _cost_bps(fallback, side, mid)
        costs[f"FILLED_{ttl}"] = 0.0
    return costs


def verdict(ci_low: float, ci_high: float) -> str:
    return "MEASURABLE_SAVING" if ci_high < 0 else "NO_MEASURABLE_SAVING"


def _load(db: Path, symbol: str) -> list[Quote]:
    with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
        rows = conn.execute("SELECT ts_s, bid, bid_qty, ask, ask_qty, high, low FROM stream_1s WHERE symbol = ? "
                            "AND bid IS NOT NULL AND ask IS NOT NULL AND ask > bid ORDER BY ts_s", (symbol,))
        return [Quote(ts_s=r[0], bid=r[1], bid_qty=r[2], ask=r[3], ask_qty=r[4], high=r[5], low=r[6]) for r in rows]


def _cell(samples: list[dict], ttl: int, inference: dict) -> dict:
    by_time: dict[int, list[float]] = defaultdict(list)
    for s in samples:
        by_time[s["t"]].append(s["costs"][f"MAKER_FIRST_{ttl}"] - s["costs"]["TAKER"])
    series = [statistics.fmean(by_time[t]) for t in sorted(by_time)]
    cell = {"samples": len(samples), "decision_times": len(series),
            "taker_cost_bps_mean": statistics.fmean(s["costs"]["TAKER"] for s in samples) if samples else None,
            "maker_first_cost_bps_mean": (statistics.fmean(s["costs"][f"MAKER_FIRST_{ttl}"] for s in samples)
                                          if samples else None),
            "fill_rate": statistics.fmean(s["costs"][f"FILLED_{ttl}"] for s in samples) if samples else None,
            "mean_diff_bps": statistics.fmean(series) if series else None,
            "ci_low_bps": None, "ci_high_bps": None, "verdict": "INSUFFICIENT"}
    if len(series) >= 2:
        means = circular_block_bootstrap_means(series, r=int(inference["bootstrap"]["replicates"]),
                                               seed=int(inference["bootstrap"]["seed"]))
        alpha = 1.0 - float(inference["ci_level"])
        lo, hi = (float(x) for x in np.quantile(means, [alpha / 2, 1 - alpha / 2]))
        cell.update(ci_low_bps=lo, ci_high_bps=hi, verdict=verdict(lo, hi))
    return cell


def run(spec: dict, db: Path, symbols: list[str] | None = None) -> dict:
    fees = FeeSchedule(maker_bps=float(spec["fees_bps"]["maker"]), taker_bps=float(spec["fees_bps"]["taker"]))
    ttls = tuple(int(t) for t in spec["policies"]["ttl_s"])
    latency = int(spec["latency_s"])
    notional = float(spec["notional_usdt"])
    span = latency + max(ttls) + latency + MAX_GAP_S
    with closing(sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)) as conn:
        symbols = symbols or [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM stream_1s ORDER BY symbol")]
        first, last = conn.execute("SELECT MIN(ts_s), MAX(ts_s) FROM stream_1s").fetchone()
    samples: dict[tuple[str, str], list[dict]] = defaultdict(list)
    per_symbol: dict[str, dict] = {}
    for symbol in symbols:
        quotes = _load(db, symbol)
        if not quotes:
            continue
        ts = [q.ts_s for q in quotes]
        kept = 0
        for cls, cfg in spec["order_classes"].items():
            every = int(cfg["decision_every_s"])
            t = -(-(ts[0] + MAX_GAP_S) // every) * every
            while t + span <= ts[-1]:
                lo, hi = bisect.bisect_left(ts, t - MAX_GAP_S), bisect.bisect_right(ts, t + span)
                window = quotes[lo:hi]
                for side in spec["sides"]:
                    for rule in spec["fill_rules"]:
                        costs = sample_costs(window, decision_s=t, side=side, notional=notional, ttls=ttls,
                                             fees=fees, latency_s=latency, rule=rule)
                        if costs is not None:
                            samples[(cls, rule)].append({"symbol": symbol, "t": t, "side": side, "costs": costs})
                            kept += 1
                t += every
        per_symbol[symbol] = {"quotes": len(quotes), "samples": kept}
    classes: dict[str, dict] = {}
    for cls in spec["order_classes"]:
        classes[cls] = {rule: {f"MAKER_FIRST_{ttl}": _cell(samples[(cls, rule)], ttl, spec["inference"])
                               for ttl in ttls} for rule in spec["fill_rules"]}
    if 60 in ttls:  # per-symbol view of one cell (information only)
        strict_60: dict[str, list[float]] = defaultdict(list)
        for s in samples[("A_any_time", "strict")]:
            strict_60[s["symbol"]].append(s["costs"]["MAKER_FIRST_60"] - s["costs"]["TAKER"])
        for symbol, diffs in strict_60.items():
            per_symbol[symbol]["A_strict_ttl60_mean_diff_bps"] = statistics.fmean(diffs)
    condition = any(cell["verdict"] == "MEASURABLE_SAVING"
                    for cls in classes.values() for cell in cls["strict"].values())
    return {"window": {"first_ts_s": first, "last_ts_s": last,
                       "first_utc": datetime.fromtimestamp(first, tz=timezone.utc).isoformat(),
                       "last_utc": datetime.fromtimestamp(last, tz=timezone.utc).isoformat()},
            "classes": classes, "per_symbol": per_symbol, "step_2_cost_condition": condition}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--db", type=Path, default=Path("data/market_streams/stream_1s.db"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--symbols", nargs="*")
    args = parser.parse_args(argv)
    raw = args.spec.read_bytes()
    spec = json.loads(raw)
    result = {"study_id": spec["study_id"], "spec_path": str(args.spec), "spec_sha256": hashlib.sha256(raw).hexdigest(),
              "generated_utc": datetime.now(timezone.utc).isoformat(), **run(spec, args.db, args.symbols)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"step_2_cost_condition": result["step_2_cost_condition"],
                      "strict": {cls: {k: (v["mean_diff_bps"], v["ci_high_bps"], v["verdict"])
                                       for k, v in cells["strict"].items()}
                                 for cls, cells in result["classes"].items()}}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
