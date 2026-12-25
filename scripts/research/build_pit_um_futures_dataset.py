#!/usr/bin/env python3
"""Build a versioned, strictly pre-Holdout (< 2026-12-01) Binance UM Futures PIT universe dataset.

Combines free, public, cryptographically verifiable primary archive sources:
  1. Binance Data Vision public S3 ListObjectsV2 index over ``data/futures/um/monthly/klines/``,
     ``monthly/fundingRate/``, ``monthly/markPriceKlines/``, and ``daily/klines/`` — recovers ALL
     historical USD-M contracts including delisted/migrated tickers completely absent from live
     ``/fapi/v1/exchangeInfo`` (e.g., LUNAUSDT, SRMUSDT, MATICUSDT, EOSUSDT, RNDRUSDT, etc.).
  2. Live ``/fapi/v1/exchangeInfo`` snapshot (strictly tagged as current-state cross-reference, NEVER
     treated as complete historical universe).
  3. Official Binance Data Vision monthly ``1d`` kline archives (``~1.2 KB/zip``, strictly filtered
     to ``month < 2026-12``) for every historical USDT perpetual contract, giving day-level listing,
     delisting, activity-gap, and exact causal trailing ``quote_volume`` for monthly/weekly PIT pools.

Resumable, idempotent, polite low-concurrency (default 4 workers with keep-alive), WAL SQLite,
free-disk guard, SHA-256 manifest, zero modification to ``active_klines``, locked snapshots, or Holdout.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sigforge.layer0_universe.pit_um_futures import (  # noqa: E402
    DAY_MS,
    HOLDOUT_CUTOFF_MS,
    HOLDOUT_CUTOFF_UTC,
    KNOWN_TICKER_REUSE_SPLITS_MS,
    KNOWN_UM_MIGRATION_MAP,
    KNOWN_UM_MIGRATIONS,
    SCHEMA_VERSION,
    AssetClass,
    EvidenceConfidence,
    LifecycleStatus,
    classify_um_asset_class,
    is_delivery_symbol,
)

S3_BASE = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
VISION_BASE = "https://data.binance.vision"
FAPI_EXCHANGE_INFO = "https://fapi.binance.com/fapi/v1/exchangeInfo"
S3_NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
CUTOFF_YM = "2026-11"  # strictly < 2026-12-01 UTC Holdout

PIT_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 30000;

CREATE TABLE IF NOT EXISTS dataset_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contracts (
    symbol TEXT PRIMARY KEY,
    base_asset TEXT,
    quote_asset TEXT,
    contract_type TEXT,
    asset_class TEXT NOT NULL DEFAULT 'CRYPTO_PERPETUAL',
    underlying_type TEXT,
    underlying_subtypes TEXT,
    ticker_reuse_split_ts_ms INTEGER,
    lifecycle_status TEXT NOT NULL,
    evidence_confidence TEXT NOT NULL,
    in_s3_monthly_klines INTEGER NOT NULL,
    in_s3_daily_klines INTEGER NOT NULL,
    in_exchangeinfo_now INTEGER NOT NULL,
    exchangeinfo_status_now TEXT,
    exchangeinfo_onboard_ms INTEGER,
    exchangeinfo_delivery_ms INTEGER,
    first_archive_month TEXT,
    last_archive_month TEXT,
    archive_kline_months INTEGER NOT NULL DEFAULT 0,
    first_archive_ts_ms INTEGER,
    last_archive_ts_ms INTEGER,
    active_days INTEGER NOT NULL DEFAULT 0,
    expected_span_days INTEGER NOT NULL DEFAULT 0,
    gap_days INTEGER NOT NULL DEFAULT 0,
    total_quote_volume_usdt REAL NOT NULL DEFAULT 0.0,
    funding_first_month TEXT,
    funding_last_month TEXT,
    funding_archive_months INTEGER NOT NULL DEFAULT 0,
    mark_archive_months INTEGER NOT NULL DEFAULT 0,
    migration_target TEXT,
    migration_type TEXT,
    conflict_flags TEXT,
    observed_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_klines (
    symbol TEXT NOT NULL,
    day_ts_ms INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    quote_volume REAL NOT NULL,
    trades INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (symbol, day_ts_ms)
) WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS idx_daily_klines_ts ON daily_klines(day_ts_ms);

CREATE TABLE IF NOT EXISTS monthly_files_ledger (
    symbol TEXT NOT NULL,
    ym TEXT NOT NULL,
    zip_sha256 TEXT NOT NULL,
    rows INTEGER NOT NULL,
    fetched_at_utc TEXT NOT NULL,
    PRIMARY KEY (symbol, ym)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS symbol_migrations (
    old_symbol TEXT PRIMARY KEY,
    new_symbol TEXT,
    migration_type TEXT NOT NULL,
    effective_month_utc TEXT NOT NULL,
    note TEXT NOT NULL,
    confidence TEXT NOT NULL
);
"""


