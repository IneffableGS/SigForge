"""Order-flow / microstructure data capability (Binance official archive).

Deterministic acquisition + validation + normalization of Binance futures
aggTrades daily archives from data.binance.vision, plus strictly causal
order-flow features (signed volume, buy/sell imbalance, CVD, trade-count
imbalance) aligned to 4h bars. Fail-closed: schema violations, duplicates,
timestamp non-monotonicity, missing checksums, and missing data raise
instead of being silently repaired.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

AGGTRADES_BASE = "https://data.binance.vision/data/futures/um/daily/aggTrades"
FUNDING_MONTHLY_BASE = "https://data.binance.vision/data/futures/um/monthly/fundingRate"
FUNDING_GRID_MS = 8 * 3600 * 1000  # 28_800_000 ms (00/08/16 UTC)

AGGTradeRow = dict[str, Any]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_daily(
    symbol: str,
    day: str,
    root: Path,
    *,
    retries: int = 4,
) -> Path:
    """Download one aggTrades daily zip + CHECKSUM with retry/resume; verify sha256."""
    root = Path(root)
    zip_dir = root / "zips" / symbol
    zip_dir.mkdir(parents=True, exist_ok=True)
    name = f"{symbol}-aggTrades-{day}.zip"
    zip_path = zip_dir / name
    cs_path = zip_dir / (name + ".CHECKSUM")
    base = f"{AGGTRADES_BASE}/{symbol}/{name}"

    def _get(url: str, target: Path) -> None:
        part = target.with_suffix(target.suffix + ".part")
        last_err: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "sigforge-orderflow"})
                with urllib.request.urlopen(req, timeout=180) as resp, open(part, "wb") as out:
                    while True:
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                os.replace(part, target)
                return
            except Exception as exc:  # noqa: BLE001 - transient network, retry
                last_err = exc
                time.sleep(2.0 * attempt)
        raise RuntimeError(f"download failed: {url}: {last_err}")

    if not cs_path.exists():
        _get(base + ".CHECKSUM", cs_path)
    expected = cs_path.read_text().strip().split()[0]
    if not zip_path.exists() or sha256_file(zip_path) != expected:
        if zip_path.exists():
            zip_path.unlink()
        _get(base, zip_path)
    if sha256_file(zip_path) != expected:
        raise RuntimeError(f"sha256 mismatch: {zip_path}")
    return zip_path


def read_aggtrades(zip_path: Path) -> pd.DataFrame:
    """Parse one daily aggTrades zip into a DataFrame with typed columns."""
    columns = [
        "agg_trade_id", "price", "quantity", "first_trade_id",
        "last_trade_id", "event_time", "is_buyer_maker",
    ]
    with zipfile.ZipFile(zip_path) as zf:
        inner = zf.namelist()[0]
        with zf.open(inner) as f:
            df = pd.read_csv(f, header=None, names=columns, dtype=str)
    if len(df) and str(df.iloc[0, 0]).strip() == "agg_trade_id":
        # Some daily archives carry a header row; drop it deterministically.
        df = df.iloc[1:].reset_index(drop=True)
    for col in ("agg_trade_id", "price", "quantity", "first_trade_id", "last_trade_id", "event_time"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["agg_trade_id"] = df["agg_trade_id"].astype("int64")
    df["is_buyer_maker"] = df["is_buyer_maker"].astype(str).str.strip().map(
        {"true": True, "false": False}
    )
    return df


def validate_aggtrades(df: pd.DataFrame, label: str) -> dict[str, Any]:
    """Fail-closed schema/quality validation. Returns stats."""
    if df.empty:
        raise ValueError(f"{label}: empty aggTrades")
    if df[["price", "quantity", "event_time"]].isna().any().any():
        raise ValueError(f"{label}: non-numeric price/qty/event_time")
    if df["is_buyer_maker"].isna().any():
        raise ValueError(f"{label}: invalid is_buyer_maker")
    if df["agg_trade_id"].duplicated().any():
        raise ValueError(f"{label}: duplicate agg_trade_id")
    ts = df["event_time"].to_numpy()
    if np.any(ts[1:] < ts[:-1]):
        raise ValueError(f"{label}: event_time non-monotonic")
    return {
        "rows": int(len(df)),
        "duplicates": 0,
        "monotonic": True,
        "first_event_ms": int(ts[0]),
        "last_event_ms": int(ts[-1]),
        "symbol_agg_trade_ids": int(df["agg_trade_id"].nunique()),
    }


def build_manifest(
    symbols: Iterable[str],
    days: Iterable[str],
    root: Path,
) -> dict[str, Any]:
    """Manifest over acquired days with per-file sha256 + validation stats."""
    manifest: dict[str, Any] = {
        "source": "binance_official_archive",
        "dataset_type": "futures_um_aggtrades_daily",
        "schema": "agg_trade_id,price,quantity,first_trade_id,last_trade_id,event_time,is_buyer_maker",
        "symbols": {},
        "days": sorted(days),
    }
    total_rows = 0
    for symbol in sorted(symbols):
        sym_entries = {}
        for day in sorted(days):
            zip_path = root / "zips" / symbol / f"{symbol}-aggTrades-{day}.zip"
            if not zip_path.exists():
                continue
            df = read_aggtrades(zip_path)
            stats = validate_aggtrades(df, f"{symbol}-{day}")
            total_rows += stats["rows"]
            sym_entries[day] = {
                "sha256": sha256_file(zip_path),
                "rows": stats["rows"],
                "first_event_ms": stats["first_event_ms"],
                "last_event_ms": stats["last_event_ms"],
            }
        manifest["symbols"][symbol] = sym_entries
    manifest["total_rows"] = total_rows
    return manifest


def fingerprint_of(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()


def bar_open_times(start_ms: int, end_ms: int, bar_ms: int = 14_400_000) -> list[int]:
    out = []
    t = start_ms
    while t <= end_ms:
        out.append(t)
        t += bar_ms
    return out


def orderflow_feature_series(
    df: pd.DataFrame,
    bar_times: list[int],
    *,
    k: int = 12,
) -> dict[str, list[float | None]]:
    """Causal order-flow features per 4h bar (uses trades with event_time <= bar open).

    signed volume: +qty for buyer-aggressor (is_buyer_maker=False), -qty otherwise.
    """
    signed = np.where(df["is_buyer_maker"].to_numpy(), -df["quantity"].to_numpy(), df["quantity"].to_numpy())
    ts = df["event_time"].to_numpy()
    out = {
        "signed_volume": [None] * len(bar_times),
        "buy_volume": [None] * len(bar_times),
        "sell_volume": [None] * len(bar_times),
        "imbalance": [None] * len(bar_times),
        "cvd": [None] * len(bar_times),
        "trade_count_imbalance": [None] * len(bar_times),
    }
    cvd = 0.0
    idx = 0
    n = len(df)
    for i, t in enumerate(bar_times):
        j = idx
        while j < n and ts[j] <= t:
            j += 1
        seg = df.iloc[idx:j]
        if idx < j:
            s = signed[idx:j]
            buy = s[s > 0].sum()
            sell = -s[s < 0].sum()
            total = buy + sell
            cvd += s.sum()
            buy_count = int((s > 0).sum())
            sell_count = int((s < 0).sum())
            out["signed_volume"][i] = float(s.sum())
            out["buy_volume"][i] = float(buy)
            out["sell_volume"][i] = float(sell)
            out["imbalance"][i] = float((buy - sell) / total) if total > 0 else 0.0
            out["cvd"][i] = float(cvd)
            out["trade_count_imbalance"][i] = float(
                (buy_count - sell_count) / max(buy_count + sell_count, 1)
            )
            idx = j
    return out


def download_funding_month(
    symbol: str,
    month: str,
    root: Path,
    *,
    retries: int = 4,
) -> Path:
    """Download one Binance official monthly fundingRate zip + CHECKSUM; verify sha256."""
    root = Path(root)
    zip_dir = root / "zips" / symbol
    zip_dir.mkdir(parents=True, exist_ok=True)
    name = f"{symbol}-fundingRate-{month}.zip"
    zip_path = zip_dir / name
    cs_path = zip_dir / (name + ".CHECKSUM")
    base = f"{FUNDING_MONTHLY_BASE}/{symbol}/{name}"

    def _get(url: str, target: Path) -> None:
        part = target.with_suffix(target.suffix + ".part")
        last_err: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "sigforge-orderflow"})
                with urllib.request.urlopen(req, timeout=180) as resp, open(part, "wb") as out:
                    while True:
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                os.replace(part, target)
                return
            except Exception as exc:  # noqa: BLE001 - transient network, retry
                last_err = exc
                time.sleep(2.0 * attempt)
        raise RuntimeError(f"funding download failed: {url}: {last_err}")

    if not cs_path.exists():
        _get(base + ".CHECKSUM", cs_path)
    expected = cs_path.read_text().strip().split()[0]
    if not zip_path.exists() or sha256_file(zip_path) != expected:
        if zip_path.exists():
            zip_path.unlink()
        _get(base, zip_path)
    if sha256_file(zip_path) != expected:
        raise RuntimeError(f"funding sha256 mismatch: {zip_path}")
    return zip_path


def read_funding(zip_path: Path) -> pd.DataFrame:
    """Parse one monthly fundingRate zip into typed rows aligned to the 8h grid.

    Archive header (2023 era): calc_time,funding_interval_hours,last_funding_rate.
    calc_time carries a sub-second ms offset from the funding boundary; the
    boundary is normalized to the 8h UTC grid (00/08/16) by flooring.
    """
    with zipfile.ZipFile(zip_path) as zf:
        inner = zf.namelist()[0]
        with zf.open(inner) as f:
            df = pd.read_csv(f, dtype=str)
    df.columns = [c.strip() for c in df.columns]
    for col in ("calc_time", "funding_interval_hours", "last_funding_rate"):
        if col not in df.columns:
            raise ValueError(f"{zip_path}: missing column {col}")
    df["calc_time"] = pd.to_numeric(df["calc_time"], errors="coerce")
    df["funding_interval_hours"] = pd.to_numeric(df["funding_interval_hours"], errors="coerce")
    df["last_funding_rate"] = pd.to_numeric(df["last_funding_rate"], errors="coerce")
    df["funding_time_ms"] = (df["calc_time"] // FUNDING_GRID_MS) * FUNDING_GRID_MS
    df = df[["funding_time_ms", "funding_interval_hours", "last_funding_rate"]].copy()
    df = df.sort_values("funding_time_ms").reset_index(drop=True)
    return df


def validate_funding(df: pd.DataFrame, label: str) -> dict[str, Any]:
    """Fail-closed schema/quality validation for funding rows. Returns stats."""
    if df.empty:
        raise ValueError(f"{label}: empty funding")
    if df[["funding_time_ms", "last_funding_rate"]].isna().any().any():
        raise ValueError(f"{label}: non-numeric funding time/rate")
    if (df["funding_interval_hours"] != 8).any():
        raise ValueError(f"{label}: funding interval != 8h")
    times = df["funding_time_ms"].to_numpy()
    if np.any(times[1:] <= times[:-1]):
        raise ValueError(f"{label}: funding_time non-monotonic or duplicate")
    if np.any(times % FUNDING_GRID_MS != 0):
        raise ValueError(f"{label}: funding_time not on 8h grid")
    return {
        "rows": int(len(df)),
        "duplicates": 0,
        "monotonic": True,
        "first_funding_ms": int(times[0]),
        "last_funding_ms": int(times[-1]),
    }


def build_funding_manifest(
    symbols: Iterable[str],
    months: Iterable[str],
    root: Path,
) -> dict[str, Any]:
    """Manifest over acquired monthly funding archives with per-file sha256."""
    manifest: dict[str, Any] = {
        "source": "binance_official_archive",
        "dataset_type": "futures_um_fundingrate_monthly",
        "schema": "funding_time_ms,funding_interval_hours,funding_rate",
        "symbols": {},
        "months": sorted(months),
    }
    total_rows = 0
    for symbol in sorted(symbols):
        sym_entries: dict[str, dict[str, Any]] = {}
        for month in sorted(months):
            zip_path = root / "zips" / symbol / f"{symbol}-fundingRate-{month}.zip"
            if not zip_path.exists():
                continue
            df = read_funding(zip_path)
            stats = validate_funding(df, f"{symbol}-{month}")
            total_rows += stats["rows"]
            sym_entries[month] = {
                "sha256": sha256_file(zip_path),
                "rows": stats["rows"],
                "first_funding_ms": stats["first_funding_ms"],
                "last_funding_ms": stats["last_funding_ms"],
            }
        manifest["symbols"][symbol] = sym_entries
    manifest["total_rows"] = total_rows
    return manifest


def build_oflow_bars(
    df: pd.DataFrame,
    bar_times: list[int],
    *,
    bar_ms: int = 14_400_000,
) -> list[dict[str, Any] | None]:
    """Deterministic 4h OHLCV bars from aggTrades (executable trade prices).

    Bucket [t, t+bar_ms): open = first trade price (min event_time, then
    agg_trade_id), close = last trade price, high/low = extremum, volume =
    sum of quantity. A bucket with no trades returns None (fail-closed at
    call site). Input must be sorted by event_time (validated upstream).
    """
    ts = df["event_time"].to_numpy()
    prices = df["price"].to_numpy()
    qty = df["quantity"].to_numpy()
    ids = df["agg_trade_id"].to_numpy()
    out: list[dict[str, Any] | None] = []
    idx = 0
    n = len(df)
    for t in bar_times:
        j = idx
        while j < n and ts[j] < t + bar_ms:
            j += 1
        if idx >= j:
            out.append(None)
            continue
        seg_p = prices[idx:j]
        seg_q = qty[idx:j]
        first_local = int(np.argmin(ids[idx:j]))
        out.append(
            {
                "timestamp": t,
                "open": float(seg_p[first_local]),
                "high": float(seg_p.max()),
                "low": float(seg_p.min()),
                "close": float(seg_p[-1]),
                "volume": float(seg_q.sum()),
            }
        )
        idx = j
    return out


def align_funding_to_bars(
    funding_rows: list[dict[str, Any]],
    bar_times: list[int],
) -> list[float | None]:
    """Latest funding boundary <= bar open (as-of, causal). None if none yet."""
    out: list[float | None] = []
    fi = 0
    for t in bar_times:
        while fi + 1 < len(funding_rows) and funding_rows[fi + 1]["funding_time_ms"] <= t:
            fi += 1
        if funding_rows and funding_rows[fi]["funding_time_ms"] <= t:
            out.append(float(funding_rows[fi]["funding_rate"]))
        else:
            out.append(None)
    return out


def trailing_imbalance_mean(
    imbalances: Sequence[float | None],
    k: int = 12,
) -> list[float | None]:
    """Causal trailing k-bar mean of per-bar imbalance; None if t < k
    (insufficient history, same convention as the frozen LIQX feature)."""
    n = len(imbalances)
    out: list[float | None] = [None] * n
    for t in range(k, n):
        window = imbalances[t - k + 1 : t + 1]
        if any(v is None for v in window):
            continue
        out[t] = float(np.mean(window))  # type: ignore[arg-type]
    return out


def build_oflow_signals(
    imbalance_by_symbol: dict[str, Sequence[float | None]],
    *,
    k: int = 12,
    top_n: int = 3,
) -> tuple[dict[str, list[int]], int]:
    """Cross-sectional signal: bottom-3 trailing imbalance -> long +1,
    top-3 -> short -1, lexical tie-break, equal weight. Fail-closed: if any
    symbol lacks the feature at time t, no decision is emitted at t.
    Returns (signals, skipped_decision_timestamps)."""
    symbols = sorted(imbalance_by_symbol)
    n = len(imbalance_by_symbol[symbols[0]])
    feats: dict[str, list[float | None]] = {
        s: trailing_imbalance_mean(list(imbalance_by_symbol[s]), k=k) for s in symbols
    }
    signals: dict[str, list[int]] = {s: [0] * n for s in symbols}
    skipped = 0
    for t in range(n):
        valid = [(s, feats[s][t]) for s in symbols if feats[s][t] is not None]
        if len(valid) < len(symbols):
            skipped += 1
            continue
        ranked = sorted(valid, key=lambda x: (x[1], x[0]))
        for symbol, _v in ranked[:top_n]:
            signals[symbol][t] = +1  # lowest net-buy pressure -> long
        for symbol, _v in ranked[-top_n:]:
            signals[symbol][t] = -1  # highest net-buy pressure -> short
    return signals, skipped


def build_oflow_dataset_manifest(
    symbols: Iterable[str],
    days: Iterable[str],
    months: Iterable[str],
    root: Path,
) -> dict[str, Any]:
    """Combined OFLOW research dataset manifest: aggTrades + monthly funding.

    Deterministic fingerprint input: includes per-file sha256 and row counts
    for both components, plus window/symbol/schema metadata.
    """
    agg = build_manifest(symbols, days, root)
    fund = build_funding_manifest(symbols, months, root)
    manifest = {
        "source": "binance_official_archive",
        "dataset_type": "futures_um_aggtrades_daily_plus_fundingrate_monthly",
        "window": {"start": min(days), "end": max(days), "days": sorted(days)},
        "months": sorted(months),
        "symbols": sorted(set(symbols)),
        "aggtrades": agg,
        "funding": fund,
    }
    return manifest
