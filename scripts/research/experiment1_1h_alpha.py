"""Experiment 1 — 1H core alpha research (pre-registered, offline only).

Research-only. Reads Binance USDT-M SOLUSDT 1H klines + funding from
data/production_alpha/sol_usdt/raw, evaluates pre-registered rule families
with non-overlap horizons {1,4,12}, costs (fee+slippage+funding), fixed
train/validation/OOS splits, and writes JSON results under
data/experiment1_research. Never imports sigforge production runtime;
never writes execution/governance/ledger state.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
KLINES = ROOT / "data/production_alpha/sol_usdt/raw/klines_1h.csv"
FUNDING = ROOT / "data/production_alpha/sol_usdt/raw/funding.csv"
OUT_DIR = ROOT / "data/experiment1_research"

HORIZONS = (1, 4, 12)
TRAIN_START = pd.Timestamp("2020-09-14T07:00:00Z")
VAL_START = pd.Timestamp("2025-01-01T00:00:00Z")
OOS_START = pd.Timestamp("2026-01-01T00:00:00Z")

FEE_PER_SIDE = 0.0005
SLIPPAGE_PER_SIDE = 0.0002
ROUND_TRIP_COST = 2 * (FEE_PER_SIDE + SLIPPAGE_PER_SIDE)

MOM_LOOKBACKS = (6, 24, 48, 96)
TREND_PAIRS = ((12, 48), (24, 96), (24, 168), (48, 168))
Z_LOOKBACKS = (24, 48, 96)
Z_THRESHOLD = 0.5
BO_LOOKBACKS = (24, 48, 96)
RANDOM_PATHS = 10_000
RANDOM_SEED = 20260908


def load_data() -> tuple[pd.DataFrame, np.ndarray]:
    df = pd.read_csv(KLINES)
    df["dt"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    df = df.sort_values("dt").reset_index(drop=True)
    fund = pd.read_csv(FUNDING)
    fund_rates = fund[["funding_time_ms", "funding_rate"]].sort_values(
        "funding_time_ms"
    )
    return df, fund_rates


def audit_data(df: pd.DataFrame, funding: pd.DataFrame) -> dict:
    expected = int(
        (df["dt"].max() - df["dt"].min()).total_seconds() / 3600
    ) + 1
    missing = expected - len(df)
    gaps = df["dt"].diff().dt.total_seconds().dropna()
    max_gap_h = float(gaps.max() / 3600) if len(gaps) else 0.0
    ohlc_bad = int(
        (
            (df["high"] < df[["open", "close"]].max(axis=1))
            | (df["low"] > df[["open", "close"]].min(axis=1))
            | (df["high"] < df["low"])
        ).sum()
    )
    dur_ms = (df["close_time_ms"] - df["open_time_ms"]).abs()
    # Binance closeTime = interval end minus 1ms.
    bad_duration = int((~dur_ms.between(3_599_999, 3_600_000)).sum())
    fund_dup = int(funding["funding_time_ms"].duplicated().sum())
    return {
        "rows": int(len(df)),
        "expected_rows_on_hourly_grid": expected,
        "missing_bars": int(missing),
        "max_gap_hours": float(max_gap_h),
        "duplicates": int(df["open_time_ms"].duplicated().sum()),
        "ohlc_invalid_rows": int(ohlc_bad),
        "non_interval_bar_durations": bad_duration,
        "funding_duplicates": fund_dup,
        "funding_rows": int(len(funding)),
        "min_dt": df["dt"].min().isoformat(),
        "max_dt": df["dt"].max().isoformat(),
        "source": "binance_futures_ohlcv (FAPI klines)",
    }


def feature_signals(df: pd.DataFrame) -> dict[str, pd.Series]:
    close = df["close"]
    logret = np.log(close).diff()
    out: dict[str, pd.Series] = {}
    for lm in MOM_LOOKBACKS:
        mom = close / close.shift(lm) - 1.0
        out[f"momentum_{lm}"] = np.sign(mom)
    for fast, slow in TREND_PAIRS:
        ma = close.rolling(slow).mean()
        out[f"trend_{fast}_{slow}"] = np.sign(close - ma)
    for lr in Z_LOOKBACKS:
        mean = logret.rolling(lr).mean()
        std = logret.rolling(lr).std(ddof=0)
        z = (logret - mean) / std
        out[f"zscore_{lr}"] = np.where(z > Z_THRESHOLD, -1.0,
                                       np.where(z < -Z_THRESHOLD, 1.0, 0.0))
    for lb in BO_LOOKBACKS:
        ref_high = df["high"].rolling(lb).max().shift(1)
        ref_low = df["low"].rolling(lb).min().shift(1)
        bo = np.where(close > ref_high, 1.0,
                      np.where(close < ref_low, -1.0, 0.0))
        out[f"breakout_{lb}"] = bo
    return {k: pd.Series(v, index=df.index) for k, v in out.items()}


def add_4h_regime(df: pd.DataFrame) -> pd.Series:
    """4H trend sign available at each 1H decision close (no look-ahead)."""
    bucket = np.floor(df["open_time_ms"].to_numpy() / 3_600_000 / 4).astype(np.int64)
    tmp = df.assign(bucket=bucket)
    b4 = (
        tmp.groupby("bucket")
        .agg(close=("close", "last"), bucket_end_ms=("close_time_ms", "max"))
        .reset_index()
    )
    b4 = b4.sort_values("bucket_end_ms")
    b4["regime"] = np.sign(b4["close"] / b4["close"].shift(24) - 1.0)
    merged = pd.merge_asof(
        df.sort_values("close_time_ms")[["close_time_ms"]],
        b4.sort_values("bucket_end_ms")[["bucket_end_ms", "regime"]],
        left_on="close_time_ms",
        right_on="bucket_end_ms",
        direction="backward",
    )
    regime = merged.sort_index()["regime"]
    return pd.Series(regime.to_numpy(), index=df.index)


def period_of(dt: pd.Series) -> pd.Series:
    p = np.where(dt < VAL_START, "TRAIN",
                 np.where(dt < OOS_START, "VALIDATION", "OOS"))
    return pd.Series(p, index=dt.index)


def build_samples(
    df: pd.DataFrame,
    signal: pd.Series,
    horizon: int,
    funding: pd.DataFrame,
    period: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Non-overlap entries every horizon bars within one split period."""
    close = df["close"].to_numpy()
    idx = df.index[period_of(df["dt"]) == period].to_numpy()
    # take every horizon-th position inside the period
    idx = idx[::horizon]
    n = len(idx)
    if n == 0:
        return np.array([]), np.array([]), np.array([])
    sig = signal.reindex(df.index).to_numpy()[idx]
    ret = np.full(n, np.nan)
    fund_pay = np.zeros(n)
    entry_close_ms = df["close_time_ms"].to_numpy()[idx]
    exit_close_ms = df["close_time_ms"].to_numpy()[
        np.minimum(idx + horizon, len(df) - 1)
    ]
    # forward return must be fully available
    valid_exit = idx + horizon < len(df)
    for j in range(n):
        if idx[j] + horizon >= len(df):
            continue
        ret[j] = close[idx[j] + horizon] / close[idx[j]] - 1.0
        lo, hi = entry_close_ms[j], exit_close_ms[j]
        rates = funding["funding_rate"].to_numpy()
        times = funding["funding_time_ms"].to_numpy()
        m = (times > lo) & (times <= hi)
        fund_pay[j] = float(rates[m].sum())
    valid = valid_exit & np.isfinite(ret) & np.isfinite(sig)
    return sig[valid], ret[valid], fund_pay[valid]