def _http_get_bytes(url: str, *, timeout: float = 30.0, retries: int = 4) -> bytes:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SigForge-PIT-Builder/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise
            last_err = exc
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.5 * (2**attempt))
    raise RuntimeError(f"GET failed after {retries} retries: {url} ({last_err})")


def _s3_list_prefixes(prefix: str) -> list[str]:
    out: list[str] = []
    token: str | None = None
    while True:
        url = f"{S3_BASE}?list-type=2&delimiter=/&prefix={urllib.parse.quote(prefix, safe='/')}"
        if token:
            url += "&continuation-token=" + urllib.parse.quote(token, safe="")
        root = ET.fromstring(_http_get_bytes(url))
        for cp in root.findall("s3:CommonPrefixes/s3:Prefix", S3_NS):
            if cp.text:
                out.append(cp.text.rstrip("/").split("/")[-1])
        if root.findtext("s3:IsTruncated", default="false", namespaces=S3_NS).lower() == "true":
            token = root.findtext("s3:NextContinuationToken", namespaces=S3_NS)
        else:
            break
    return sorted(set(out))


def _s3_list_zip_months(prefix: str, *, max_ym: str = CUTOFF_YM) -> list[str]:
    """List YYYY-MM months from S3 monthly archive zip keys strictly <= ``max_ym``."""
    months: list[str] = []
    token: str | None = None
    while True:
        url = f"{S3_BASE}?list-type=2&prefix={urllib.parse.quote(prefix, safe='/')}"
        if token:
            url += "&continuation-token=" + urllib.parse.quote(token, safe="")
        root = ET.fromstring(_http_get_bytes(url))
        for c in root.findall("s3:Contents", S3_NS):
            key = c.findtext("s3:Key", default="", namespaces=S3_NS)
            if not key.endswith(".zip"):
                continue
            fname = key.rsplit("/", 1)[-1][:-4]  # e.g. BTCUSDT-1d-2021-01
            parts = fname.rsplit("-", 2)
            if len(parts) == 3 and len(parts[1]) == 4 and len(parts[2]) == 2:
                ym = f"{parts[1]}-{parts[2]}"
                if ym <= max_ym:
                    months.append(ym)
        if root.findtext("s3:IsTruncated", default="false", namespaces=S3_NS).lower() == "true":
            token = root.findtext("s3:NextContinuationToken", namespaces=S3_NS)
        else:
            break
    return sorted(set(months))


