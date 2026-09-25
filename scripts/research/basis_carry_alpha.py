"""Phase 12 basis/carry offline research (pre-registered).

Reads basis-v1 (data/basis_research) + funding maps, computes only the
pre-registered H1/H2/H3 cells. Research-only; no production imports, no PnL
claims beyond documented approximations.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/research"))
import basis_dataset  # noqa: E402  (same research namespace)

EXPECTED_FP = "070aa1d3000e20bae244538a93bf0fa34243e355c100e65e45621f039cb5b7c2"
DATA = ROOT / "data/basis_research/normalized_basis_1h_common.csv"
OUT = ROOT / "data/basis_research/research_results"
FUNDING = {
    "BTCUSDT": ROOT / "data/experiment1b_research/raw/BTCUSDT-funding.csv",
    "ETHUSDT": ROOT / "data/experiment1b_research/raw/ETHUSDT-funding.csv",
    "SOLUSDT": ROOT / "data/production_alpha/sol_usdt/raw/funding.csv",
}

WINDOWS = (24, 72, 168)
HORIZONS = (1, 4, 12)
SPLITS = ("TRAIN", "VALIDATION", "OOS")
VAL = pd.Timestamp("2025-01-01T00:00:00Z")
OOS = pd.Timestamp("2026-01-01T00:00:00Z")


def verify_fingerprint(expected: str) -> bool:
    df = pd.read_csv(DATA)
    return basis_dataset.dataset_fingerprint(df) == expected


def latest_funding_before(funding: pd.DataFrame, close_ms: int) -> float:
    prior = funding[funding["funding_time_ms"] < close_ms]
    if prior.empty:
        return float("nan")
    return float(prior.iloc[-1]["funding_rate"])


def rolling_z(basis: pd.Series, window: int) -> pd.Series:
    mean = basis.rolling(window).mean()
    std = basis.rolling(window).std(ddof=0)
    return (basis - mean) / std


def extreme_tail(z: pd.Series) -> pd.Series:
    return pd.Series(
        np.where(z >= 1.0, "pos", np.where(z <= -1.0, "neg", "none")),
        index=z.index,
    )


def future_change(series: pd.Series, horizon: int) -> pd.Series:
    return series.shift(-horizon) - series


def period_of(dt: pd.Series) -> pd.Series:
    return pd.Series(
        np.where(dt < VAL, "TRAIN", np.where(dt < OOS, "VALIDATION", "OOS")),
        index=dt.index,
    )


def h1_cells(df: pd.DataFrame) -> dict:
    out: dict = {}
    df = df.copy().sort_values("open_time_ms").reset_index(drop=True)
    for sym, g in df.groupby("symbol"):
        g = g.reset_index(drop=True)
        for w in WINDOWS:
            z = rolling_z(g["basis_pct"], w)
            tail = extreme_tail(z)
            for h in HORIZONS:
                chg = future_change(g["basis_pct"], h)
                for t in ("pos", "neg"):
                    rows = g.loc[(tail == t) & chg.notna()].copy()
                    rows["period"] = period_of(rows["dt"])
                    rows["chg"] = chg.loc[rows.index]
                    # non-overlap step H
                    for period in SPLITS:
                        seg = rows[rows["period"] == period].iloc[::h]
                        key = f"{sym}|w{w}|h{h}|{t}|{period}"
                        out[key] = {
                            "n": int(len(seg)),
                            "mean_future_basis_change": (
                                float(seg["chg"].mean()) if len(seg) else None
                            ),
                            "median_future_basis_change": (
                                float(seg["chg"].median()) if len(seg) else None
                            ),
                        }
    return out


def _ols(y: np.ndarray, x: np.ndarray) -> dict:
    mask = np.isfinite(y) & np.isfinite(x)
    x = x[mask]
    y = y[mask]
    if len(x) < 30:
        return {"n": int(len(x)), "slope": None}
    xm = x - x.mean()
    slope = float((xm * (y - y.mean())).sum() / (xm**2).sum())
    resid = y - (y.mean() + slope * xm)
    se = float(np.sqrt((resid**2).sum() / (len(x) - 2) / (xm**2).sum()))
    return {"n": int(len(x)), "slope": slope, "t": slope / se if se > 0 else 0.0}


def _feature_frames(df: pd.DataFrame) -> dict:
    df = df.copy().sort_values("open_time_ms").reset_index(drop=True)
    out: dict = {}
    for sym, g in df.groupby("symbol"):
        g = g.reset_index(drop=True)
        funding = pd.read_csv(FUNDING[sym]).sort_values("funding_time_ms")
        fund_rates = [
            latest_funding_before(funding, int(c)) for c in g["close_time_ms"]
        ]
        out[sym] = {
            "g": g,
            "fund": pd.Series(fund_rates, index=g.index),
            "period": period_of(g["dt"]),
            "basis": g["basis_pct"].reset_index(drop=True),
        }
    return out


def h2_h3_cells(df: pd.DataFrame) -> tuple[dict, dict]:
    feats = _feature_frames(df)
    h2: dict = {}
    h3: dict = {}
    for sym, f in feats.items():
        g = f["g"]
        spot_ret = {h: g["close_spot"].pct_change(h).shift(-h) for h in HORIZONS}
        perp_ret = {h: g["close_perp"].pct_change(h).shift(-h) for h in HORIZONS}
        basis_z = {w: rolling_z(f["basis"], w) for w in WINDOWS}
        for h in HORIZONS:
            for period in SPLITS:
                mask = (f["period"] == period).to_numpy()
                idx = np.where(mask)[0][::h]
                idx = idx[idx + h < len(g)]
                for market, rets in (("spot", spot_ret), ("perp", perp_ret)):
                    y = rets[h].to_numpy()[idx]
                    for w in WINDOWS:
                        x = basis_z[w].to_numpy()[idx]
                        h2[f"{sym}|h{h}|{market}|w{w}|{period}"] = _ols(y, x)
                yp = perp_ret[h].to_numpy()[idx]
                xb = g["basis_pct"].to_numpy()[idx]
                xf = f["fund"].to_numpy()[idx]
                h3[f"{sym}|h{h}|basis|{period}"] = _ols(yp, xb)
                h3[f"{sym}|h{h}|funding|{period}"] = _ols(yp, xf)
                # both: incremental slope of basis controlling funding via OLS residual
                valid = np.isfinite(yp) & np.isfinite(xb) & np.isfinite(xf)
                if valid.sum() >= 30:
                    x = np.column_stack([xb[valid], xf[valid], np.ones(valid.sum())])
                    coef, *_ = np.linalg.lstsq(x, yp[valid], rcond=None)
                    h3[f"{sym}|h{h}|both_basis_slope|{period}"] = {
                        "n": int(valid.sum()),
                        "basis_slope": float(coef[0]),
                    }
    return h2, h3


def main() -> None:
    if not verify_fingerprint(EXPECTED_FP):
        raise SystemExit("FAIL CLOSED: basis-v1 fingerprint mismatch")
    df = pd.read_csv(DATA)
    df["dt"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    OUT.mkdir(parents=True, exist_ok=True)
    h1 = h1_cells(df)
    h2, h3 = h2_h3_cells(df)
    (OUT / "basis_carry_h1.json").write_text(json.dumps(h1, indent=2), encoding="utf-8")
    (OUT / "basis_carry_h2.json").write_text(json.dumps(h2, indent=2), encoding="utf-8")
    (OUT / "basis_carry_h3.json").write_text(json.dumps(h3, indent=2), encoding="utf-8")
    print(json.dumps({"h1_cells": len(h1), "h2_cells": len(h2), "h3_cells": len(h3)}))


if __name__ == "__main__":
    main()