def metrics_for(sig, ret, fund_pay, horizon: int) -> dict:
    n = int(len(sig))
    if n == 0:
        return {"n_trades": 0}
    gross = np.where(sig == 1, ret, np.where(sig == -1, -ret, 0.0))
    active = sig != 0
    gross = gross[active]
    fpay = fund_pay[active]
    net = gross - ROUND_TRIP_COST - np.sign(sig[active]) * fpay
    if len(net) == 0:
        return {"n_trades": 0}
    trades_year = 8760.0 / horizon
    mean_net = float(np.mean(net))
    std_net = float(np.std(net, ddof=1)) if len(net) > 1 else 0.0
    cum = np.cumprod(1.0 + net)
    peak = np.maximum.accumulate(cum)
    dd = float(np.max(peak - cum)) if len(cum) else 0.0
    wins = net[net > 0]
    losses = net[net < 0]
    pf = float(wins.sum() / abs(losses.sum())) if losses.sum() != 0 else float("inf")
    acc = float(np.mean((gross > 0) == (sig[active] == 1)))
    return {
        "n_trades": int(n),
        "trades_per_day": float(n * horizon / 8760.0),
        "mean_net_per_trade": mean_net,
        "median_net_per_trade": float(np.median(net)),
        "mean_gross_per_trade": float(np.mean(gross)),
        "directional_accuracy": acc,
        "total_net_return": float(np.prod(1.0 + net) - 1.0),
        "annualized_net_return": float(mean_net * trades_year),
        "sharpe": (
            float(mean_net / std_net * np.sqrt(trades_year))
            if std_net > 0
            else 0.0
        ),
        "max_drawdown": dd,
        "profit_factor": pf,
        "win_rate": float(np.mean(net > 0)),
        "mean_funding_per_trade": float(np.mean(fpay)),
    }


