"""Walk-forward evaluation of the HAR volatility model on universe v2 1h bars (OI-11 step 1).

Research evidence only: the model is not wired into sizing. For each symbol,
non-overlapping 24 h forecasts are scored against the realized log variance,
versus the trailing-24 h (random-walk) and trailing-30-day baselines, with QLIKE and
MSE on log variance and Diebold-Mariano t-statistics.

Usage:
    python scripts/research/vol_model_eval.py [--data-dir data] [--out data/research/vol_model_eval.json]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from sigforge.layer2_factor.universe_factor_panels import OHLCV_DB, PANEL_DIR
from sigforge.layer2_forecast.volatility import evaluate, walk_forward


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default="data/research/vol_model_eval.json")
    args = parser.parse_args(argv)

    db = Path(args.data_dir) / PANEL_DIR / OHLCV_DB
    per_symbol = {}
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        symbols = [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM ohlcv_history WHERE timeframe='1h'")]
        for s in sorted(symbols):
            closes = [r[0] for r in conn.execute(
                "SELECT close FROM ohlcv_history WHERE symbol=? AND timeframe='1h' ORDER BY ts", (s,))]
            per_symbol[s] = evaluate(walk_forward(closes))
    scored = [v for v in per_symbol.values() if v.get("n")]
    summary = {
        "symbols": len(scored),
        "har_beats_naive_qlike": sum(1 for v in scored if v["qlike_har"] < v["qlike_naive"]),
        "har_beats_naive_mse": sum(1 for v in scored if v["mse_log_har"] < v["mse_log_naive"]),
        "dm_mse_significant_better": sum(1 for v in scored if v["dm_mse_har_vs_naive"] < -1.96),
        "har_beats_monthly_mse": sum(1 for v in scored if v["mse_log_har"] < v["mse_log_monthly"]),
        "dm_mse_significant_better_vs_monthly": sum(1 for v in scored if v["dm_mse_har_vs_monthly"] < -1.96),
        "har_beats_monthly_qlike": sum(1 for v in scored if v["qlike_har"] < v["qlike_monthly"]),
        "median_mse_log_monthly": float(np.median([v["mse_log_monthly"] for v in scored])) if scored else None,
        "median_qlike_monthly": float(np.median([v["qlike_monthly"] for v in scored])) if scored else None,
        "median_qlike_har": float(np.median([v["qlike_har"] for v in scored])) if scored else None,
        "median_qlike_naive": float(np.median([v["qlike_naive"] for v in scored])) if scored else None,
        "median_mse_log_har": float(np.median([v["mse_log_har"] for v in scored])) if scored else None,
        "median_mse_log_naive": float(np.median([v["mse_log_naive"] for v in scored])) if scored else None,
    }
    report = {"generated_at": datetime.now(timezone.utc).isoformat(),
              "kind": "research evaluation (OI-11 step 1), not wired into sizing",
              "model": "HAR-RV on 1h log returns, horizon 24h, monthly refit, walk-forward",
              "summary": summary, "per_symbol": per_symbol}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
