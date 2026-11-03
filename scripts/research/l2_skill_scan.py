"""Exploratory forecast layer skill scan on the universe v2 bars (OI-11 planning; not governed evidence).

Two questions, both point-in-time on fully closed bars:

(a) volatility: does trailing 24h realized volatility (1h log returns) predict
    the next 24h realized volatility better than the cross-time mean? Reports
    the Spearman correlation and the out-of-sample R^2 of a one-feature HAR-style
    fit (fitted on the first half, scored on the second half).
(b) cross-section: rank IC (Spearman across the 20 symbols) of the existing 4h
    panel factors against the next 4h return, per timestamp, then mean / t-stat.

Usage:
    python scripts/research/l2_skill_scan.py [--data-dir data] [--out data/research/l2_skill_scan.json]
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

from sigforge.layer2_factor.universe_factor_panels import OHLCV_DB, PANEL_DIR, panel_db_path


def realized_vol_scan(closes: list[float], window: int = 24) -> dict:
    r = np.diff(np.log(np.asarray(closes, dtype=float)))
    past, future = [], []
    for t in range(window, len(r) - window, window):  # non-overlapping 24h blocks
        past.append(float(np.sqrt(np.sum(r[t - window:t] ** 2))))
        future.append(float(np.sqrt(np.sum(r[t:t + window] ** 2))))
    past_a, fut_a = np.asarray(past), np.asarray(future)
    n = len(past_a)
    if n < 20:
        return {"n": n}
    half = n // 2
    x_tr, y_tr, x_te, y_te = np.log(past_a[:half]), np.log(fut_a[:half]), np.log(past_a[half:]), np.log(fut_a[half:])
    slope, intercept = np.polyfit(x_tr, y_tr, 1)
    pred = intercept + slope * x_te
    sse = float(np.sum((y_te - pred) ** 2))
    sst = float(np.sum((y_te - y_tr.mean()) ** 2))  # benchmark: training-period mean
    return {"n": n, "spearman": float(spearmanr(past_a, fut_a).statistic),
            "oos_r2_vs_train_mean": 1.0 - sse / sst if sst else None, "slope": float(slope)}


def cross_section_ic(panel_db: Path, factors: tuple[str, ...], horizon: str) -> dict:
    with sqlite3.connect(f"file:{panel_db.as_posix()}?mode=ro", uri=True) as conn:
        fv = conn.execute("SELECT ts, symbol, factor_id, value FROM factor_values").fetchall()
        fr = conn.execute("SELECT ts, symbol, horizon, return_pct FROM forward_returns WHERE horizon = ?",
                          (horizon,)).fetchall()
    # forward_returns(ts) is the return over the bar starting at ts; the factor at
    # ts uses bars closed before ts, so (factor(ts), forward(ts)) is point-in-time.
    fwd = {(ts, s): v for ts, s, _, v in fr}
    out = {}
    for factor in factors:
        by_ts: dict[str, list[tuple[float, float]]] = {}
        for ts, s, fid, v in fv:
            if fid == factor and (ts, s) in fwd and v is not None:
                by_ts.setdefault(ts, []).append((v, fwd[(ts, s)]))
        ics = [float(spearmanr([a for a, _ in rows], [b for _, b in rows]).statistic)
               for rows in by_ts.values() if len(rows) >= 10]
        ics = [x for x in ics if not math.isnan(x)]
        mean = float(np.mean(ics)) if ics else None
        sd = float(np.std(ics, ddof=1)) if len(ics) > 1 else None
        out[factor] = {"timestamps": len(ics), "mean_ic": mean,
                       "t_stat": mean / (sd / math.sqrt(len(ics))) if mean is not None and sd else None,
                       "share_positive": float(np.mean([x > 0 for x in ics])) if ics else None}
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default="data/research/l2_skill_scan.json")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)

    vol = {}
    with sqlite3.connect(f"file:{(data / PANEL_DIR / OHLCV_DB).as_posix()}?mode=ro", uri=True) as conn:
        symbols = [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM ohlcv_history WHERE timeframe='1h'")]
        for s in sorted(symbols):
            closes = [r[0] for r in conn.execute(
                "SELECT close FROM ohlcv_history WHERE symbol=? AND timeframe='1h' ORDER BY ts", (s,))]
            vol[s] = realized_vol_scan(closes)
    ic = cross_section_ic(panel_db_path(data, "4h"), ("ret_4h", "ret_24h", "vol_24h"), "4h")
    vals = [v for v in vol.values() if v.get("oos_r2_vs_train_mean") is not None]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "kind": "exploratory (OI-11 planning), not governed evidence",
        "volatility_24h": {"per_symbol": vol,
                           "median_spearman": float(np.median([v["spearman"] for v in vals])) if vals else None,
                           "median_oos_r2": float(np.median([v["oos_r2_vs_train_mean"] for v in vals])) if vals else None},
        "cross_section_4h_ic": ic,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"volatility_median_spearman": report["volatility_24h"]["median_spearman"],
                      "volatility_median_oos_r2": report["volatility_24h"]["median_oos_r2"],
                      "cross_section_4h_ic": ic}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
