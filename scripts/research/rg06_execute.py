"""RG-06 Research Execution — 42-cell preregistered strict fixed grid.

Executes the revised DEC-RESEARCH-ALPHA-2026-09-17 research contract on real data.
All 42 cells are pre-registered; results include failures.
Research-only script (never imports production runtime beyond data loading).
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "rg06_research"
OUT.mkdir(parents=True, exist_ok=True)

COST_RT = 0.0014  # 14 bps round trip
OOS_START = pd.Timestamp("2026-01-01T00:00:00Z")
ASSETS = ("SOL", "BTC", "ETH")
HORIZONS = (6, 12, 24)

DATA_FILES = {
    "SOL": ROOT / "data/production_alpha/sol_usdt/raw/klines_1h.csv",
    "BTC": ROOT / "data/experiment1b_research/raw/BTCUSDT-1h.csv",
    "ETH": ROOT / "data/experiment1b_research/raw/ETHUSDT-1h.csv",
}


def load_asset(asset: str) -> pd.DataFrame:
    df = pd.read_csv(DATA_FILES[asset])
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], format="ISO8601", utc=True)
    df = df.sort_values("timestamp_utc").drop_duplicates("timestamp_utc").set_index("timestamp_utc")
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = df[col].astype(float)
    return df


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss
    rsi = 100 - 100 / (1 + rs)
    return rsi.where(loss > 0, 100.0)


# ---------------------------------------------------------------------------
# Signal constructions (D1/D2/D3) — all strictly backward-looking
# ---------------------------------------------------------------------------


def signal_range_pos(df: pd.DataFrame, lookback: int) -> pd.Series:
    """D1: Range position. Long near bottom (<0.2), short near top (>0.8)."""
    low_n = df["low"].rolling(lookback).min()
    high_n = df["high"].rolling(lookback).max()
    rng = high_n - low_n
    pos = (df["close"] - low_n) / rng.replace(0, np.nan)
    return pd.Series(
        np.where(pos < 0.2, 1, np.where(pos > 0.8, -1, 0)),
        index=df.index,
    ).fillna(0)


def signal_volconf_mom(df: pd.DataFrame) -> pd.Series:
    """D2: Volume-confirmed momentum. Volume ratio > 1 confirms momentum."""
    close = df["close"]
    mom = close.pct_change(20)
    vol_ratio = df["volume"] / df["volume"].rolling(20).mean()
    return pd.Series(
        np.where(
            (vol_ratio > 1) & (mom > 0), 1,
            np.where((vol_ratio > 1) & (mom < 0), -1, 0),
        ),
        index=df.index,
    ).fillna(0)


def signal_volmom(df: pd.DataFrame) -> pd.Series:
    """D2: Volume trend direction."""
    vol_change = df["volume"].pct_change(20)
    return pd.Series(np.sign(vol_change), index=df.index).fillna(0)


def signal_btc_sol_lead(btc_close: pd.Series, sol_close: pd.Series) -> pd.Series:
    """D3: BTC 1H return sign → SOL position (temporal: BTC t → SOL t+1)."""
    btc_ret = btc_close.pct_change(1)
    # BTC candle at t closes at t; signal available at t; SOL position from t+1
    # We shift BTC signal by 1 bar to prevent contemporaneous leakage
    sig = pd.Series(np.sign(btc_ret), index=btc_close.index).shift(1)
    return sig.reindex(sol_close.index).fillna(0)


def signal_sol_btc_rel(sol_close: pd.Series, btc_close: pd.Series) -> pd.Series:
    """D3: Relative strength mean-reversion (SOL return − BTC return)."""
    sol_ret = sol_close.pct_change(1)
    btc_ret = btc_close.pct_change(1)
    rel = sol_ret - btc_ret
    return pd.Series(np.sign(rel), index=sol_close.index).fillna(0)


def signal_voladj_mom(df: pd.DataFrame) -> pd.Series:
    """D4 (REMOVED per Human Gate — sign(mom/vol) = sign(mom) for ±1 output).
    Kept here as documentation only; never called."""
    raise NotImplementedError("D4 removed per RG-06 revision")


# ---------------------------------------------------------------------------
# cell definitions (42 cells)
# ---------------------------------------------------------------------------


def build_cells() -> list[dict]:
    cells = []
    cid = 0
    for family, construction, horizons in [
        ("D1", "RANGE-POS-12", HORIZONS),
        ("D1", "RANGE-POS-24", HORIZONS),
        ("D2", "VOLCONF-MOM", HORIZONS),
        ("D2", "VOLMOM", HORIZONS),
        ("D3", "BTC-SOL-LEAD", HORIZONS),
        ("D3", "SOL-BTC-REL", HORIZONS),
    ]:
        assets = ASSETS if family != "D3" or construction != "BTC-SOL-LEAD" else ("SOL",)
        if family == "D3" and construction == "SOL-BTC-REL":
            assets = ("SOL",)
        for asset in assets:
            for h in horizons:
                cells.append({
                    "cell_id": f"RG06-{cid:03d}",
                    "family": family,
                    "construction": construction,
                    "asset": asset,
                    "horizon": h,
                    "attempt_id": f"rg06-{hashlib.sha256(f'{family}|{construction}|{asset}|{h}'.encode()).hexdigest()[:16]}",
                })
                cid += 1
    return cells


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------


def evaluate_cell(signal: pd.Series, close: pd.Series, horizon: int, oos_start: pd.Timestamp) -> dict:
    sig = signal.reindex(close.index).fillna(0)
    fwd = close.pct_change(horizon).shift(-horizon)
    returns = fwd * sig
    oos_mask = close.index >= oos_start
    oos_returns = returns[oos_mask].dropna()
    oos_returns = oos_returns.iloc[::horizon]
    active = sig[oos_mask].reindex(oos_returns.index).fillna(0)
    non_zero = active != 0
    net = oos_returns[non_zero] - COST_RT * (active[non_zero] != 0).astype(float)

    n = len(net)
    if n < 2:
        return {"n": n, "mean_bps": None, "ci_low_bps": None, "ci_high_bps": None}

    mean = net.mean()
    std = net.std()
    se = std / math.sqrt(n) if n > 1 and std > 0 else 0.0
    return {
        "n": n,
        "mean_bps": round(mean * 10000, 4),
        "ci_low_bps": round((mean - 1.96 * se) * 10000, 4),
        "ci_high_bps": round((mean + 1.96 * se) * 10000, 4),
    }


def main() -> int:
    print("RG-06 Research Execution — 42-cell preregistered strict fixed grid")
    data = {a: load_asset(a) for a in ASSETS}
    signals = {}

    # compute per-asset signals
    for asset in ASSETS:
        df = data[asset]
        signals[(asset, "RANGE-POS-12")] = signal_range_pos(df, 12)
        signals[(asset, "RANGE-POS-24")] = signal_range_pos(df, 24)
        signals[(asset, "VOLCONF-MOM")] = signal_volconf_mom(df)
        signals[(asset, "VOLMOM")] = signal_volmom(df)

    # cross-asset signals
    signals[("SOL", "BTC-SOL-LEAD")] = signal_btc_sol_lead(data["BTC"]["close"], data["SOL"]["close"])
    signals[("SOL", "SOL-BTC-REL")] = signal_sol_btc_rel(data["SOL"]["close"], data["BTC"]["close"])

    cells = build_cells()
    print(f"Total cells: {len(cells)}")

    results = []
    for cell in cells:
        key = (cell["asset"], cell["construction"])
        sig = signals.get(key)
        if sig is None:
            results.append({**cell, "n": 0, "mean_bps": None, "ci_low_bps": None, "error": "signal_unavailable"})
            continue
        evaluation = evaluate_cell(sig, data[cell["asset"]]["close"], cell["horizon"], OOS_START)
        results.append({**cell, **evaluation})

    # compute p-values and Holm correction
    from sigforge.application.multiplicity_governance import holm_step_down, one_sided_p_value

    p_values = []
    for r in results:
        if r.get("n", 0) >= 2 and r.get("mean_bps") is not None:
            # approximate std from CI width
            ci_width = r.get("ci_high_bps", 0) - r.get("ci_low_bps", 0)
            std_bps = ci_width / (2 * 1.96) if ci_width > 0 else 1.0
            p = one_sided_p_value(r["mean_bps"], std_bps, r["n"])
        else:
            p = 1.0
        r["p_value"] = round(p, 8)
        p_values.append(p)

    holm_results = holm_step_down(p_values, alpha=0.05)
    for i, r in enumerate(results):
        r["holm_significant"] = holm_results[i]

    certified = sum(1 for r in results if r.get("ci_low_bps") is not None and r["ci_low_bps"] >= 22.0 and r.get("n", 0) >= 50)
    holm_sig = sum(1 for h in holm_results if h)
    print(f"\nResults: {len(results)} cells")
    print(f"  n>=50: {sum(1 for r in results if r.get('n',0)>=50)}")
    print(f"  CI-low>0: {sum(1 for r in results if r.get('ci_low_bps') is not None and r['ci_low_bps']>0)}")
    print(f"  CI-low>=22 & n>=50 (uncorrected): {certified}")
    print(f"  Holm significant: {holm_sig}")

    output = {
        "kind": "rg06_research_results",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "oos_start": str(OOS_START),
        "cost_rt_bps": COST_RT * 10000,
        "total_cells": len(cells),
        "results": results,
    }
    out_path = OUT / "research_results.json"
    out_path.write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")
    print(f"Results written to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
