"""RG-05 Research Execution — 74-attempt strict fixed grid evaluation.

Executes the approved DEC-RESEARCH-ALPHA-2026-09-17 search space on real data.
All 74 cells are pre-registered; results include failures. This is a
research-only script (never imports production runtime).

CONTROLLED EXECUTION — results are research evidence, not production trading records.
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
OUT = ROOT / "data" / "rg05_research"
OUT.mkdir(parents=True, exist_ok=True)

COST_RT = 0.0014  # 14 bps round trip
OOS_START = pd.Timestamp("2026-01-01T00:00:00Z")
ASSETS = ("SOL", "BTC", "ETH")
DATA_FILES = {
    "SOL": ROOT / "data/production_alpha/sol_usdt/raw/klines_1h.csv",
    "BTC": ROOT / "data/experiment1b_research/raw/BTCUSDT-1h.csv",
    "ETH": ROOT / "data/experiment1b_research/raw/ETHUSDT-1h.csv",
}
HORIZONS = (6, 12, 24)

# ---------------------------------------------------------------------------
# data loading
# ---------------------------------------------------------------------------


def load_asset(asset: str) -> pd.DataFrame:
    df = pd.read_csv(DATA_FILES[asset])
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], format="ISO8601", utc=True)
    df = df.sort_values("timestamp_utc").drop_duplicates("timestamp_utc").set_index("timestamp_utc")
    df["close"] = df["close"].astype(float)
    df["high"] = df["high"].astype(float)
    df["low"] = df["low"].astype(float)
    df["volume"] = df["volume"].astype(float)
    return df


# ---------------------------------------------------------------------------
# signal constructions (all strictly backward-looking)
# ---------------------------------------------------------------------------


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss
    rsi = 100 - 100 / (1 + rs)
    return rsi.where(loss > 0, 100.0)


def _donchian_signal(close: pd.Series, high: pd.Series, low: pd.Series, lookback: int = 20) -> pd.Series:
    prior_high = high.rolling(lookback).max().shift(1)
    prior_low = low.rolling(lookback).min().shift(1)
    return pd.Series(
        np.where(close > prior_high, 1, np.where(close < prior_low, -1, 0)),
        index=close.index,
    )


def compute_signals(df: pd.DataFrame) -> dict[str, pd.Series]:
    """Compute all construction signals. Every series is strictly backward-looking."""
    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"]
    ret_1 = close.pct_change()

    momentum_5 = close.pct_change(5)
    momentum_20 = close.pct_change(20)
    momentum_24 = close.pct_change(24)
    return_7d = close.pct_change(168)
    rsi_14 = _rsi(close, 14)
    sma_20 = close.rolling(20).mean()
    ma_dev_20 = (close - sma_20) / sma_20
    donchian_20 = _donchian_signal(close, high, low, 20)
    volatility_20 = ret_1.rolling(20).std()

    signals: dict[str, pd.Series] = {}

    # C1: price / returns / momentum / MR / trend
    signals["MOM-5"] = pd.Series(np.sign(momentum_5), index=close.index)
    signals["MOM-20"] = pd.Series(np.sign(momentum_20), index=close.index)
    signals["MOM-24"] = pd.Series(np.sign(momentum_24), index=close.index)
    signals["RET-7D"] = pd.Series(np.sign(return_7d), index=close.index)
    signals["RSI-14-MR"] = pd.Series(
        np.where(rsi_14 < 30, 1, np.where(rsi_14 > 70, -1, 0)), index=close.index
    )
    signals["MADEV-20"] = pd.Series(np.sign(ma_dev_20), index=close.index)
    signals["DON-20"] = donchian_20

    # C2: volatility-conditioned (HIGH = vol > 0.035, LOW = vol <= 0.035)
    high_vol = volatility_20 > 0.035
    low_vol = ~high_vol & volatility_20.notna()
    signals["VOLF-MOM-20-HIGH"] = pd.Series(
        np.where(high_vol, np.sign(momentum_20), 0), index=close.index
    )
    signals["VOLF-MOM-20-LOW"] = pd.Series(
        np.where(low_vol, np.sign(momentum_20), 0), index=close.index
    )
    signals["VOLF-DON-20-HIGH"] = pd.Series(
        np.where(high_vol, donchian_20, 0), index=close.index
    )
    signals["VOLF-DON-20-LOW"] = pd.Series(
        np.where(low_vol, donchian_20, 0), index=close.index
    )

    # C4: regime conditioning
    trending = (volatility_20 <= 0.035) & (momentum_20.abs() > 0.02)
    high_vol_regime = volatility_20 > 0.035
    signals["RGMOM-1-TRENDING"] = pd.Series(
        np.where(trending, np.sign(momentum_20), 0), index=close.index
    )
    signals["VOLREG-MOM-20"] = pd.Series(
        np.where(high_vol_regime, np.sign(momentum_20), 0), index=close.index
    )

    return signals


# ---------------------------------------------------------------------------
# evaluation
# ---------------------------------------------------------------------------


def evaluate_cell(
    signal: pd.Series,
    close: pd.Series,
    horizon: int,
    oos_start: pd.Timestamp,
) -> dict:
    """Evaluate one (signal, horizon) pair on the OOS window.

    Non-overlap sampling: only every ``horizon`` bars produce an independent
    observation. Returns are net of 14 bps round-trip cost.
    """
    sig = signal.reindex(close.index).fillna(0)
    fwd = close.pct_change(horizon).shift(-horizon)

    # align: signal at bar t predicts return from t to t+H
    positions = sig
    returns = fwd * positions

    # OOS filter
    oos_mask = close.index >= oos_start
    oos_returns = returns[oos_mask].dropna()

    # non-overlap: take every horizon-th observation
    oos_returns = oos_returns.iloc[::horizon]

    # filter zero-position bars (flat = no trade = no attempt observation)
    active = positions[oos_mask].reindex(oos_returns.index).fillna(0)
    non_zero = active != 0
    oos_returns_net = oos_returns[non_zero] - COST_RT * (active[non_zero] != 0).astype(float)

    n = len(oos_returns_net)
    if n < 2:
        return {"n": n, "mean_bps": None, "ci_low_bps": None, "ci_high_bps": None, "certified": False}

    mean = oos_returns_net.mean()
    std = oos_returns_net.std()
    se = std / math.sqrt(n) if n > 1 and std > 0 else 0.0
    mean_bps = mean * 10000
    ci_low = (mean - 1.96 * se) * 10000
    ci_high = (mean + 1.96 * se) * 10000

    return {
        "n": n,
        "mean_bps": round(mean_bps, 4),
        "ci_low_bps": round(ci_low, 4),
        "ci_high_bps": round(ci_high, 4),
        "certified": ci_low >= 22.0 and n >= 50,
    }


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


def main() -> int:
    print("RG-05 Research Execution — 74-attempt strict fixed grid")
    print(f"OOS start: {OOS_START}")

    # load data
    data = {asset: load_asset(asset) for asset in ASSETS}
    print(f"Loaded {len(data)} assets: {[(a, len(d)) for a, d in data.items()]}")

    # compute signals per asset
    all_signals = {asset: compute_signals(df) for asset, df in data.items()}

    # define all cells
    cells = []
    attempt_id = 0

    # C1: 7 constructions × H set (MOM-24 only H{6,24})
    c1_defs = [
        ("MOM-5", HORIZONS),
        ("MOM-20", HORIZONS),
        ("MOM-24", (6, 24)),  # H12 excluded (closed-cell revival)
        ("RET-7D", HORIZONS),
        ("RSI-14-MR", HORIZONS),
        ("MADEV-20", HORIZONS),
        ("DON-20", HORIZONS),
    ]
    for family, horizons in c1_defs:
        for h in horizons:
            for asset in ASSETS:
                cells.append({
                    "attempt_id": attempt_id, "family": family, "construction": family,
                    "asset": asset, "horizon": h, "conditioning": "none",
                })
                attempt_id += 1

    # C2: 4 constructions × H set × 3 assets
    c2_defs = [
        ("VOLF-MOM-20-HIGH", HORIZONS),
        ("VOLF-MOM-20-LOW", HORIZONS),
        ("VOLF-DON-20-HIGH", HORIZONS),
        ("VOLF-DON-20-LOW", HORIZONS),
    ]
    for family, horizons in c2_defs:
        for h in horizons:
            for asset in ASSETS:
                cells.append({
                    "attempt_id": attempt_id, "family": family, "construction": family,
                    "asset": asset, "horizon": h, "conditioning": "HIGH" if "HIGH" in family else "LOW",
                })
                attempt_id += 1

    # C4: 2 constructions × H set × 3 assets
    c4_defs = [
        ("RGMOM-1-TRENDING", HORIZONS),
        ("VOLREG-MOM-20", HORIZONS),
    ]
    for family, horizons in c4_defs:
        for h in horizons:
            for asset in ASSETS:
                cells.append({
                    "attempt_id": attempt_id, "family": family, "construction": family,
                    "asset": asset, "horizon": h, "conditioning": "TRENDING" if "TRENDING" in family else "HIGH_VOL",
                })
                attempt_id += 1

    total = len(cells)
    print(f"Total cells: {total}")

    # evaluate all cells
    results = []
    for cell in cells:
        asset = cell["asset"]
        family = cell["construction"]
        h = cell["horizon"]
        sig = all_signals[asset].get(family)
        if sig is None:
            results.append({**cell, "n": 0, "mean_bps": None, "ci_low_bps": None, "error": "signal_missing"})
            continue

        evaluation = evaluate_cell(sig, data[asset]["close"], h, OOS_START)
        results.append({**cell, **evaluation})

    # summary
    certified_count = sum(1 for r in results if r.get("certified"))
    has_result = sum(1 for r in results if r.get("n", 0) >= 50)
    print(f"\nResults: {len(results)} cells evaluated")
    print(f"  n>=50: {has_result}")
    print(f"  certified (CI-low>=22 & n>=50): {certified_count}")

    # write output
    output = {
        "kind": "rg05_research_results",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "oos_start": str(OOS_START),
        "cost_rt_bps": COST_RT * 10000,
        "total_cells": total,
        "results": results,
    }
    out_path = OUT / "research_results.json"
    out_path.write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")
    print(f"Results written to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
