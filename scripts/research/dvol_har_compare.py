"""DVOL (Deribit implied vol) vs the HAR realized-vol model, next-24 h RV of BTC / ETH (research only).

Exploratory, not governed: it does not touch the HAR model's frozen coefficients
or its single prospective evaluation (HG-VOL-PAPER-1026).

On the HAR walk-forward points (``layer2_forecast.volatility.walk_forward``:
non-overlapping 24 h forecasts from 1h closes of the universe v2 store, refit
every 30 days on past samples only) that fall inside the DVOL history
(data/deribit/dvol.db), four forecasts of log RV(next 24 h) are compared:

* ``har``         - the walk-forward HAR forecast;
* ``dvol_raw``    - log((DVOL / 100)^2 / 365): implied 30-day variance per day;
* ``dvol_mapped`` - log RV = a + b log IV fitted on earlier points only (removes
                    the variance-risk-premium bias; refit like HAR);
* ``har_dvol``    - HAR features plus log IV, fitted on earlier points only.

DVOL at a forecast time is the close of the last hourly candle that ended at or
before it. Losses: QLIKE and MSE on log RV; Diebold-Mariano t vs ``har``
(negative = better than HAR).

Usage:
    python scripts/research/dvol_har_compare.py --out data/research/dvol_vs_har_20261026.json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from bisect import bisect_right
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from sigforge.layer2_forecast import volatility as har

HOUR_MS = 3_600_000
PAIRS = {"BTC": "BTC/USDT", "ETH": "ETH/USDT"}
MIN_FIT = 60  # earlier points before the DVOL-based fits forecast


def load_closes(ohlcv_db: Path, symbol: str) -> tuple[list[int], list[float]]:
    with sqlite3.connect(f"file:{ohlcv_db.as_posix()}?mode=ro", uri=True) as conn:
        rows = conn.execute("SELECT ts, close FROM ohlcv_history WHERE timeframe='1h' AND symbol=? ORDER BY ts",
                            (symbol,)).fetchall()
    ts = [int(datetime.fromisoformat(t).timestamp() * 1000) for t, _ in rows]
    return ts, [float(c) for _, c in rows]


def load_dvol(dvol_db: Path, currency: str) -> list[tuple[int, float]]:
    with sqlite3.connect(f"file:{dvol_db.as_posix()}?mode=ro", uri=True) as conn:
        return [(int(t) + HOUR_MS, float(c)) for t, c in conn.execute(  # keyed by candle close time
            "SELECT ts_ms, close FROM dvol_1h WHERE currency=? ORDER BY ts_ms", (currency,))]


def dvol_at(series: list[tuple[int, float]], keys: list[int], when_ms: int) -> float | None:
    i = bisect_right(keys, when_ms) - 1
    if i < 0 or when_ms - series[i][0] > 2 * HOUR_MS:  # no stale fill across gaps
        return None
    return series[i][1]


def _walk_fit(xs: list[np.ndarray], ys: list[float]) -> list[float | None]:
    """Prediction for each point from a least-squares fit on earlier points only."""
    out: list[float | None] = []
    for i in range(len(ys)):
        if i < MIN_FIT:
            out.append(None)
            continue
        design = np.column_stack([np.ones(i), np.asarray(xs[:i])])
        coef, *_ = np.linalg.lstsq(design, np.asarray(ys[:i]), rcond=None)
        out.append(float(coef[0] + np.asarray(xs[i]) @ coef[1:]))
    return out


def compare(ts: list[int], closes: list[float], dvol: list[tuple[int, float]]) -> dict:
    points = har.walk_forward(closes)
    r = har.log_returns(closes)
    keys = [k for k, _ in dvol]
    rows = []
    for p in points:
        when = ts[p.t] + HOUR_MS  # close of the last bar the features use
        iv = dvol_at(dvol, keys, when)
        if iv is None or iv <= 0:
            continue
        log_iv_var = float(np.log((iv / 100.0) ** 2 / 365.0))
        rows.append((p, log_iv_var, har.features_at(r, p.t)))
    if len(rows) <= MIN_FIT:
        return {"n": len(rows)}
    y = [p.log_rv_true for p, _, _ in rows]
    mapped = _walk_fit([np.array([iv]) for _, iv, _ in rows], y)
    combo = _walk_fit([np.append(x, iv) for _, iv, x in rows], y)
    keep = [i for i in range(len(rows)) if mapped[i] is not None and combo[i] is not None]
    yt = np.asarray([y[i] for i in keep])
    preds = {
        "har": np.asarray([rows[i][0].har for i in keep]),
        "dvol_raw": np.asarray([rows[i][1] for i in keep]),
        "dvol_mapped": np.asarray([mapped[i] for i in keep]),
        "har_dvol": np.asarray([combo[i] for i in keep]),
        "naive_24h": np.asarray([rows[i][0].naive for i in keep]),
    }
    q = {k: np.exp(yt - v) - (yt - v) - 1.0 for k, v in preds.items()}
    m = {k: (yt - v) ** 2 for k, v in preds.items()}
    first = ts[rows[keep[0]][0].t]
    return {
        "n": len(keep), "first_forecast_utc": datetime.fromtimestamp(first / 1000, timezone.utc).isoformat(),
        "qlike": {k: round(float(v.mean()), 4) for k, v in q.items()},
        "mse_log": {k: round(float(v.mean()), 4) for k, v in m.items()},
        "dm_qlike_vs_har": {k: round(har.diebold_mariano(q[k], q["har"]), 2) for k in q if k != "har"},
        "dm_mse_vs_har": {k: round(har.diebold_mariano(m[k], m["har"]), 2) for k in m if k != "har"},
        "mean_log_bias": {k: round(float(np.mean(v - yt)), 3) for k, v in preds.items()},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ohlcv-db", type=Path, default=Path("data/panels_v2/ohlcv_v2.db"))
    ap.add_argument("--dvol-db", type=Path, default=Path("data/deribit/dvol.db"))
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    report = {"generated_at_utc": datetime.now(timezone.utc).isoformat(), "governed": False, "results": {}}
    for cur, symbol in PAIRS.items():
        ts, closes = load_closes(args.ohlcv_db, symbol)
        res = compare(ts, closes, load_dvol(args.dvol_db, cur))
        report["results"][cur] = res
        print(cur, json.dumps(res), flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