def _fetch_monthly_1d_zip(symbol: str, ym: str) -> tuple[str, str, str, list[tuple[Any, ...]]]:
    sym_q = urllib.parse.quote(symbol, safe="")
    url = f"{VISION_BASE}/data/futures/um/monthly/klines/{sym_q}/1d/{sym_q}-1d-{ym}.zip"
    raw = _http_get_bytes(url)
    sha = hashlib.sha256(raw).hexdigest()
    rows: list[tuple[Any, ...]] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        csv_name = next((n for n in zf.namelist() if n.endswith(".csv")), None)
        if not csv_name:
            return symbol, ym, sha, rows
        with zf.open(csv_name) as fh:
            reader = csv.reader(io.TextIOWrapper(fh, encoding="utf-8"))
            for row in reader:
                if not row or not row[0].isdigit():
                    continue
                open_ms = int(row[0])
                if open_ms >= HOLDOUT_CUTOFF_MS:
                    continue
                # Normalize to exact UTC day floor (00:00:00Z)
                day_ms = (open_ms // DAY_MS) * DAY_MS
                rows.append((
                    symbol,
                    day_ms,
                    float(row[1]),
                    float(row[2]),
                    float(row[3]),
                    float(row[4]),
                    float(row[5]),
                    float(row[7]),
                    int(float(row[8])) if len(row) > 8 and row[8] else 0,
                ))
    return symbol, ym, sha, rows


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _list_symbol_inventory(sym: str, has_fund: bool, has_mark: bool) -> dict[str, Any]:
    kline_months = _s3_list_zip_months(f"data/futures/um/monthly/klines/{sym}/1d/", max_ym=CUTOFF_YM)
    fund_months = _s3_list_zip_months(f"data/futures/um/monthly/fundingRate/{sym}/", max_ym=CUTOFF_YM) if has_fund else []
    mark_months = _s3_list_zip_months(f"data/futures/um/monthly/markPriceKlines/{sym}/1d/", max_ym=CUTOFF_YM) if has_mark else []
    return {
        "symbol": sym,
        "kline_months": kline_months,
        "fund_months": fund_months,
        "mark_months": mark_months,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build versioned pre-Holdout Binance UM Futures PIT dataset")
    parser.add_argument("--out-dir", required=True, help="Target directory for PIT SQLite DB and manifest")
    parser.add_argument("--workers", type=int, default=6, help="Polite concurrent HTTPS workers (default: 6)")
    parser.add_argument("--min-free-gb", type=float, default=5.0, help="Abort if free disk space drops below threshold")
    parser.add_argument("--limit-symbols", type=int, default=0, help="Optional symbol limit for smoke tests (0=all)")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(out_dir).free / (1024**3)
    if free_gb < args.min_free_gb:
        raise SystemExit(f"INSUFFICIENT_DISK: {free_gb:.2f} GB free < {args.min_free_gb:.2f} GB")

    t0 = time.monotonic()
    observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    print("[1/5] Discovering full historical Binance UM universe from S3 + exchangeInfo...")
    s3_kline_all = _s3_list_prefixes("data/futures/um/monthly/klines/")
    s3_fund_set = set(_s3_list_prefixes("data/futures/um/monthly/fundingRate/"))
    s3_mark_set = set(_s3_list_prefixes("data/futures/um/monthly/markPriceKlines/"))
    s3_daily_set = set(_s3_list_prefixes("data/futures/um/daily/klines/"))

    ex_raw = json.loads(_http_get_bytes(FAPI_EXCHANGE_INFO).decode("utf-8"))
    ex_map: dict[str, dict[str, Any]] = {
        str(s["symbol"]): s for s in (ex_raw.get("symbols") or []) if isinstance(s, dict) and s.get("symbol")
    }

    # Include all USDT-quoted symbols observed in S3 monthly klines (and track daily-only symbols separately)
    all_usdt_monthly = sorted(s for s in s3_kline_all if s.endswith("USDT") or "_2" in s and "USDT_" in s)
    perpetual_usdt = [s for s in all_usdt_monthly if s.endswith("USDT") and not is_delivery_symbol(s)]
    delivery_usdt = [s for s in all_usdt_monthly if is_delivery_symbol(s)]
    daily_only_usdt = sorted(s for s in s3_daily_set if s.endswith("USDT") and s not in set(s3_kline_all))

    if args.limit_symbols > 0:
        perpetual_usdt = perpetual_usdt[: args.limit_symbols]

    print(
        f"  Discovered S3 monthly USDT perpetuals={len(perpetual_usdt)}, delivery={len(delivery_usdt)}, "
        f"daily_only={len(daily_only_usdt)}, live_exchangeInfo={len(ex_map)}"
    )

    db_path = out_dir / "pit_um_futures_2020_202611.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(PIT_SCHEMA)
    # Schema migration for existing PIT DBs built before P1 asset_class columns
    existing_cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(contracts)").fetchall()}
    for col_name, col_ddl in (
        ("asset_class", "TEXT NOT NULL DEFAULT 'CRYPTO_PERPETUAL'"),
        ("underlying_type", "TEXT"),
        ("underlying_subtypes", "TEXT"),
        ("ticker_reuse_split_ts_ms", "INTEGER"),
    ):
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE contracts ADD COLUMN {col_name} {col_ddl}")
    conn.commit()

    # Record known migrations
    conn.executemany(
        "INSERT OR REPLACE INTO symbol_migrations (old_symbol, new_symbol, migration_type, effective_month_utc, note, confidence) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [(m.old_symbol, m.new_symbol, m.migration_type, m.effective_month_utc, m.note, m.confidence) for m in KNOWN_UM_MIGRATIONS],
    )
    conn.commit()

    # Step 2: List exact available monthly archives (< 2026-12) for every USDT perpetual symbol
    print(f"[2/5] Listing monthly 1d/funding/mark archive inventories for {len(perpetual_usdt)} USDT perpetuals...")
    inventory: dict[str, dict[str, Any]] = {}
    inv_cache = out_dir / ".s3_inventory_cache.json"
    if inv_cache.is_file():
        try:
            cached = json.loads(inv_cache.read_text(encoding="utf-8"))
            if isinstance(cached, dict):
                inventory = cached
        except (OSError, ValueError):
            inventory = {}

    todo_inv = [s for s in perpetual_usdt if s not in inventory]
    if todo_inv:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = {
                pool.submit(_list_symbol_inventory, sym, sym in s3_fund_set, sym in s3_mark_set): sym
                for sym in todo_inv
            }
            done_cnt = 0
            for fut in as_completed(futs):
                sym = futs[fut]
                try:
                    inventory[sym] = fut.result()
                except Exception as exc:  # noqa: BLE001
                    print(f"  WARN inventory {sym}: {exc}", file=sys.stderr)
                    inventory[sym] = {"symbol": sym, "kline_months": [], "fund_months": [], "mark_months": [], "error": str(exc)}
                done_cnt += 1
                if done_cnt % 150 == 0 or done_cnt == len(todo_inv):
                    inv_cache.write_text(json.dumps(inventory), encoding="utf-8")
                    print(f"  inventory progress: {done_cnt}/{len(todo_inv)}")
        inv_cache.write_text(json.dumps(inventory), encoding="utf-8")

    # Step 3: Download missing monthly 1d kline zips (resumable via monthly_files_ledger)
    existing_ledger = {
        (str(r[0]), str(r[1]))
        for r in conn.execute("SELECT symbol, ym FROM monthly_files_ledger").fetchall()
    }
    download_jobs: list[tuple[str, str]] = []
    for sym in perpetual_usdt:
        for ym in (inventory.get(sym) or {}).get("kline_months") or []:
            if ym <= CUTOFF_YM and (sym, ym) not in existing_ledger:
                download_jobs.append((sym, ym))

    print(f"[3/5] Downloading {len(download_jobs)} missing monthly 1d kline zips (already cached: {len(existing_ledger)})...")
    dl_errors: list[str] = []
    if download_jobs:
        batch_rows: list[tuple[Any, ...]] = []
        batch_ledger: list[tuple[Any, ...]] = []
        done_dl = 0
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = {pool.submit(_fetch_monthly_1d_zip, sym, ym): (sym, ym) for sym, ym in download_jobs}
            for fut in as_completed(futs):
                sym, ym = futs[fut]
                try:
                    _, _, sha, rows = fut.result()
                    batch_rows.extend(rows)
                    batch_ledger.append((sym, ym, sha, len(rows), observed_at))
                except Exception as exc:  # noqa: BLE001
                    dl_errors.append(f"{sym}:{ym}:{type(exc).__name__}")
                done_dl += 1
                if len(batch_ledger) >= 200 or done_dl == len(download_jobs):
                    if batch_rows:
                        conn.executemany(
                            "INSERT OR REPLACE INTO daily_klines "
                            "(symbol, day_ts_ms, open, high, low, close, volume, quote_volume, trades) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            batch_rows,
                        )
                    if batch_ledger:
                        conn.executemany(
                            "INSERT OR REPLACE INTO monthly_files_ledger (symbol, ym, zip_sha256, rows, fetched_at_utc) "
                            "VALUES (?, ?, ?, ?, ?)",
                            batch_ledger,
                        )
                    conn.commit()
                    batch_rows.clear()
                    batch_ledger.clear()
                    if done_dl % 2000 == 0 or done_dl == len(download_jobs):
                        print(f"  download progress: {done_dl}/{len(download_jobs)} (errors={len(dl_errors)})")

    # Step 4: Reconstruct contracts metadata & provenance from real daily_klines + S3 + exchangeInfo
    print("[4/5] Reconstructing PIT contract lifecycle & provenance metadata...")
    agg_stats = {
        str(r[0]): (int(r[1]), int(r[2]), int(r[3]), float(r[4] or 0.0))
        for r in conn.execute(
            "SELECT symbol, MIN(day_ts_ms), MAX(day_ts_ms), COUNT(*), SUM(quote_volume) "
            "FROM daily_klines GROUP BY symbol"
        ).fetchall()
    }

    contract_rows: list[tuple[Any, ...]] = []
    status_counts: dict[str, int] = {}
    asset_class_counts: dict[str, int] = {}
    conf_counts: dict[str, int] = {}
    reused_tickers: list[dict[str, Any]] = []
    tradfi_reuse_cutoff_ms = int(datetime(2025, 6, 1, tzinfo=timezone.utc).timestamp() * 1000)

    for sym in perpetual_usdt:
        inv = inventory.get(sym) or {}
        km = inv.get("kline_months") or []
        fm = inv.get("fund_months") or []
        mm = inv.get("mark_months") or []
        ex = ex_map.get(sym)
        mig = KNOWN_UM_MIGRATION_MAP.get(sym)
        st = agg_stats.get(sym)

        in_ex = 1 if ex is not None else 0
        ex_status = str(ex.get("status")) if ex else None
        ex_onboard = int(ex["onboardDate"]) if (ex and ex.get("onboardDate")) else None
        ex_delivery = int(ex["deliveryDate"]) if (ex and ex.get("deliveryDate")) else None
        contract_type = str(ex.get("contractType")) if (ex and ex.get("contractType")) else "PERPETUAL"
        underlying_type = str(ex.get("underlyingType")) if (ex and ex.get("underlyingType")) else None
        subtypes_list = [str(x) for x in (ex.get("underlyingSubType") or [])] if ex else []
        underlying_subtypes = ",".join(subtypes_list) if subtypes_list else None
        base_asset = str(ex.get("baseAsset")) if (ex and ex.get("baseAsset")) else sym[:-4]
        asset_class = classify_um_asset_class(
            sym,
            contract_type=contract_type,
            underlying_type=underlying_type,
            underlying_subtypes=subtypes_list,
        ).value

        if mig is not None and mig.migration_type in ("REBRAND", "MERGER", "REDENOMINATION"):
            lifecycle = LifecycleStatus.MIGRATED_OR_REBRANDED.value
        elif ex_status == "TRADING":
            lifecycle = LifecycleStatus.ACTIVE_TRADING.value
        elif ex is not None:
            lifecycle = LifecycleStatus.DELISTED_IN_EXCHANGEINFO.value
        else:
            lifecycle = LifecycleStatus.DELISTED_GONE_FROM_EXCHANGEINFO.value

        # Honest provenance confidence: all pre-2026-12 archive histories are ARCHIVE_EVIDENCE_RECONSTRUCTED
        # (no real-time daily exchangeInfo capture existed before forward_aux started in Dec 2026).
        confidence = (
            EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value
            if st is not None
            else EvidenceConfidence.UNVERIFIABLE.value
        )

        conflicts: list[str] = []
        split_ts_ms: int | None = KNOWN_TICKER_REUSE_SPLITS_MS.get(sym)
        if st is not None:
            first_ts, last_ts, active_days, total_qv = st
            expected_span = int((last_ts - first_ts) // DAY_MS) + 1
            gap_days = max(0, expected_span - active_days)
            if ex_onboard is not None and abs((ex_onboard // DAY_MS) * DAY_MS - first_ts) > 7 * DAY_MS:
                conflicts.append(
                    f"ONBOARD_VS_FIRST_BAR_DIFF_DAYS:{int((first_ts - ex_onboard) // DAY_MS)}"
                )
            if gap_days > 0:
                conflicts.append(f"ARCHIVE_DAY_GAPS:{gap_days}")
            # Detect Crypto -> TradFi ticker reuse automatically (e.g., ANTUSDT Aragon 2021-2024 vs 2026 TradFi)
            if asset_class.startswith("TRADFI_") and first_ts < tradfi_reuse_cutoff_ms:
                if split_ts_ms is None:
                    # Find largest gap > 90 days in daily_klines to place exact split
                    day_list = [int(r[0]) for r in conn.execute("SELECT day_ts_ms FROM daily_klines WHERE symbol=? ORDER BY day_ts_ms", (sym,)).fetchall()]
                    best_gap, best_mid = 0, tradfi_reuse_cutoff_ms
                    for i in range(1, len(day_list)):
                        g = day_list[i] - day_list[i - 1]
                        if g > best_gap:
                            best_gap = g
                            best_mid = (day_list[i - 1] + day_list[i]) // 2
                    split_ts_ms = best_mid
                conflicts.append(f"TICKER_REUSED_CRYPTO_TO_TRADFI:{split_ts_ms}")
                reused_tickers.append({
                    "symbol": sym,
                    "first_day_utc": datetime.fromtimestamp(first_ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d"),
                    "last_day_utc": datetime.fromtimestamp(last_ts / 1000, tz=timezone.utc).strftime("%Y-%m-%d"),
                    "split_utc": datetime.fromtimestamp(split_ts_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d"),
                    "current_asset_class": asset_class,
                })
        else:
            first_ts = last_ts = None
            active_days = expected_span = gap_days = 0
            total_qv = 0.0
            conflicts.append("NO_PRE_HOLDOUT_1D_BARS")

        if not fm:
            conflicts.append("NO_FUNDING_ARCHIVE_PRE_HOLDOUT")

        status_counts[lifecycle] = status_counts.get(lifecycle, 0) + 1
        asset_class_counts[asset_class] = asset_class_counts.get(asset_class, 0) + 1
        conf_counts[confidence] = conf_counts.get(confidence, 0) + 1

        contract_rows.append((
            sym,
            base_asset,
            "USDT",
            contract_type,
            asset_class,
            underlying_type,
            underlying_subtypes,
            split_ts_ms,
            lifecycle,
            confidence,
            1,
            1 if sym in s3_daily_set else 0,
            in_ex,
            ex_status,
            ex_onboard,
            ex_delivery,
            km[0] if km else None,
            km[-1] if km else None,
            len(km),
            first_ts,
            last_ts,
            active_days,
            expected_span,
            gap_days,
            total_qv,
            fm[0] if fm else None,
            fm[-1] if fm else None,
            len(fm),
            len(mm),
            mig.new_symbol if mig else None,
            mig.migration_type if mig else None,
            ",".join(conflicts) if conflicts else None,
            observed_at,
        ))

    # Also record delivery contracts (metadata only, clearly flagged DELIVERY_CONTRACT)
    for sym in delivery_usdt:
        ex = ex_map.get(sym)
        contract_rows.append((
            sym,
            sym.split("USDT")[0],
            "USDT",
            str(ex.get("contractType")) if (ex and ex.get("contractType")) else "DELIVERY",
            AssetClass.DELIVERY_CONTRACT.value,
            str(ex.get("underlyingType")) if (ex and ex.get("underlyingType")) else "COIN",
            None,
            None,
            LifecycleStatus.DELIVERY_CONTRACT.value,
            EvidenceConfidence.ARCHIVE_EVIDENCE_RECONSTRUCTED.value,
            1,
            1 if sym in s3_daily_set else 0,
            1 if ex else 0,
            str(ex.get("status")) if ex else None,
            int(ex["onboardDate"]) if (ex and ex.get("onboardDate")) else None,
            int(ex["deliveryDate"]) if (ex and ex.get("deliveryDate")) else None,
            None,
            None,
            0,
            None,
            None,
            0,
            0,
            0,
            0.0,
            None,
            None,
            0,
            0,
            None,
            None,
            "DELIVERY_EXCLUDED_FROM_PERP_POOL",
            observed_at,
        ))

    conn.executemany(
        """
        INSERT OR REPLACE INTO contracts (
            symbol, base_asset, quote_asset, contract_type, asset_class, underlying_type, underlying_subtypes,
            ticker_reuse_split_ts_ms, lifecycle_status, evidence_confidence,
            in_s3_monthly_klines, in_s3_daily_klines, in_exchangeinfo_now, exchangeinfo_status_now,
            exchangeinfo_onboard_ms, exchangeinfo_delivery_ms,
            first_archive_month, last_archive_month, archive_kline_months,
            first_archive_ts_ms, last_archive_ts_ms, active_days, expected_span_days, gap_days,
            total_quote_volume_usdt, funding_first_month, funding_last_month, funding_archive_months,
            mark_archive_months, migration_target, migration_type, conflict_flags, observed_at_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        contract_rows,
    )

    # Assert zero Holdout leakage inside DB
    max_ts_row = conn.execute("SELECT MIN(day_ts_ms), MAX(day_ts_ms), COUNT(*) FROM daily_klines").fetchone()
    min_day_ms, max_day_ms, total_daily_rows = int(max_ts_row[0] or 0), int(max_ts_row[1] or 0), int(max_ts_row[2] or 0)
    assert max_day_ms < HOLDOUT_CUTOFF_MS, f"HOLDOUT LEAKAGE DETECTED: max_day_ms={max_day_ms}"

    meta_pairs = {
        "schema_version": SCHEMA_VERSION,
        "built_at_utc": observed_at,
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "max_archive_month": CUTOFF_YM,
        "perpetual_usdt_count": str(len(perpetual_usdt)),
        "delivery_usdt_count": str(len(delivery_usdt)),
        "total_daily_rows": str(total_daily_rows),
    }
    conn.executemany("INSERT OR REPLACE INTO dataset_meta (key, value) VALUES (?, ?)", list(meta_pairs.items()))
    conn.commit()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.execute("PRAGMA journal_mode = DELETE")
    conn.close()

    # Clean up temporary cache file before finalizing manifest
    if inv_cache.is_file():
        inv_cache.unlink()

    print("[5/5] Computing SHA-256 fingerprint & writing pit_manifest.json...")
    db_sha = _file_sha256(db_path)
    elapsed_s = round(time.monotonic() - t0, 2)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "built_at_utc": observed_at,
        "elapsed_seconds": elapsed_s,
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "holdout_isolated": True,
        "max_archive_month_included": CUTOFF_YM,
        "sources": {
            "primary_historical_archive": "Binance Data Vision public S3 (data/futures/um/monthly/{klines/1d,fundingRate,markPriceKlines})",
            "current_state_crossref": FAPI_EXCHANGE_INFO,
            "daily_only_usdt_symbols_excluded_post_cutoff": daily_only_usdt,
        },
        "database": {
            "filename": db_path.name,
            "size_bytes": db_path.stat().st_size,
            "sha256": db_sha,
            "daily_kline_rows": total_daily_rows,
            "min_day_utc": datetime.fromtimestamp(min_day_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d") if min_day_ms else None,
            "max_day_utc": datetime.fromtimestamp(max_day_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d") if max_day_ms else None,
        },
        "coverage_summary": {
            "usdt_perpetuals_indexed": len(perpetual_usdt),
            "usdt_perpetuals_with_pre_holdout_1d_bars": len(agg_stats),
            "usdt_delivery_contracts_catalogued": len(delivery_usdt),
            "lifecycle_status_counts": status_counts,
            "asset_class_counts": asset_class_counts,
            "ticker_reuse_crypto_to_tradfi": reused_tickers,
            "evidence_confidence_counts": conf_counts,
            "download_errors_count": len(dl_errors),
            "download_errors_sample": dl_errors[:20],
        },
        "honest_unverifiable_gaps_free_public": [
            "Historical daily tickSize / stepSize / minNotional rule-change effective timestamps prior to Dec 2026 forward_aux capture",
            "Historical maintenance margin / leverage bracket tier changes and VIP fee schedule transitions",
            "Intra-day temporary matching-engine halts / maintenance windows not reflected in 1d bar presence",
            "Official Binance delisting announcement publication timestamps vs settlement timestamps (reconstructed from final 1d bar)",
            "Ultra-short-lived perpetuals (< 1 calendar month) if never archived into monthly S3 directory",
        ],
    }
    manifest_path = out_dir / "pit_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    m_sha = _file_sha256(manifest_path)
    print(f"DONE in {elapsed_s}s: db={db_path.name} ({db_path.stat().st_size/1e6:.2f} MB, sha={db_sha[:16]}...) manifest_sha={m_sha[:16]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
