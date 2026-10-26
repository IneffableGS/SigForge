"""Replay RegimeEngineV3 thresholds per timeframe on universe v2 bars (research only).

The canonical engine uses one trend-gap threshold (|MA20-MA50|/MA50 > 2%) and
one volatility threshold (14-bar mean (high-low)/close > 3.5%) for every bar
size, although both indicators grow with the bar's time span (~sqrt(time)).
This compares, per timeframe:

* ``current``: the engine as it is;
* ``scaled``:  both thresholds x sqrt(bar_hours / 24) (1d = reference).

Labels are the engine's own soft scores (same sigmoid slopes) on rolling,
point-in-time indicators. Informativeness over the next ``H`` bars:

* volatility: mean future range of high_volatility bars / of the others (>1
  means the label anticipates volatility);
* trend: share of trending bars whose next-H return has the sign of
  MA20 - MA50, minus the same share on ranging bars (> 0 means "trending" marks
  persistence).

Usage:
    python scripts/research/regime_threshold_replay.py [--data-dir data] [--out PATH]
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
import pandas as pd

from sigforge.layer2_factor.universe_factor_panels import OHLCV_DB, PANEL_DIR
from sigforge.layer2_forecast import regime_engine_v3 as engine

BAR_HOURS = {"1h": 1, "4h": 4, "1d": 24}
H = 6  # future bars for the informativeness checks
K2, K3 = 200.0, 350.0  # RegimeEngineV3 defaults


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -60, 60)))


def labels(gap: np.ndarray, vol: np.ndarray, t_gap: float, t_vol: float) -> np.ndarray:
    hv = _sigmoid(K2 * (vol - t_vol))
    tr = _sigmoid(K3 * (gap - t_gap))
    rg = np.clip(1.0 - np.maximum(hv, tr), 0.0, None)
    stacked = np.vstack([tr, rg, hv])  # same order as the engine's dict
    return np.array(["trending", "ranging", "high_volatility"])[np.argmax(stacked, axis=0)]


def scan(df: pd.DataFrame, t_gap: float, t_vol: float) -> dict:
    close, high, low = df["close"], df["high"], df["low"]
    ma20, ma50 = close.rolling(20).mean(), close.rolling(50).mean()
    gap = ((ma20 - ma50).abs() / ma50).to_numpy()
    rng = ((high - low) / close)
    vol = rng.rolling(14).mean().to_numpy()
    fut_rng = rng[::-1].rolling(H).mean()[::-1].shift(-1).to_numpy()
    fut_ret = (close.shift(-H) / close - 1.0).to_numpy()
    sign = np.sign((ma20 - ma50).to_numpy())
    ok = ~(np.isnan(gap) | np.isnan(vol) | np.isnan(fut_rng) | np.isnan(fut_ret))
    lab = labels(gap[ok], vol[ok], t_gap, t_vol)
    fr, fret, sg = fut_rng[ok], fut_ret[ok], sign[ok]
    share = {name: float(np.mean(lab == name)) for name in ("trending", "ranging", "high_volatility")}
    hv, other = fr[lab == "high_volatility"], fr[lab != "high_volatility"]
    vol_ratio = float(hv.mean() / other.mean()) if len(hv) >= 30 and len(other) else None
    persist = lambda m: float(np.mean(np.sign(fret[m]) == sg[m])) if m.sum() >= 30 else None  # noqa: E731
    p_tr, p_rg = persist(lab == "trending"), persist(lab == "ranging")
    return {"n": int(ok.sum()), "share": share, "vol_ratio": vol_ratio,
            "trend_persistence_minus_ranging": (p_tr - p_rg) if p_tr is not None and p_rg is not None else None}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default="data/research/regime_threshold_replay.json")
    args = parser.parse_args(argv)
    db = Path(args.data_dir) / PANEL_DIR / OHLCV_DB
    report: dict = {"generated_at": datetime.now(timezone.utc).isoformat(), "horizon_bars": H,
                    "base_thresholds": {"trend_gap": engine._TREND_THRESHOLD, "volatility": engine._VOL_THRESHOLD},
                    "timeframes": {}}
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for tf, hours in BAR_HOURS.items():
            scale = math.sqrt(hours / 24)
            variants = {"current": (engine._TREND_THRESHOLD, engine._VOL_THRESHOLD),
                        "scaled": (engine._TREND_THRESHOLD * scale, engine._VOL_THRESHOLD * scale)}
            per_variant: dict = {name: [] for name in variants}
            symbols = [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM ohlcv_history WHERE timeframe=?", (tf,))]
            for s in symbols:
                df = pd.read_sql_query("SELECT ts, high, low, close FROM ohlcv_history WHERE symbol=? AND timeframe=? "
                                       "ORDER BY ts", conn, params=(s, tf))
                for name, (tg, tv) in variants.items():
                    per_variant[name].append(scan(df, tg, tv))
            summary = {}
            for name, rows in per_variant.items():
                def med(key, sub=None, rows=rows):
                    vals = [(r[key][sub] if sub else r[key]) for r in rows]
                    vals = [v for v in vals if v is not None]
                    return float(np.median(vals)) if vals else None
                summary[name] = {
                    "thresholds": {"trend_gap": round(variants[name][0], 5), "volatility": round(variants[name][1], 5)},
                    "median_share": {k: med("share", k) for k in ("trending", "ranging", "high_volatility")},
                    "median_vol_ratio": med("vol_ratio"),
                    "median_trend_persistence_minus_ranging": med("trend_persistence_minus_ranging"),
                    "symbols_with_vol_ratio": sum(1 for r in rows if r["vol_ratio"] is not None),
                }
            report["timeframes"][tf] = {"symbols": len(symbols), **summary}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["timeframes"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
