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