def random_baseline(
    df: pd.DataFrame, horizon: int, funding: pd.DataFrame, periods=("VALIDATION", "OOS")
) -> dict:
    rng = np.random.default_rng(RANDOM_SEED + horizon)
    out = {}
    for period in periods:
        idx = df.index[period_of(df["dt"]) == period].to_numpy()[::horizon]
        if len(idx) == 0:
            out[period] = {"n_trades": 0}
            continue
        n = len(idx)
        close = df["close"].to_numpy()
        ret = np.full(n, np.nan)
        fpay = np.zeros(n)
        for j in range(n):
            if idx[j] + horizon >= len(df):
                continue
            ret[j] = close[idx[j] + horizon] / close[idx[j]] - 1.0
            times = funding["funding_time_ms"].to_numpy()
            rates = funding["funding_rate"].to_numpy()
            m = (times > df["close_time_ms"].to_numpy()[idx[j]]) & (
                times
                <= df["close_time_ms"].to_numpy()[
                    np.minimum(idx[j] + horizon, len(df) - 1)
                ]
            )
            fpay[j] = float(rates[m].sum())
        valid = np.isfinite(ret)
        ret, fpay = ret[valid], fpay[valid]
        n = len(ret)
        if n == 0:
            out[period] = {"n_trades": 0}
            continue
        signs = rng.choice([-1.0, 1.0], size=(RANDOM_PATHS, n))
        nets = signs * ret - ROUND_TRIP_COST - signs * fpay
        means = nets.mean(axis=1)
        out[period] = {
            "paths": RANDOM_PATHS,
            "mean_net_mean": float(means.mean()),
            "mean_net_95pct": float(np.percentile(means, 95)),
            "mean_net_99pct": float(np.percentile(means, 99)),
            "positive_path_fraction": float((means > 0).mean()),
        }
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df, funding = load_data()
    audit = audit_data(df, funding)
    signals = feature_signals(df)
    regime = add_4h_regime(df)
    results: dict[str, dict] = {}
    periods = ("TRAIN", "VALIDATION", "OOS")
    for name, sig in signals.items():
        results[name] = {}
        for horizon in HORIZONS:
            results[name][str(horizon)] = {}
            for period in periods:
                s, r, f = build_samples(df, sig, horizon, funding, period)
                results[name][str(horizon)][period] = metrics_for(s, r, f, horizon)
    # 4H regime incremental on representative families
    for name in ("momentum_24", "trend_24_96"):
        base_sig = signals[name]
        gated = base_sig.where(base_sig == regime, 0.0)
        results[f"{name}_4hregime_gated"] = {}
        for horizon in HORIZONS:
            results[f"{name}_4hregime_gated"][str(horizon)] = {}
            for period in periods:
                s, r, f = build_samples(df, gated, horizon, funding, period)
                results[f"{name}_4hregime_gated"][str(horizon)][period] = metrics_for(
                    s, r, f, horizon
                )
    random_ref = {str(h): random_baseline(df, h, funding) for h in HORIZONS}
    payload = {
        "head": "c18d5fa",
        "pre_registration": "docs/research/2026-09-08-experiment-1-1h-core-alpha-preregistration.md",
        "audit": audit,
        "results": results,
        "random_baseline": random_ref,
        "cost_model": {
            "fee_per_side_bps": FEE_PER_SIDE * 10_000,
            "slippage_per_side_bps": SLIPPAGE_PER_SIDE * 10_000,
            "round_trip_bps": ROUND_TRIP_COST * 10_000,
            "funding": "realized 8h funding per position",
        },
    }
    with (OUT_DIR / "results.json").open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    with (OUT_DIR / "audit.json").open("w", encoding="utf-8") as fh:
        json.dump(audit, fh, indent=2)
    print(json.dumps({"audit": audit, "wrote": str(OUT_DIR / "results.json")}, indent=2))


if __name__ == "__main__":
    main()
