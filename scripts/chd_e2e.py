"""Real-data E2E: canonical dataset -> H-XSEC-4H loader/evaluator contract.

This harness loads a canonical CryptoHFTData dataset through the same loader
contract used by the H-XSEC scripts (OHLCVBar rows, common grid, causal
funding alignment) and exercises the canonical evaluator with the FROZEN
pre-registered reference cell (k=24, h=24, top-3).

It reports ONLY data-quality and causal-mechanics facts (counts, alignment,
timestamps, funding coverage, entry/exit bounds). It deliberately emits NO
edge, CI, SNR, or win-rate statistics: this is a data-reality E2E, NOT a
Discovery run and NOT research evidence.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.evaluator import evaluate_signal_array
from sigforge.layer7_evolution.research.validation import (
    base_round_trip_cost_bps,
    funding_bps_per_bar,
)
from sigforge.research_data.canonical import SYMBOLS_19, align_funding


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default="data/cryptohftdata_window")
    p.add_argument("--k", type=int, default=24)
    p.add_argument("--horizon", type=int, default=24)
    p.add_argument("--top-n", type=int, default=3)
    return p.parse_args()


def load_klines(root: Path, symbol: str) -> list[OHLCVBar]:
    exchange = f"{symbol}USDT"
    path = root / f"{exchange}-klines-4h.csv"
    bars: list[OHLCVBar] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            bars.append(
                OHLCVBar(
                    timestamp=int(row["timestamp"]),
                    open=float(row["open"]),
                    high=float(row["high"]),
                    low=float(row["low"]),
                    close=float(row["close"]),
                    volume=float(row["volume"]),
                )
            )
    return bars


def load_funding(root: Path, symbol: str) -> list[tuple[int, float]]:
    exchange = f"{symbol}USDT"
    path = root / "funding" / f"{exchange}.csv"
    rows: list[tuple[int, float]] = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append((int(row["funding_time_ms"]), float(row["funding_rate"])))
    return rows


def build_signals(
    aligned: dict[str, list[OHLCVBar]], *, k: int, top_n: int
) -> dict[str, list[int]]:
    n = len(aligned[SYMBOLS_19[0]])
    frame = pd.DataFrame({s: [b.close for b in aligned[s]] for s in SYMBOLS_19})
    rets = frame / frame.shift(k) - 1.0
    signals: dict[str, list[int]] = {s: [0] * n for s in SYMBOLS_19}
    for t in range(k, n):
        row = rets.iloc[t]
        if row.notna().sum() < 2 * top_n:
            continue
        ranks = row.rank(method="first", ascending=True)
        for symbol in SYMBOLS_19:
            r = int(ranks[symbol])
            if r <= top_n:
                signals[symbol][t] = -1
            elif r > len(SYMBOLS_19) - top_n:
                signals[symbol][t] = +1
    return signals


def main() -> int:
    args = parse_args()
    root = Path(args.root)
    bars_by_symbol = {s: load_klines(root, s) for s in SYMBOLS_19}
    funding_raw = {s: load_funding(root, s) for s in SYMBOLS_19}
    grid = sorted(
        set.intersection(*[set(b.timestamp for b in bars_by_symbol[s]) for s in SYMBOLS_19])
    )
    grid_set = set(grid)
    aligned = {s: [b for b in bars_by_symbol[s] if b.timestamp in grid_set] for s in SYMBOLS_19}
    funding_aligned = {
        s: align_funding(aligned[s], funding_raw[s]) for s in SYMBOLS_19
    }
    signals = build_signals(aligned, k=args.k, top_n=args.top_n)
    cost_bps = base_round_trip_cost_bps()

    # data-quality facts
    per_symbol: dict[str, dict] = {}
    quality_problems: list[str] = []
    for symbol in SYMBOLS_19:
        bars = aligned[symbol]
        ts = [b.timestamp for b in bars]
        dup = len(ts) - len(set(ts))
        gaps = sum(1 for a, b in zip(ts, ts[1:]) if b - a != 14_400_000)
        missing = len(grid) - len(ts)
        bad_ohlcv = sum(
            1
            for b in bars
            if not (b.open > 0 and b.high > 0 and b.low > 0 and b.close > 0)
            or not (b.high >= max(b.open, b.close) and b.low <= min(b.open, b.close))
            or b.volume < 0
        )
        funding_none = sum(1 for r in funding_aligned[symbol] if r is None)
        per_symbol[symbol] = {
            "bars": len(ts),
            "duplicates": dup,
            "gaps": gaps,
            "missing_grid_bars": missing,
            "ohlcv_problems": bad_ohlcv,
            "funding_none": funding_none,
            "funding_coverage_pct": round(100 * (1 - funding_none / max(len(ts), 1)), 4),
            "first_ts_utc": datetime.fromtimestamp(ts[0] / 1000, tz=timezone.utc).isoformat(),
            "last_ts_utc": datetime.fromtimestamp(ts[-1] / 1000, tz=timezone.utc).isoformat(),
        }
        if dup or gaps or missing or bad_ohlcv or funding_none:
            quality_problems.append(
                f"{symbol}: dup={dup} gaps={gaps} missing={missing} "
                f"ohlcv={bad_ohlcv} funding_none={funding_none}"
            )

    # causal mechanics through the frozen reference cell (no research stats)
    n = len(grid)
    records_total = 0
    direction_counts = {"long": 0, "short": 0}
    per_symbol_records: dict[str, int] = {}
    entry_exit_ok = True
    for symbol in SYMBOLS_19:
        bars = aligned[symbol]
        funding_bps = funding_bps_per_bar(funding_aligned[symbol], args.horizon, bar_hours=4)
        records: list = []
        evaluate_signal_array(
            bars=bars,
            signals=signals[symbol],
            regimes=None,
            horizon=args.horizon,
            cost_bps=cost_bps,
            start_idx=args.k,
            sampling_interval=args.horizon,
            end_idx=n - 1,
            funding_bps=funding_bps,
            records=records,
        )
        for r in records:
            records_total += 1
            direction_counts["long" if r.direction == 1 else "short"] += 1
            # causal bounds: entry at t+1 open, exit at t+1+horizon close
            if r.index + 1 + args.horizon >= len(bars):
                entry_exit_ok = False
            if r.net_bps is None:
                entry_exit_ok = False
        per_symbol_records[symbol] = len(records)

    report = {
        "harness": "scripts/chd_e2e.py",
        "root": str(root.resolve()),
        "k": args.k,
        "horizon": args.horizon,
        "top_n": args.top_n,
        "grid_bars": len(grid),
        "grid_first_utc": datetime.fromtimestamp(grid[0] / 1000, tz=timezone.utc).isoformat(),
        "grid_last_utc": datetime.fromtimestamp(grid[-1] / 1000, tz=timezone.utc).isoformat(),
        "symbols_loaded": len(SYMBOLS_19),
        "per_symbol": per_symbol,
        "quality_problems": quality_problems,
        "evaluator_mechanics": {
            "records_produced": records_total,
            "direction_counts": direction_counts,
            "per_symbol_records": per_symbol_records,
            "entry_exit_bounds_ok": entry_exit_ok,
            "note": "mechanics only; no edge/CI/SNR/win-rate emitted; not a Discovery run",
        },
        "fingerprint": (root / "fingerprint.txt").read_text(encoding="utf-8").strip()
        if (root / "fingerprint.txt").exists()
        else None,
        "verdict": "PASS" if not quality_problems and entry_exit_ok else "FAIL",
        "ran_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    out = Path("docs/audits/2026-08-27-cryptohftdata-e2e/e2e_report.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
