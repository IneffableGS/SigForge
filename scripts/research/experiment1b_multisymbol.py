"""Experiment 1B — multi-symbol 1H replication (research-only).

Downloads Binance USDT-M Futures 1H klines + funding for BTCUSDT/ETHUSDT into
data/experiment1b_research/raw (SOLUSDT reuses production_alpha artifact),
audits each series, and replicates Experiment 1 rule grids unchanged with
common calendar splits. Never imports production runtime; writes only under
data/experiment1b_research.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/experiment1b_research/raw"
OUT = ROOT / "data/experiment1b_research"
FAPI = "https://fapi.binance.com"

SOL_FILE = ROOT / "data/production_alpha/sol_usdt/raw/klines_1h.csv"
START = pd.Timestamp("2020-09-14T07:00:00Z")
END = pd.Timestamp("2026-08-16T10:00:00Z")
VAL_START = pd.Timestamp("2025-01-01T00:00:00Z")
OOS_START = pd.Timestamp("2026-01-01T00:00:00Z")

FEE = 0.0005
SLIP = 0.0002
ROUND_TRIP = 2 * (FEE + SLIP)
MOM = (6, 24, 48, 96)
TREND = ((12, 48), (24, 96), (24, 168), (48, 168))
ZLR = (24, 48, 96)
ZTAU = 0.5
BO = (24, 48, 96)
HORIZONS = (1, 4, 12)


def _ms(ts: pd.Timestamp) -> int:
    return int(ts.timestamp() * 1000)


def fetch_kline_csv(symbol: str) -> Path:
    path = RAW / f"{symbol}-1h.csv"
    if path.exists():
        return path
    RAW.mkdir(parents=True, exist_ok=True)
    start_ms = _ms(START)
    target_ms = _ms(END)
    rows: list[list] = []
    cursor = start_ms
    while cursor <= target_ms:
        resp = requests.get(
            f"{FAPI}/fapi/v1/klines",
            params={
                "symbol": symbol,
                "interval": "1h",
                "startTime": cursor,
                "limit": 1000,
            },
            timeout=30,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        for r in batch:
            rows.append(
                [
                    pd.Timestamp(int(r[0]), unit="ms", tz="UTC").isoformat(),
                    float(r[1]),
                    float(r[2]),
                    float(r[3]),
                    float(r[4]),
                    float(r[5]),
                    float(r[7]),
                    int(r[8]),
                    int(r[0]),
                    int(r[6]),
                ]
            )
        cursor = int(batch[-1][0]) + 1
        time.sleep(0.12)
    frame = pd.DataFrame(
        rows,
        columns=[
            "timestamp_utc",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "quote_volume",
            "trade_count",
            "open_time_ms",
            "close_time_ms",
        ],
    )
    frame = frame.drop_duplicates("open_time_ms").sort_values("open_time_ms")
    frame.to_csv(path, index=False)
    return path


def fetch_funding_csv(symbol: str) -> Path:
    path = RAW / f"{symbol}-funding.csv"
    if path.exists():
        return path
    RAW.mkdir(parents=True, exist_ok=True)
    cursor = _ms(START - pd.Timedelta(hours=12))
    target = _ms(END + pd.Timedelta(hours=12))
    rows: list[list] = []
    while cursor <= target:
        resp = requests.get(
            f"{FAPI}/fapi/v1/fundingRate",
            params={"symbol": symbol, "startTime": cursor, "limit": 1000},
            timeout=30,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        for r in batch:
            rows.append(
                [
                    pd.Timestamp(int(r["fundingTime"]), unit="ms", tz="UTC").isoformat(),
                    float(r["fundingRate"]),
                    int(r["fundingTime"]),
                ]
            )
        cursor = int(batch[-1]["fundingTime"]) + 1
        time.sleep(0.12)
    frame = pd.DataFrame(
        rows, columns=["timestamp_utc", "funding_rate", "funding_time_ms"]
    )
    frame = frame.drop_duplicates("funding_time_ms").sort_values("funding_time_ms")
    frame.to_csv(path, index=False)
    return path


def load(symbol: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    if symbol == "SOLUSDT":
        kpath = SOL_FILE
    else:
        kpath = fetch_kline_csv(symbol)
    fpath = (
        ROOT / "data/production_alpha/sol_usdt/raw/funding.csv"
        if symbol == "SOLUSDT"
        else fetch_funding_csv(symbol)
    )
    df = pd.read_csv(kpath)
    df["dt"] = pd.to_datetime(df["timestamp_utc"], utc=True)
    df = df.sort_values("dt").reset_index(drop=True)
    df = df[(df["dt"] >= START) & (df["dt"] <= END)].reset_index(drop=True)
    funding = pd.read_csv(fpath).sort_values("funding_time_ms")
    return df, funding


def audit(df: pd.DataFrame, funding: pd.DataFrame, symbol: str) -> dict:
    exp = int((df["dt"].max() - df["dt"].min()).total_seconds() / 3600) + 1
    gaps = df["dt"].diff().dt.total_seconds().dropna()
    dur = (df["close_time_ms"] - df["open_time_ms"]).abs()
    return {
        "symbol": symbol,
        "rows": int(len(df)),
        "expected_rows": int(exp),
        "missing": int(max(0, exp - len(df))),
        "max_gap_h": float(gaps.max() / 3600) if len(gaps) else 0.0,
        "duplicates": int(df["open_time_ms"].duplicated().sum()),
        "ohlc_invalid": int(
            (
                (df["high"] < df[["open", "close"]].max(axis=1))
                | (df["low"] > df[["open", "close"]].min(axis=1))
                | (df["high"] < df["low"])
            ).sum()
        ),
        "non_interval_duration": int((~dur.between(3_599_999, 3_600_000)).sum()),
        "funding_duplicates": int(funding["funding_time_ms"].duplicated().sum()),
        "min_dt": df["dt"].min().isoformat(),
        "max_dt": df["dt"].max().isoformat(),
    }


def signals(df: pd.DataFrame) -> dict[str, pd.Series]:
    close = df["close"]
    logret = np.log(close).diff()
    out: dict[str, pd.Series] = {}
    for lm in MOM:
        out[f"momentum_{lm}"] = np.sign(close / close.shift(lm) - 1.0)
    for fast, slow in TREND:
        out[f"trend_{fast}_{slow}"] = np.sign(close - close.rolling(slow).mean())
    for lr in ZLR:
        mean = logret.rolling(lr).mean()
        std = logret.rolling(lr).std(ddof=0)
        z = (logret - mean) / std
        out[f"zscore_{lr}"] = np.where(
            z > ZTAU, -1.0, np.where(z < -ZTAU, 1.0, 0.0)
        )
    for lb in BO:
        hi = df["high"].rolling(lb).max().shift(1)
        lo = df["low"].rolling(lb).min().shift(1)
        out[f"breakout_{lb}"] = np.where(
            close > hi, 1.0, np.where(close < lo, -1.0, 0.0)
        )
    return {k: pd.Series(v, index=df.index) for k, v in out.items()}


def period_of(dt: pd.Series) -> pd.Series:
    return pd.Series(
        np.where(
            dt < VAL_START,
            "TRAIN",
            np.where(dt < OOS_START, "VALIDATION", "OOS"),
        ),
        index=dt.index,
    )


def evaluate(
    df: pd.DataFrame,
    funding: pd.DataFrame,
    sig: pd.Series,
    horizon: int,
    period: str,
) -> dict:
    close = df["close"].to_numpy()
    idx = df.index[period_of(df["dt"]) == period].to_numpy()[::horizon]
    n = len(idx)
    sigv = sig.to_numpy()[idx]
    ret = np.full(n, np.nan)
    fpay = np.zeros(n)
    times = funding["funding_time_ms"].to_numpy()
    rates = funding["funding_rate"].to_numpy()
    close_ms = df["close_time_ms"].to_numpy()
    for j in range(n):
        if idx[j] + horizon >= len(df):
            continue
        ret[j] = close[idx[j] + horizon] / close[idx[j]] - 1.0
        fpay[j] = float(
            rates[(times > close_ms[idx[j]]) & (times <= close_ms[idx[j] + horizon])].sum()
        )
    valid = np.isfinite(ret) & np.isfinite(sigv)
    sigv, ret, fpay = sigv[valid], ret[valid], fpay[valid]
    active = sigv != 0
    sigv, ret, fpay = sigv[active], ret[active], fpay[active]
    if len(sigv) == 0:
        return {"n_trades": 0}
    gross = np.where(sigv == 1, ret, -ret)
    net = gross - ROUND_TRIP - np.sign(sigv) * fpay
    year = 8760.0 / horizon
    std = float(np.std(net, ddof=1)) if len(net) > 1 else 0.0
    cum = np.cumprod(1 + net)
    peak = np.maximum.accumulate(cum)
    dd = float(np.max(peak - cum)) if len(cum) else 0.0
    win = net[net > 0]
    loss = net[net < 0]
    return {
        "n_trades": int(len(net)),
        "mean_net_per_trade": float(np.mean(net)),
        "median_net_per_trade": float(np.median(net)),
        "mean_gross_per_trade": float(np.mean(gross)),
        "accuracy": float(np.mean((gross > 0) == (sigv == 1))),
        "annualized_net_return": float(np.mean(net) * year),
        "sharpe": float(np.mean(net) / std * np.sqrt(year)) if std > 0 else 0.0,
        "max_drawdown": dd,
        "win_rate": float(np.mean(net > 0)),
        "profit_factor": float(win.sum() / abs(loss.sum()))
        if loss.sum() != 0
        else float("inf"),
        "mean_funding_per_trade": float(np.mean(fpay)),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    symbols = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
    audits: dict[str, dict] = {}
    per_symbol: dict[str, dict] = {}
    common = None
    for sym in symbols:
        df, funding = load(sym)
        audits[sym] = audit(df, funding, sym)
        sig_map = signals(df)
        fam_out: dict[str, dict] = {}
        for name, sig in sig_map.items():
            fam_out[name] = {}
            for h in HORIZONS:
                fam_out[name][str(h)] = {}
                for period in ("TRAIN", "VALIDATION", "OOS"):
                    fam_out[name][str(h)][period] = evaluate(
                        df, funding, sig, h, period
                    )
        per_symbol[sym] = {"results": fam_out}
        ts = set(df["open_time_ms"])
        common = ts if common is None else common & ts
    # per-symbol results saved
    with (OUT / "audit.json").open("w", encoding="utf-8") as fh:
        json.dump(audits, fh, indent=2)
    payload = {
        "audit": audits,
        "per_symbol": per_symbol,
        "cost_model": {"fee_bps": FEE * 10_000, "slippage_bps": SLIP * 10_000},
    }
    with (OUT / "results.json").open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    print(json.dumps({"audits": audits, "common_bars": len(common)}, indent=2))


if __name__ == "__main__":
    main()
