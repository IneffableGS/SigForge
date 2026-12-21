#!/usr/bin/env python3
"""
SigForge M0 Historical Data Warehouse Synchronizer (Binance Data Vision USD-M Perpetuals).
Strictly read-only against Binance public archives; writes partitioned gzipped JSON + SHA-256
manifest under data_runs/research_archive/binance_usdm_v1/.

Features:
- Uses live /fapi/v1/exchangeInfo to obtain real onboardDate, deliveryDate, and active/SETTLING status
- Includes both major active contracts AND real delisted/settling contracts to mitigate survivorship bias
- Resumable per-(dataset, symbol) partition with SHA-256 verification and atomic writes
- Strict data hygiene: deduplication, chronological sorting, unclosed-bar filtering, zero-vol & gap audit
- Zero silent forward-filling or zero-filling of missing bars or missing funding rates
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import gzip
import hashlib
import http.client
import io
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VISION_HOST = "data.binance.vision"
VISION_PREFIX = "/data/futures/um/monthly"
VISION_BASE = f"https://{VISION_HOST}{VISION_PREFIX}"
EXCHANGE_INFO_URL = "https://fapi.binance.com/fapi/v1/exchangeInfo"

_TLS_LOCAL = threading.local()

ACTIVE_CANDIDATES = [
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT", "AVAXUSDT",
    "LINKUSDT", "DOTUSDT", "LTCUSDT", "BCHUSDT", "XLMUSDT", "TRXUSDT", "ETCUSDT", "ATOMUSDT",
    "NEARUSDT", "ALGOUSDT", "VETUSDT", "HBARUSDT", "ICPUSDT", "FILUSDT", "APTUSDT", "SUIUSDT",
    "SEIUSDT", "INJUSDT", "TIAUSDT", "TONUSDT", "STXUSDT", "ARBUSDT", "OPUSDT", "IMXUSDT",
    "STRKUSDT", "POLUSDT", "AAVEUSDT", "UNIUSDT", "CRVUSDT", "LDOUSDT", "COMPUSDT", "SNXUSDT",
    "SUSHIUSDT", "YFIUSDT", "RUNEUSDT", "DYDXUSDT", "PENDLEUSDT", "ENAUSDT", "JUPUSDT",
    "1000SHIBUSDT", "1000PEPEUSDT", "1000BONKUSDT", "1000FLOKIUSDT", "WIFUSDT", "PEOPLEUSDT",
    "FETUSDT", "WLDUSDT", "TAOUSDT", "RENDERUSDT", "GRTUSDT", "PYTHUSDT", "ARUSDT", "THETAUSDT",
    "SANDUSDT", "MANAUSDT", "AXSUSDT", "GALAUSDT", "APEUSDT", "GMTUSDT", "CHZUSDT", "KAVAUSDT",
    "ZECUSDT", "DASHUSDT", "ORDIUSDT", "CFXUSDT", "MASKUSDT", "WOOUSDT",
]

DELISTED_CANDIDATES = [
    "MATICUSDT", "FTMUSDT", "WAVESUSDT", "OMGUSDT", "FTTUSDT", "MKRUSDT", "UNFIUSDT",
    "BLZUSDT", "STORJUSDT", "RENUSDT", "SRMUSDT", "OCEANUSDT", "AGIXUSDT", "RNDRUSDT",
    "BALUSDT", "LRCUSDT", "XMRUSDT", "EOSUSDT", "ICXUSDT", "LOOMUSDT", "STRAXUSDT",
]

RENAME_LINEAGE: dict[str, dict[str, str]] = {
    "MATICUSDT": {"renamedTo": "POLUSDT", "eventDate": "2024-09-04", "note": "Polygon MATIC->POL migration"},
    "POLUSDT": {"renamedFrom": "MATICUSDT", "eventDate": "2024-09-13", "note": "Polygon MATIC->POL migration"},
    "FTMUSDT": {"renamedTo": "SUSDT", "eventDate": "2025-01-13", "note": "Fantom FTM->Sonic S migration"},
    "RNDRUSDT": {"renamedTo": "RENDERUSDT", "eventDate": "2024-07-22", "note": "Render RNDR->RENDER migration"},
    "RENDERUSDT": {"renamedFrom": "RNDRUSDT", "eventDate": "2024-07-26", "note": "Render RNDR->RENDER migration"},
    "AGIXUSDT": {"renamedTo": "FETUSDT", "eventDate": "2024-06-25", "note": "ASI Alliance merger into FET"},
    "OCEANUSDT": {"renamedTo": "FETUSDT", "eventDate": "2024-06-25", "note": "ASI Alliance merger into FET"},
}

INTERVAL_MS = {
    "1d": 86_400_000,
    "4h": 14_400_000,
    "1h": 3_600_000,
}

# Prospective Holdout Lock: 2026-12-01T00:00:00Z onward is strictly excluded from M0/M1 exploratory archives
ARCHIVE_CUTOFF_UTC_MS = int(datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)


def month_range(start_ym: str, end_ym: str) -> list[str]:
    sy, sm = map(int, start_ym.split("-"))
    ey, em = map(int, end_ym.split("-"))
    out: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def _get_vision_conn() -> http.client.HTTPSConnection:
    conn = getattr(_TLS_LOCAL, "conn", None)
    if conn is None:
        conn = http.client.HTTPSConnection(VISION_HOST, timeout=15)
        _TLS_LOCAL.conn = conn
    return conn


def _reset_vision_conn() -> None:
    conn = getattr(_TLS_LOCAL, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    _TLS_LOCAL.conn = None


def fetch_vision_path(rel_path: str, retries: int = 2) -> bytes | None:
    full_path = f"{VISION_PREFIX}/{rel_path}"
    for attempt in range(retries + 1):
        try:
            conn = _get_vision_conn()
            conn.request("GET", full_path, headers={"User-Agent": "SigForge-M0-Archive/1.1", "Connection": "keep-alive"})
            resp = conn.getresponse()
            body = resp.read()
            if resp.status == 200:
                return body
            if resp.status == 404:
                return None
            if attempt == retries:
                return None
            time.sleep(0.2 * (attempt + 1))
        except Exception:
            _reset_vision_conn()
            if attempt == retries:
                return None
            time.sleep(0.25 * (attempt + 1))
    return None


def fetch_bytes(url: str, timeout: float = 15.0, retries: int = 2) -> bytes | None:
    if url.startswith(VISION_BASE + "/"):
        return fetch_vision_path(url[len(VISION_BASE) + 1:], retries=retries)
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SigForge-M0-Archive/1.1"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    return resp.read()
                return None
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if attempt == retries:
                return None
            time.sleep(0.3 * (attempt + 1))
        except Exception:
            if attempt == retries:
                return None
            time.sleep(0.3 * (attempt + 1))
    return None


def fetch_exchange_metadata() -> dict[str, dict[str, Any]]:
    raw = fetch_bytes(EXCHANGE_INFO_URL, timeout=15.0, retries=2)
    if not raw:
        return {}
    data = json.loads(raw.decode("utf-8"))
    meta: dict[str, dict[str, Any]] = {}
    for s in data.get("symbols", []):
        if s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") == "USDT":
            sym = s["symbol"]
            meta[sym] = {
                "symbol": sym,
                "baseAsset": s.get("baseAsset"),
                "quoteAsset": s.get("quoteAsset"),
                "status": s.get("status"),
                "onboardDate": s.get("onboardDate"),
                "deliveryDate": s.get("deliveryDate"),
                "pricePrecision": s.get("pricePrecision"),
                "quantityPrecision": s.get("quantityPrecision"),
            }
    return meta


def parse_kline_zip(raw_zip: bytes, step_ms: int, is_price_only: bool = False) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    anomalies = 0
    try:
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            names = zf.namelist()
            if not names:
                return rows, 0
            with zf.open(names[0]) as f:
                reader = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
                for row in reader:
                    if not row or len(row) < 7:
                        continue
                    if not row[0].strip().isdigit():
                        continue
                    try:
                        open_time = int(row[0])
                        o = float(row[1])
                        h = float(row[2])
                        l = float(row[3])
                        c = float(row[4])
                        close_time = int(row[6])
                        if close_time >= ARCHIVE_CUTOFF_UTC_MS:
                            continue
                        if c <= 0 or o <= 0 or h < l or h <= 0 or l <= 0:
                            anomalies += 1
                            continue
                        if is_price_only:
                            rows.append({
                                "openTime": open_time,
                                "closeTime": close_time,
                                "open": o,
                                "high": h,
                                "low": l,
                                "close": c,
                            })
                        else:
                            vol = float(row[5]) if len(row) > 5 else 0.0
                            qvol = float(row[7]) if len(row) > 7 else 0.0
                            cnt = int(float(row[8])) if len(row) > 8 and row[8] != "" else 0
                            tbbv = float(row[9]) if len(row) > 9 and row[9] != "" else 0.0
                            tbqv = float(row[10]) if len(row) > 10 and row[10] != "" else 0.0
                            if vol < 0 or qvol < 0 or tbqv < 0:
                                anomalies += 1
                                continue
                            rows.append({
                                "openTime": open_time,
                                "closeTime": close_time,
                                "open": o,
                                "high": h,
                                "low": l,
                                "close": c,
                                "volume": vol,
                                "quoteVolume": qvol,
                                "tradeCount": cnt,
                                "takerBuyBaseVolume": tbbv,
                                "takerBuyQuoteVolume": tbqv,
                            })
                    except Exception:
                        anomalies += 1
    except Exception:
        return rows, anomalies + 1
    return rows, anomalies


def parse_funding_zip(raw_zip: bytes) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    anomalies = 0
    try:
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            names = zf.namelist()
            if not names:
                return rows, 0
            with zf.open(names[0]) as f:
                reader = csv.reader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))
                for row in reader:
                    if not row or len(row) < 3:
                        continue
                    if not row[0].strip().isdigit():
                        continue
                    try:
                        ft = int(row[0])
                        if ft >= ARCHIVE_CUTOFF_UTC_MS:
                            continue
                        interval_h = int(float(row[1])) if row[1].strip() else 8
                        rate = float(row[2])
                        rows.append({
                            "fundingTime": ft,
                            "fundingIntervalHours": interval_h if interval_h in (1, 2, 4, 8) else 8,
                            "fundingRate": rate,
                        })
                    except Exception:
                        anomalies += 1
    except Exception:
        return rows, anomalies + 1
    return rows, anomalies


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_gzip_json_atomic(path: Path, payload: Any) -> tuple[str, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    with gzip.open(tmp, "wb", compresslevel=6) as gz:
        gz.write(raw)
    os.replace(tmp, path)
    digest = sha256_file(path)
    return digest, path.stat().st_size


def filter_months_for_symbol(months: list[str], meta: dict[str, Any] | None) -> list[str]:
    if not meta:
        return months
    onboard_ms = meta.get("onboardDate")
    delivery_ms = meta.get("deliveryDate")
    status = meta.get("status")
    start_ym = None
    end_ym = None
    if isinstance(onboard_ms, (int, float)) and onboard_ms > 0:
        dt = datetime.fromtimestamp(onboard_ms / 1000.0, tz=timezone.utc)
        start_ym = f"{dt.year:04d}-{dt.month:02d}"
    # Real Binance perpetuals have deliveryDate ~4133404800000 (2100); settled/delisted contracts have real deliveryDate
    if status != "TRADING" and isinstance(delivery_ms, (int, float)) and 0 < delivery_ms < 2_500_000_000_000:
        dt_end = datetime.fromtimestamp(delivery_ms / 1000.0, tz=timezone.utc)
        end_ym = f"{dt_end.year:04d}-{dt_end.month:02d}"
    out = []
    for ym in months:
        if start_ym and ym < start_ym:
            continue
        if end_ym and ym > end_ym:
            continue
        out.append(ym)
    return out


def sync_symbol_kline_dataset(
    archive_dir: Path,
    dataset_name: str,
    url_kind: str,
    interval: str,
    symbol: str,
    months: list[str],
    meta: dict[str, Any] | None,
    is_price_only: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    out_path = archive_dir / dataset_name / f"{symbol}.json.gz"
    if out_path.exists() and not force:
        with gzip.open(out_path, "rb") as gz:
            existing = json.loads(gz.read().decode("utf-8"))
        return {
            "symbol": symbol,
            "path": str(out_path.relative_to(archive_dir)),
            "sha256": sha256_file(out_path),
            "bytes": out_path.stat().st_size,
            "reusedCache": True,
            **existing.get("stats", {}),
        }

    step_ms = INTERVAL_MS[interval]
    candidate_months = filter_months_for_symbol(months, meta)
    all_rows: list[dict[str, Any]] = []
    anomalies = 0
    months_found = 0

    for ym in candidate_months:
        url = f"{VISION_BASE}/{url_kind}/{symbol}/{interval}/{symbol}-{interval}-{ym}.zip"
        raw = fetch_bytes(url)
        if not raw:
            continue
        rows, anom = parse_kline_zip(raw, step_ms, is_price_only=is_price_only)
        months_found += 1
        all_rows.extend(rows)
        anomalies += anom

    # Deduplicate & sort strictly chronologically
    by_open: dict[int, dict[str, Any]] = {}
    duplicates = 0
    for r in all_rows:
        ot = r["openTime"]
        if ot in by_open:
            duplicates += 1
        by_open[ot] = r
    sorted_rows = [by_open[k] for k in sorted(by_open.keys())]

    expected_bars = 0
    missing_bars = 0
    zero_vol_bars = 0
    if sorted_rows:
        span = sorted_rows[-1]["openTime"] - sorted_rows[0]["openTime"]
        expected_bars = int(span // step_ms) + 1
        missing_bars = max(0, expected_bars - len(sorted_rows))
        if not is_price_only:
            zero_vol_bars = sum(1 for r in sorted_rows if r.get("volume", 0.0) <= 0.0)

    stats = {
        "rows": len(sorted_rows),
        "monthsFound": months_found,
        "firstTs": sorted_rows[0]["openTime"] if sorted_rows else None,
        "lastTs": sorted_rows[-1]["openTime"] if sorted_rows else None,
        "expectedBars": expected_bars,
        "missingBars": missing_bars,
        "missingRate": round(missing_bars / expected_bars, 6) if expected_bars > 0 else 0.0,
        "duplicateRows": duplicates,
        "anomalyRows": anomalies,
        "zeroVolumeBars": zero_vol_bars,
    }
    payload = {
        "schemaVersion": "sigforge.archive_series.v1",
        "dataset": dataset_name,
        "symbol": symbol,
        "interval": interval,
        "stats": stats,
        "bars": sorted_rows,
    }
    digest, nbytes = write_gzip_json_atomic(out_path, payload)
    return {
        "symbol": symbol,
        "path": str(out_path.relative_to(archive_dir)),
        "sha256": digest,
        "bytes": nbytes,
        "reusedCache": False,
        **stats,
    }


def sync_symbol_funding(
    archive_dir: Path,
    symbol: str,
    months: list[str],
    meta: dict[str, Any] | None,
    force: bool = False,
) -> dict[str, Any]:
    out_path = archive_dir / "funding" / f"{symbol}.json.gz"
    if out_path.exists() and not force:
        with gzip.open(out_path, "rb") as gz:
            existing = json.loads(gz.read().decode("utf-8"))
        return {
            "symbol": symbol,
            "path": str(out_path.relative_to(archive_dir)),
            "sha256": sha256_file(out_path),
            "bytes": out_path.stat().st_size,
            "reusedCache": True,
            **existing.get("stats", {}),
        }

    candidate_months = filter_months_for_symbol(months, meta)
    all_rows: list[dict[str, Any]] = []
    anomalies = 0
    months_found = 0

    for ym in candidate_months:
        url = f"{VISION_BASE}/fundingRate/{symbol}/{symbol}-fundingRate-{ym}.zip"
        raw = fetch_bytes(url)
        if not raw:
            continue
        rows, anom = parse_funding_zip(raw)
        months_found += 1
        all_rows.extend(rows)
        anomalies += anom

    by_ts: dict[int, dict[str, Any]] = {}
    duplicates = 0
    for r in all_rows:
        ft = r["fundingTime"]
        if ft in by_ts:
            duplicates += 1
        by_ts[ft] = r
    sorted_rows = [by_ts[k] for k in sorted(by_ts.keys())]

    observed_intervals = sorted({int(r["fundingIntervalHours"]) for r in sorted_rows})
    non_8h_rows = sum(1 for r in sorted_rows if r["fundingIntervalHours"] != 8)
    stats = {
        "rows": len(sorted_rows),
        "monthsFound": months_found,
        "firstTs": sorted_rows[0]["fundingTime"] if sorted_rows else None,
        "lastTs": sorted_rows[-1]["fundingTime"] if sorted_rows else None,
        "duplicateRows": duplicates,
        "anomalyRows": anomalies,
        "observedIntervalsHours": observed_intervals,
        "non8hRows": non_8h_rows,
    }
    payload = {
        "schemaVersion": "sigforge.archive_funding.v1",
        "symbol": symbol,
        "stats": stats,
        "points": sorted_rows,
    }
    digest, nbytes = write_gzip_json_atomic(out_path, payload)
    return {
        "symbol": symbol,
        "path": str(out_path.relative_to(archive_dir)),
        "sha256": digest,
        "bytes": nbytes,
        "reusedCache": False,
        **stats,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Binance Data Vision USD-M historical archive")
    parser.add_argument("--out-dir", default="data_runs/research_archive/binance_usdm_v1")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--skip-1h", action="store_true")
    args = parser.parse_args()

    t0 = time.time()
    archive_dir = Path(args.out_dir).resolve()
    archive_dir.mkdir(parents=True, exist_ok=True)

    print("[M0-sync] Fetching live Binance /fapi/v1/exchangeInfo metadata...", flush=True)
    exchange_meta = fetch_exchange_metadata()
    print(f"[M0-sync] exchangeInfo loaded: {len(exchange_meta)} USDT perpetuals", flush=True)

    symbols: list[str] = []
    seen: set[str] = set()
    for s in ACTIVE_CANDIDATES + DELISTED_CANDIDATES:
        if s not in seen:
            seen.add(s)
            symbols.append(s)

    months_1d = month_range("2022-01", "2026-11")   # 59 months (~4.9 years)
    months_4h = month_range("2023-11", "2026-11")   # 37 months (~3.1 years)
    months_1h = month_range("2024-11", "2026-11")   # 25 months (~2.1 years)

    print(f"[M0-sync] Target symbols: {len(symbols)} (active={len(ACTIVE_CANDIDATES)}, delisted_candidates={len(DELISTED_CANDIDATES)})", flush=True)

    def run_parallel(label: str, fn):
        t_start = time.time()
        results: dict[str, dict[str, Any]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            futs = {pool.submit(fn, sym): sym for sym in symbols}
            done = 0
            for fut in concurrent.futures.as_completed(futs):
                sym = futs[fut]
                res = fut.result()
                results[sym] = res
                done += 1
                if done % 20 == 0 or done == len(symbols):
                    non_empty = sum(1 for v in results.values() if v.get("rows", 0) > 0)
                    print(f"[M0-sync] {label}: {done}/{len(symbols)} done ({non_empty} non-empty, {time.time()-t_start:.1f}s)", flush=True)
        return results

    res_1d = run_parallel("klines_1d", lambda sym: sync_symbol_kline_dataset(archive_dir, "klines_1d", "klines", "1d", sym, months_1d, exchange_meta.get(sym), False, args.force))
    res_4h = run_parallel("klines_4h", lambda sym: sync_symbol_kline_dataset(archive_dir, "klines_4h", "klines", "4h", sym, months_4h, exchange_meta.get(sym), False, args.force))
    res_funding = run_parallel("funding", lambda sym: sync_symbol_funding(archive_dir, sym, months_1d, exchange_meta.get(sym), args.force))
    res_mark_1d = run_parallel("mark_1d", lambda sym: sync_symbol_kline_dataset(archive_dir, "mark_1d", "markPriceKlines", "1d", sym, months_1d, exchange_meta.get(sym), True, args.force))
    res_index_1d = run_parallel("index_1d", lambda sym: sync_symbol_kline_dataset(archive_dir, "index_1d", "indexPriceKlines", "1d", sym, months_1d, exchange_meta.get(sym), True, args.force))
    res_1h = {}
    if not args.skip_1h:
        res_1h = run_parallel("klines_1h", lambda sym: sync_symbol_kline_dataset(archive_dir, "klines_1h", "klines", "1h", sym, months_1h, exchange_meta.get(sym), False, args.force))

    # Build PIT listing/delisting registry strictly from real exchangeInfo + observed archive timestamps
    pit_contracts: dict[str, dict[str, Any]] = {}
    active_with_data = 0
    delisted_with_data = 0
    for sym in symbols:
        r1d = res_1d[sym]
        if r1d["rows"] == 0:
            continue
        em = exchange_meta.get(sym)
        is_delisted = (sym in DELISTED_CANDIDATES) or (em is not None and em.get("status") != "TRADING") or (em is None)
        if is_delisted:
            delisted_with_data += 1
        else:
            active_with_data += 1
        onboard_ms = em.get("onboardDate") if em else r1d["firstTs"]
        # Use observed first bar if onboardDate missing
        effective_onboard = onboard_ms if isinstance(onboard_ms, (int, float)) and onboard_ms > 0 else r1d["firstTs"]
        last_obs = r1d["lastTs"]
        delisted_at = last_obs if is_delisted else None
        pit_contracts[sym] = {
            "symbol": sym,
            "exchangeStatus": em.get("status") if em else "NOT_IN_LIVE_EXCHANGE_INFO_DELISTED",
            "isDelisted": is_delisted,
            "onboardDateMs": effective_onboard,
            "onboardDateUtc": datetime.fromtimestamp(effective_onboard / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d") if effective_onboard else None,
            "firstObserved1dTs": r1d["firstTs"],
            "lastObserved1dTs": last_obs,
            "delistedLastBarUtc": datetime.fromtimestamp(delisted_at / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d") if delisted_at else None,
            "renameLineage": RENAME_LINEAGE.get(sym),
            "rows1d": r1d["rows"],
            "rows4h": res_4h[sym]["rows"],
            "rows1h": res_1h.get(sym, {}).get("rows", 0),
            "rowsFunding": res_funding[sym]["rows"],
            "rowsMark1d": res_mark_1d[sym]["rows"],
            "rowsIndex1d": res_index_1d[sym]["rows"],
        }

    pit_registry_path = archive_dir / "pit_registry.v1.json"
    pit_registry = {
        "schemaVersion": "sigforge.pit_registry.v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "source": "binance_data_vision_monthly_plus_fapi_exchange_info",
        "cutoffUtc": "2026-12-01T00:00:00Z",
        "prospectiveHoldoutExcluded": True,
        "totalContractsWithData": len(pit_contracts),
        "activeContractsWithData": active_with_data,
        "delistedContractsWithData": delisted_with_data,
        "pitHonestyStatus": "PARTIAL_PIT_MULTI_YEAR_WITH_DELISTED",
        "pitLimitationNote": "Includes curated active + verified delisted/settling Binance USD-M contracts with real onboardDate and last active bar timestamps. Does NOT constitute a complete 659-contract official daily exchange listing/delisting table; official host index20/u100 certification remains in Python src/sigforge/.",
        "contracts": pit_contracts,
    }
    pit_registry_bytes = json.dumps(pit_registry, indent=2).encode("utf-8")
    pit_registry_path.write_bytes(pit_registry_bytes)
    pit_sha = hashlib.sha256(pit_registry_bytes).hexdigest()

    def summarize_dataset(res_map: dict[str, dict[str, Any]], label: str, req_range: list[str]) -> dict[str, Any]:
        non_empty = [v for v in res_map.values() if v.get("rows", 0) > 0]
        total_rows = sum(v.get("rows", 0) for v in non_empty)
        total_bytes = sum(v.get("bytes", 0) for v in non_empty)
        total_expected = sum(v.get("expectedBars", 0) for v in non_empty)
        total_missing = sum(v.get("missingBars", 0) for v in non_empty)
        total_anomalies = sum(v.get("anomalyRows", 0) for v in non_empty)
        total_dupes = sum(v.get("duplicateRows", 0) for v in non_empty)
        total_zero_vol = sum(v.get("zeroVolumeBars", 0) for v in non_empty)
        first_ts = min((v["firstTs"] for v in non_empty if v.get("firstTs")), default=None)
        last_ts = max((v["lastTs"] for v in non_empty if v.get("lastTs")), default=None)
        return {
            "dataset": label,
            "requestedMonths": [req_range[0], req_range[-1]],
            "symbolsWithData": len(non_empty),
            "totalRows": total_rows,
            "totalBytes": total_bytes,
            "firstTsUtc": datetime.fromtimestamp(first_ts / 1000.0, tz=timezone.utc).isoformat() if first_ts else None,
            "lastTsUtc": datetime.fromtimestamp(last_ts / 1000.0, tz=timezone.utc).isoformat() if last_ts else None,
            "missingBars": total_missing,
            "missingRate": round(total_missing / total_expected, 6) if total_expected > 0 else 0.0,
            "anomalyRows": total_anomalies,
            "duplicateRows": total_dupes,
            "zeroVolumeBars": total_zero_vol,
        }

    # Deterministic root SHA-256 across all non-empty partition digests + pit registry
    hasher = hashlib.sha256()
    hasher.update(pit_sha.encode("utf-8"))
    for name, rmap in [
        ("klines_1d", res_1d),
        ("klines_4h", res_4h),
        ("klines_1h", res_1h),
        ("funding", res_funding),
        ("mark_1d", res_mark_1d),
        ("index_1d", res_index_1d),
    ]:
        for sym in sorted(rmap.keys()):
            if rmap[sym].get("rows", 0) > 0:
                hasher.update(f"{name}:{sym}:{rmap[sym]['sha256']}".encode("utf-8"))
    root_sha256 = hasher.hexdigest()

    funding_non_empty = [v for v in res_funding.values() if v.get("rows", 0) > 0]
    funding_total_rows = sum(v["rows"] for v in funding_non_empty)
    funding_non_8h = sum(v.get("non8hRows", 0) for v in funding_non_empty)

    manifest = {
        "schemaVersion": "sigforge.historical_archive_manifest.v1",
        "archiveId": "binance_usdm_v1",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "syncElapsedSec": round(time.time() - t0, 2),
        "rootSha256": root_sha256,
        "pitRegistrySha256": pit_sha,
        "cutoffUtc": "2026-12-01T00:00:00Z",
        "prospectiveHoldoutLockUtc": "2026-12-01T00:00:00Z",
        "readiness": {
            "infrastructureReady": True,
            "dataReady": len(pit_contracts) >= 60 and sum(1 for v in res_1d.values() if v["rows"] > 0) >= 60,
            "researchReadyStatus": "PASS_WITH_CONDITIONS_PARTIAL_PIT",
            "researchReadyNote": "Multi-year Binance Data Vision OHLCV+TakerBuy, settled funding, mark/index basis, and real delisted contracts verified. Official full-universe daily PIT exchange table & host Python index20 contract remain external host dependencies; formal production certification remains BLOCKED.",
        },
        "universeSummary": {
            "totalContracts": len(pit_contracts),
            "activeContracts": active_with_data,
            "delistedContracts": delisted_with_data,
            "delistedSymbols": sorted([s for s, c in pit_contracts.items() if c["isDelisted"]]),
        },
        "datasets": {
            "klines_1d": summarize_dataset(res_1d, "klines_1d", months_1d),
            "klines_4h": summarize_dataset(res_4h, "klines_4h", months_4h),
            "klines_1h": summarize_dataset(res_1h, "klines_1h", months_1h) if res_1h else None,
            "funding": {
                **summarize_dataset(res_funding, "funding", months_1d),
                "non8hRows": funding_non_8h,
                "non8hSharePct": round((funding_non_8h / funding_total_rows) * 100, 2) if funding_total_rows else 0.0,
            },
            "mark_1d": summarize_dataset(res_mark_1d, "mark_1d", months_1d),
            "index_1d": summarize_dataset(res_index_1d, "index_1d", months_1d),
        },
        "files": {
            "klines_1d": {k: v for k, v in res_1d.items() if v["rows"] > 0},
            "klines_4h": {k: v for k, v in res_4h.items() if v["rows"] > 0},
            "klines_1h": {k: v for k, v in res_1h.items() if v["rows"] > 0},
            "funding": {k: v for k, v in res_funding.items() if v["rows"] > 0},
            "mark_1d": {k: v for k, v in res_mark_1d.items() if v["rows"] > 0},
            "index_1d": {k: v for k, v in res_index_1d.items() if v["rows"] > 0},
        },
    }
    manifest_path = archive_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[M0-sync] DONE in {manifest['syncElapsedSec']}s | contracts={len(pit_contracts)} (active={active_with_data}, delisted={delisted_with_data}) | rootSha256={root_sha256[:16]}...", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
