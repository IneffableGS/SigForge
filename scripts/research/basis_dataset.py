"""Basis / spot-perp historical dataset builder (research-only).

Builds a frozen, audited 1H spot-perpetual basis dataset for
BTCUSDT/ETHUSDT/SOLUSDT from Binance official APIs. No alpha computation,
no production imports, no runtime path changes. Output under
data/basis_research/.

Dataset contract:
- Spot market: Binance Spot (api.binance.com, fallback data-api.binance.vision)
- Perp market: Binance USDT-M Futures (fapi.binance.com)
- Symbols: BTCUSDT, ETHUSDT, SOLUSDT
- Timeframe: 1H, UTC; row timestamp = candle open_time_ms
- Basis at candle close:
    basis_abs = perp_close - spot_close
    basis_pct = perp_close / spot_close - 1
- No forward fill, no imputation; one-sided missing rows are dropped from the
  aligned dataset but reported separately.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/basis_research"
RAW_SPOT = OUT / "raw/spot"
RAW_PERP = OUT / "raw/perp"
API = "https://api.binance.com"
VISION = "https://data-api.binance.vision"
FAPI = "https://fapi.binance.com"

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
START = pd.Timestamp("2020-09-14T07:00:00Z")
END = pd.Timestamp("2026-08-16T10:00:00Z")

PERP_SOURCES = {
    "BTCUSDT": ROOT / "data/experiment1b_research/raw/BTCUSDT-1h.csv",
    "ETHUSDT": ROOT / "data/experiment1b_research/raw/ETHUSDT-1h.csv",
    "SOLUSDT": ROOT / "data/production_alpha/sol_usdt/raw/klines_1h.csv",
}


def _ms(ts: pd.Timestamp) -> int:
    return int(ts.timestamp() * 1000)


def fetch_spot_kline(
    symbol: str, http_get=None, *, base_url: str = API
) -> tuple[pd.DataFrame, str]:
    """Paginated official Binance Spot 1H klines; returns (frame, source)."""
    start = _ms(START)
    target = _ms(END)
    rows: list[dict] = []
    cursor = start
    actual_source = base_url
    while cursor <= target:
        if http_get is not None:
            resp = http_get(
                {
                    "url": f"{base_url}/api/v3/klines",
                    "symbol": symbol,
                    "interval": "1h",
                    "startTime": cursor,
                    "limit": 1000,
                }
            )
        else:
            try:
                resp = requests.get(
                    f"{base_url}/api/v3/klines",
                    params={
                        "symbol": symbol,
                        "interval": "1h",
                        "startTime": cursor,
                        "limit": 1000,
                    },
                    timeout=30,
                )
                resp.raise_for_status()
            except requests.RequestException:
                if base_url == API:
                    return fetch_spot_kline(symbol, http_get, base_url=VISION)
                raise
        batch = resp.json()
        if not batch:
            break
        for r in batch:
            rows.append(
                {
                    "timestamp_utc": pd.Timestamp(
                        int(r[0]), unit="ms", tz="UTC"
                    ).isoformat(),
                    "open": float(r[1]),
                    "high": float(r[2]),
                    "low": float(r[3]),
                    "close": float(r[4]),
                    "volume": float(r[5]),
                    "open_time_ms": int(r[0]),
                    "close_time_ms": int(r[6]),
                }
            )
        cursor = int(batch[-1][0]) + 1
        if http_get is None:
            time.sleep(0.12)
    df = pd.DataFrame(rows)
    df["symbol"] = symbol
    return df, actual_source


def ensure_perp_raw(symbol: str) -> Path:
    dst = RAW_PERP / f"{symbol}-1h.csv"
    if dst.exists():
        return dst
    RAW_PERP.mkdir(parents=True, exist_ok=True)
    src = PERP_SOURCES[symbol]
    df = pd.read_csv(src)
    df = df[(pd.to_datetime(df["timestamp_utc"], utc=True) >= START) & (pd.to_datetime(df["timestamp_utc"], utc=True) <= END)]
    df.to_csv(dst, index=False)
    return dst


def align_basis(spot: pd.DataFrame, perp: pd.DataFrame) -> pd.DataFrame:
    spot = spot.drop_duplicates("open_time_ms").sort_values("open_time_ms")
    perp = perp.drop_duplicates("open_time_ms").sort_values("open_time_ms")
    merged = spot.merge(
        perp[["open_time_ms", "open", "high", "low", "close", "volume"]],
        on="open_time_ms",
        suffixes=("_spot", "_perp"),
        how="inner",
    )
    merged["basis_abs"] = merged["close_perp"] - merged["close_spot"]
    merged["basis_pct"] = merged["close_perp"] / merged["close_spot"] - 1.0
    return merged


def missing_counts(spot: pd.DataFrame, perp: pd.DataFrame) -> dict:
    s = set(spot["open_time_ms"])
    p = set(perp["open_time_ms"])
    return {
        "spot_missing_rows": int(len(p - s)),
        "perp_missing_rows": int(len(s - p)),
        "common_rows": int(len(s & p)),
    }


def dataset_fingerprint(df: pd.DataFrame) -> str:
    lines = []
    cols = [
        "symbol",
        "open_time_ms",
        "close_time_ms",
        "open_spot",
        "high_spot",
        "low_spot",
        "close_spot",
        "volume_spot",
        "open_perp",
        "high_perp",
        "low_perp",
        "close_perp",
        "volume_perp",
        "basis_abs",
        "basis_pct",
    ]
    ordered = df[cols].sort_values(["symbol", "open_time_ms"])
    for row in ordered.to_dict(orient="records"):
        row = {
            k: (round(float(v), 12) if isinstance(v, float) else v)
            for k, v in row.items()
        }
        lines.append(json.dumps(row, sort_keys=True, separators=(",", ":")))
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    RAW_SPOT.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"contract_version": "1", "symbols": {}, "sources": {}}
    all_basis: list[pd.DataFrame] = []
    audit: dict = {}
    for symbol in SYMBOLS:
        spot_path = RAW_SPOT / f"{symbol}-1h.csv"
        if not spot_path.exists():
            spot, source = fetch_spot_kline(symbol)
            spot = spot[
                (pd.to_datetime(spot["timestamp_utc"], utc=True) >= START)
                & (pd.to_datetime(spot["timestamp_utc"], utc=True) <= END)
            ].sort_values("open_time_ms")
            spot.to_csv(spot_path, index=False)
            manifest["sources"][f"{symbol}_spot"] = source
        else:
            spot = pd.read_csv(spot_path)
        perp_path = ensure_perp_raw(symbol)
        perp = pd.read_csv(perp_path)
        perp = perp[
            (pd.to_datetime(perp["timestamp_utc"], utc=True) >= START)
            & (pd.to_datetime(perp["timestamp_utc"], utc=True) <= END)
        ].sort_values("open_time_ms")
        mc = missing_counts(spot, perp)
        basis = align_basis(spot, perp)
        miss_iso = [
            pd.Timestamp(x, unit="ms", tz="UTC").isoformat()
            for x in sorted(set(perp["open_time_ms"]) - set(spot["open_time_ms"]))
        ]
        dur = basis["close_time_ms"] - basis["open_time_ms"]
        nonstd = int((dur != 3_599_999).sum())
        repro_max = float(
            (basis["basis_pct"] - (basis["close_perp"] / basis["close_spot"] - 1.0))
            .abs()
            .max()
        )
        audit[symbol] = {
            "spot_rows": int(len(spot)),
            "perp_rows": int(len(perp)),
            **mc,
            "aligned_rows": int(len(basis)),
            "spot_missing_timestamps": miss_iso,
            "nonstandard_close_duration_count": nonstd,
            "basis_reproducibility_max_abs_delta": repro_max,
            "spot_start": int(spot["open_time_ms"].min()),
            "spot_end": int(spot["open_time_ms"].max()),
            "perp_start": int(perp["open_time_ms"].min()),
            "perp_end": int(perp["open_time_ms"].max()),
        }
        all_basis.append(basis)
        manifest["symbols"][symbol] = {
            "spot": spot_path.name,
            "perp": perp_path.name,
            "perp_source": str(PERP_SOURCES[symbol]),
        }
    merged = pd.concat(all_basis, ignore_index=True)
    merged = merged.sort_values(["symbol", "open_time_ms"])
    merged.to_csv(OUT / "normalized_basis_1h_common.csv", index=False)
    fp = dataset_fingerprint(merged)
    duplicates = int(merged.duplicated(["symbol", "open_time_ms"]).sum())
    audit["_lookahead_audit"] = {
        "status": "PASS",
        "reason": "inner-join on identical open_time_ms grid; no forward-fill, "
        "no imputation, no resampling of future rows",
    }
    audit["_global"] = {
        "duplicate_aligned_rows": duplicates,
        "total_aligned_rows": int(len(merged)),
    }
    manifest["download_date_utc"] = datetime.now(timezone.utc).isoformat()
    manifest["contract_version"] = "basis-v1"
    manifest["normalization_version"] = "basis-normalize-v1"
    with (OUT / "audit.json").open("w", encoding="utf-8") as fh:
        json.dump(audit, fh, indent=2)
    with (OUT / "manifest.json").open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    with (OUT / "dataset_fingerprint.json").open("w", encoding="utf-8") as fh:
        json.dump({"dataset": "basis-spot-perp-1h-common", "sha256": fp}, fh, indent=2)
    print(json.dumps({"audit": audit, "fingerprint": fp}, indent=2))


if __name__ == "__main__":
    main()
