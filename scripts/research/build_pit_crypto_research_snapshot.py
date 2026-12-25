#!/usr/bin/env python3
"""Build an immutable, strictly pre-Holdout (< 2026-12-01) Pure-Crypto PIT Top-20 research snapshot.

Maximizes reuse of verified local/cloud databases (zero duplicate downloading):
  - Reuses 1h OHLCV from ``active_klines/klines_1h.db`` (strictly ``ts < 2026-12-01``).
  - Reuses observed funding & exact ``OBSERVED_SETTLEMENT_MARK`` from
    ``cs_mapt_multiyear/funding_mark_fixed20_2021_202611.db``.
  - Incrementally fetches ONLY missing ``(symbol, YYYY-MM)`` official Binance Vision zips
    (``klines/1h``, ``fundingRate``, ``markPriceKlines/1h``) for every pure-Crypto symbol that
    causally enters the historical PIT Top-20 schedule across ``[2021-01-01, 2026-11-30]``
    (including 60d+ warmup before first entry and exit buffer through delisting/exit).

Strictly separates:
  - ``OBSERVED_SETTLEMENT_MARK`` (verbatim real settlement mark price from recovery archive)
  - ``MARK_KLINE_1H_CAUSAL_PROXY`` (strictly causal ``markPriceKlines_1h.close(T - 1h)``)
  - ``UNRESOLVED`` (falls back causally at runner time; never silently disguised as observed)

Never downloads or exposes any timestamp ``>= 2026-12-01 UTC``.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import shutil
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sigforge.layer0_universe.pit_um_futures import (  # noqa: E402
    HOLDOUT_CUTOFF_MS,
    HOLDOUT_CUTOFF_UTC,
    AssetClass,
    PitUmUniverseEngine,
    compute_pool_turnover_and_overlap,
)
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import FIXED_20_UNIVERSE  # noqa: E402

VISION_BASE = "https://data.binance.vision"
HOUR_MS = 3_600_000
CUTOFF_YM = "2026-11"
MIN_YM = "2020-10"

KLINES_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 30000;
CREATE TABLE IF NOT EXISTS klines_1h (
    symbol TEXT NOT NULL,
    ts INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    quote_volume REAL NOT NULL,
    PRIMARY KEY (symbol, ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS files_ledger (
    dataset TEXT NOT NULL,
    symbol TEXT NOT NULL,
    ym TEXT NOT NULL,
    status TEXT NOT NULL,
    zip_sha256 TEXT,
    rows INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL,
    PRIMARY KEY (dataset, symbol, ym)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pit_weekly_membership (
    as_of_ts_ms INTEGER NOT NULL,
    as_of_utc TEXT NOT NULL,
    rank INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    trailing_quote_volume_usdt REAL NOT NULL,
    lifecycle_status TEXT NOT NULL,
    evidence_confidence TEXT NOT NULL,
    PRIMARY KEY (as_of_ts_ms, symbol)
) WITHOUT ROWID;
"""

FUNDING_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 30000;
CREATE TABLE IF NOT EXISTS funding_events (
    symbol TEXT NOT NULL,
    funding_time_ms INTEGER NOT NULL,
    funding_rate REAL NOT NULL,
    mark_price REAL,
    mark_price_source TEXT NOT NULL,
    rate_source TEXT NOT NULL,
    PRIMARY KEY (symbol, funding_time_ms)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mark_1h_cache (
    symbol TEXT NOT NULL,
    ts INTEGER NOT NULL,
    close REAL NOT NULL,
    PRIMARY KEY (symbol, ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS files_ledger (
    dataset TEXT NOT NULL,
    symbol TEXT NOT NULL,
    ym TEXT NOT NULL,
    status TEXT NOT NULL,
    zip_sha256 TEXT,
    rows INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL,
    PRIMARY KEY (dataset, symbol, ym)
) WITHOUT ROWID;
"""


def _http_get_bytes(url: str, *, timeout: float = 30.0, retries: int = 4) -> bytes | None:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SigForge-PIT-Snapshot/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            last_err = exc
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.5 * (2**attempt))
    raise RuntimeError(f"GET failed after {retries} retries: {url} ({last_err})")


def _shift_ym(ym: str, delta_months: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    tot = y * 12 + (m - 1) + delta_months
    ny, nm = divmod(tot, 12)
    return f"{ny:04d}-{nm + 1:02d}"


def _ym_range(ym_start: str, ym_end: str) -> list[str]:
    lo = max(MIN_YM, ym_start)
    hi = min(CUTOFF_YM, ym_end)
    if lo > hi:
        return []
    out: list[str] = []
    cur = lo
    while cur <= hi:
        out.append(cur)
        cur = _shift_ym(cur, 1)
    return out


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _fetch_1h_kline_zip(symbol: str, ym: str) -> tuple[str, str, str | None, list[tuple[Any, ...]]]:
    sq = urllib.parse.quote(symbol, safe="")
    url = f"{VISION_BASE}/data/futures/um/monthly/klines/{sq}/1h/{sq}-1h-{ym}.zip"
    raw = _http_get_bytes(url)
    if raw is None:
        return symbol, ym, None, []
    sha = hashlib.sha256(raw).hexdigest()
    rows: list[tuple[Any, ...]] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        cname = next((n for n in zf.namelist() if n.endswith(".csv")), None)
        if cname:
            with zf.open(cname) as fh:
                for row in csv.reader(io.TextIOWrapper(fh, encoding="utf-8")):
                    if not row or not row[0].isdigit():
                        continue
                    ts = int(row[0])
                    if ts >= HOLDOUT_CUTOFF_MS:
                        continue
                    rows.append((symbol, ts, float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5]), float(row[7])))
    return symbol, ym, sha, rows


def _fetch_funding_zip(symbol: str, ym: str) -> tuple[str, str, str | None, list[tuple[Any, ...]]]:
    sq = urllib.parse.quote(symbol, safe="")
    url = f"{VISION_BASE}/data/futures/um/monthly/fundingRate/{sq}/{sq}-fundingRate-{ym}.zip"
    raw = _http_get_bytes(url)
    if raw is None:
        return symbol, ym, None, []
    sha = hashlib.sha256(raw).hexdigest()
    rows: list[tuple[Any, ...]] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        cname = next((n for n in zf.namelist() if n.endswith(".csv")), None)
        if cname:
            with zf.open(cname) as fh:
                for row in csv.reader(io.TextIOWrapper(fh, encoding="utf-8")):
                    if not row or not row[0].isdigit():
                        continue
                    ft = int(row[0])
                    if ft >= HOLDOUT_CUTOFF_MS:
                        continue
                    # Binance Vision fundingRate CSV: calc_time, funding_interval_hours, last_funding_rate
                    rate = float(row[2]) if len(row) >= 3 else float(row[1])
                    rows.append((symbol, ft, rate, None, "UNRESOLVED", "BINANCE_VISION_MONTHLY"))
    return symbol, ym, sha, rows


def _fetch_mark_1h_zip(symbol: str, ym: str) -> tuple[str, str, str | None, list[tuple[Any, ...]]]:
    sq = urllib.parse.quote(symbol, safe="")
    url = f"{VISION_BASE}/data/futures/um/monthly/markPriceKlines/{sq}/1h/{sq}-1h-{ym}.zip"
    raw = _http_get_bytes(url)
    if raw is None:
        return symbol, ym, None, []
    sha = hashlib.sha256(raw).hexdigest()
    rows: list[tuple[Any, ...]] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        cname = next((n for n in zf.namelist() if n.endswith(".csv")), None)
        if cname:
            with zf.open(cname) as fh:
                for row in csv.reader(io.TextIOWrapper(fh, encoding="utf-8")):
                    if not row or not row[0].isdigit():
                        continue
                    ts = int(row[0])
                    if ts >= HOLDOUT_CUTOFF_MS:
                        continue
                    rows.append((symbol, ts, float(row[4])))
    return symbol, ym, sha, rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build immutable pre-Holdout pure-Crypto PIT research snapshot")
    parser.add_argument("--pit-db", required=True, help="Path to pit_um_futures_2020_202611.db")
    parser.add_argument("--out-dir", required=True, help="Output directory for immutable PIT crypto snapshot")
    parser.add_argument("--active-klines-1h", default="", help="Optional existing active_klines/klines_1h.db for reuse")
    parser.add_argument("--multiyear-funding-db", default="", help="Optional existing funding_mark_fixed20_2021_202611.db for reuse")
    parser.add_argument("--top-n", type=int, default=20)
    parser.add_argument("--lookback-days", type=int, default=30)
    parser.add_argument("--min-active-days", type=int, default=14)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--min-free-gb", type=float, default=10.0)
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(out_dir).free / (1024**3) < args.min_free_gb:
        raise SystemExit("INSUFFICIENT_DISK_SPACE")

    t0 = time.monotonic()
    pit_db = Path(args.pit_db)
    pit_db_sha = _file_sha256(pit_db)
    eng = PitUmUniverseEngine(pit_db)

    # Full weekly Friday schedule from 2021-01-01 through 2026-11-27 (strictly < 2026-12-01)
    d_cur = datetime(2021, 1, 1, tzinfo=timezone.utc)
    d_end = datetime(2026, 11, 30, tzinfo=timezone.utc)
    fridays: list[str] = []
    while d_cur <= d_end:
        fridays.append(d_cur.strftime("%Y-%m-%d"))
        d_cur += timedelta(days=7)

    print(f"[1/6] Computing causal pure-Crypto PIT Top-{args.top_n} schedule across {len(fridays)} Fridays...", flush=True)
    snaps = eng.schedule_pools(
        fridays,
        top_n=args.top_n,
        lookback_days=args.lookback_days,
        min_active_days=args.min_active_days,
        allowed_asset_classes=(AssetClass.CRYPTO_PERPETUAL.value,),
    )
    overlap_stats = compute_pool_turnover_and_overlap(snaps, static_pool=FIXED_20_UNIVERSE)

    # Determine per-symbol required month span: [first_entry - 3 months warmup, last_entry + 1 month exit buffer]
    sym_span: dict[str, tuple[str, str]] = {"BTCUSDT": ("2020-10", CUTOFF_YM)}
    for sp in snaps:
        ym = sp.as_of_utc[:7]
        for sym in sp.symbols:
            lo = _shift_ym(ym, -3)
            hi = _shift_ym(ym, 1)
            if sym not in sym_span:
                sym_span[sym] = (lo, hi)
            else:
                sym_span[sym] = (min(sym_span[sym][0], lo), max(sym_span[sym][1], hi))

    # Clamp each symbol's required months to its actual archive span in pit_db (respecting ticker-reuse split!)
    sym_months_needed: dict[str, list[str]] = {}
    with sqlite3.connect(f"file:{pit_db}?mode=ro", uri=True) as pconn:
        pconn.row_factory = sqlite3.Row
        for sym, (lo, hi) in sorted(sym_span.items()):
            row = pconn.execute(
                "SELECT first_archive_month, last_archive_month, ticker_reuse_split_ts_ms FROM contracts WHERE symbol=?",
                (sym,),
            ).fetchone()
            eff_lo = max(lo, str(row["first_archive_month"] or lo)) if row else lo
            eff_hi = min(hi, str(row["last_archive_month"] or hi)) if row else hi
            if row and row["ticker_reuse_split_ts_ms"] is not None:
                split_ym = datetime.fromtimestamp(int(row["ticker_reuse_split_ts_ms"]) / 1000, tz=timezone.utc).strftime("%Y-%m")
                eff_hi = min(eff_hi, split_ym)
            sym_months_needed[sym] = _ym_range(eff_lo, eff_hi)

    total_sym_months = sum(len(v) for v in sym_months_needed.values())
    print(
        f"  Pure-Crypto PIT Top-{args.top_n} union={len(sym_months_needed)} symbols "
        f"(delisted={overlap_stats['delisted_symbol_count']}), needed_symbol_months={total_sym_months}",
        flush=True,
    )

    k_db_path = out_dir / "pit_crypto_klines_1h.db"
    f_db_path = out_dir / "pit_crypto_funding_mark.db"
    kconn = sqlite3.connect(k_db_path)
    kconn.executescript(KLINES_SCHEMA)
    fconn = sqlite3.connect(f_db_path)
    fconn.executescript(FUNDING_SCHEMA)

    # Persist canonical weekly PIT membership schedule inside k_db
    mem_rows = [
        (
            sp.as_of_ts_ms,
            sp.as_of_utc,
            m.rank,
            m.symbol,
            m.trailing_quote_volume_usdt,
            m.lifecycle_status,
            m.evidence_confidence,
        )
        for sp in snaps
        for m in sp.members
    ]
    kconn.executemany(
        "INSERT OR REPLACE INTO pit_weekly_membership VALUES (?, ?, ?, ?, ?, ?, ?)",
        mem_rows,
    )
    kconn.commit()

    # Step 2: Reuse existing cloud active_klines/klines_1h.db (strictly < 2026-12-01)
    reused_kline_months = 0
    if args.active_klines_1h and Path(args.active_klines_1h).is_file():
        print("[2/6] Reusing existing active_klines/klines_1h.db (strictly < 2026-12-01)...", flush=True)
        ak = sqlite3.connect(f"file:{Path(args.active_klines_1h).resolve()}?mode=ro", uri=True)
        ak_syms = {str(r[1]): int(r[0]) for r in ak.execute("SELECT id, symbol FROM symbols").fetchall()}
        existing_k_ledger = {
            (str(r[0]), str(r[1]))
            for r in kconn.execute("SELECT symbol, ym FROM files_ledger WHERE dataset='klines_1h'").fetchall()
        }
        for sym, months in sorted(sym_months_needed.items()):
            if sym not in ak_syms:
                continue
            sid = ak_syms[sym]
            missing_m = [ym for ym in months if (sym, ym) not in existing_k_ledger]
            if not missing_m:
                continue
            lo_ms = int(datetime.fromisoformat(missing_m[0] + "-01T00:00:00+00:00").timestamp() * 1000)
            hi_ym_next = _shift_ym(missing_m[-1], 1)
            hi_ms = min(HOLDOUT_CUTOFF_MS, int(datetime.fromisoformat(hi_ym_next + "-01T00:00:00+00:00").timestamp() * 1000))
            rows = ak.execute(
                "SELECT ts, open, high, low, close, volume, quote_volume FROM klines "
                "WHERE symbol_id=? AND ts >= ? AND ts < ?",
                (sid, lo_ms, hi_ms),
            ).fetchall()
            if not rows:
                continue
            by_ym: dict[str, list[tuple[Any, ...]]] = {}
            for r in rows:
                ym_k = datetime.fromtimestamp(int(r[0]) / 1000, tz=timezone.utc).strftime("%Y-%m")
                by_ym.setdefault(ym_k, []).append((sym, int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]), float(r[6])))
            for ym in missing_m:
                m_rows = by_ym.get(ym) or []
                # Require near-complete month (>= 650h) to count as reused; otherwise let Vision fill cleanly
                if len(m_rows) >= 650:
                    kconn.executemany("INSERT OR IGNORE INTO klines_1h VALUES (?, ?, ?, ?, ?, ?, ?, ?)", m_rows)
                    kconn.execute(
                        "INSERT OR REPLACE INTO files_ledger VALUES ('klines_1h', ?, ?, 'REUSED_ACTIVE_KLINES', NULL, ?, 'active_klines/klines_1h.db')",
                        (sym, ym, len(m_rows)),
                    )
                    reused_kline_months += 1
            kconn.commit()
        ak.close()
        print(f"  Reused {reused_kline_months} symbol-months from active_klines/klines_1h.db", flush=True)

    # Step 3: Reuse existing multiyear funding + OBSERVED_SETTLEMENT_MARK DB
    reused_funding_rows = 0
    if args.multiyear_funding_db and Path(args.multiyear_funding_db).is_file():
        print("[3/6] Reusing existing cs_mapt_multiyear funding & OBSERVED_SETTLEMENT_MARK...", flush=True)
        mf = sqlite3.connect(f"file:{Path(args.multiyear_funding_db).resolve()}?mode=ro", uri=True)
        for sym in sorted(sym_months_needed):
            f_rows = mf.execute(
                "SELECT symbol, funding_time_ms, funding_rate, mark_price, mark_price_source, rate_source "
                "FROM funding_events WHERE symbol=? AND funding_time_ms < ?",
                (sym, HOLDOUT_CUTOFF_MS),
            ).fetchall()
            if f_rows:
                fconn.executemany("INSERT OR REPLACE INTO funding_events VALUES (?, ?, ?, ?, ?, ?)", f_rows)
                reused_funding_rows += len(f_rows)
                # Mark covered months as reused when >= 60 settlements exist
                ym_cnt: dict[str, int] = {}
                for r in f_rows:
                    ym_k = datetime.fromtimestamp(int(r[1]) / 1000, tz=timezone.utc).strftime("%Y-%m")
                    ym_cnt[ym_k] = ym_cnt.get(ym_k, 0) + 1
                for ym_k, cnt in ym_cnt.items():
                    if cnt >= 60:
                        fconn.execute(
                            "INSERT OR IGNORE INTO files_ledger VALUES ('fundingRate', ?, ?, 'REUSED_MULTIYEAR', NULL, ?, 'cs_mapt_multiyear')",
                            (sym, ym_k, cnt),
                        )
                        fconn.execute(
                            "INSERT OR IGNORE INTO files_ledger VALUES ('mark_1h', ?, ?, 'REUSED_MULTIYEAR', NULL, ?, 'cs_mapt_multiyear')",
                            (sym, ym_k, cnt),
                        )
        fconn.commit()
        mf.close()
        print(f"  Reused {reused_funding_rows} funding events (including OBSERVED_SETTLEMENT_MARK)", flush=True)

    # Step 4: Download ONLY missing 1h klines from Binance Vision
    k_done_set = {
        (str(r[0]), str(r[1]))
        for r in kconn.execute("SELECT symbol, ym FROM files_ledger WHERE dataset='klines_1h'").fetchall()
    }
    k_jobs = [(sym, ym) for sym, months in sym_months_needed.items() for ym in months if (sym, ym) not in k_done_set]
    print(f"[4/6] Downloading {len(k_jobs)} missing 1h OHLCV zips (already satisfied: {len(k_done_set)})...", flush=True)
    k_errors: list[str] = []
    if k_jobs:
        b_rows: list[tuple[Any, ...]] = []
        b_led: list[tuple[Any, ...]] = []
        done = 0
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = {pool.submit(_fetch_1h_kline_zip, s, y): (s, y) for s, y in k_jobs}
            for fut in as_completed(futs):
                s, y = futs[fut]
                try:
                    _, _, sha, rows = fut.result()
                    if sha is None:
                        b_led.append(("klines_1h", s, y, "ARCHIVE_404", None, 0, "binance_vision"))
                    else:
                        b_rows.extend(rows)
                        b_led.append(("klines_1h", s, y, "VERIFIED_DOWNLOAD", sha, len(rows), "binance_vision"))
                except Exception as exc:  # noqa: BLE001
                    k_errors.append(f"{s}:{y}:{type(exc).__name__}")
                done += 1
                if len(b_led) >= 120 or done == len(k_jobs):
                    if b_rows:
                        kconn.executemany("INSERT OR IGNORE INTO klines_1h VALUES (?, ?, ?, ?, ?, ?, ?, ?)", b_rows)
                    if b_led:
                        kconn.executemany("INSERT OR REPLACE INTO files_ledger VALUES (?, ?, ?, ?, ?, ?, ?)", b_led)
                    kconn.commit()
                    b_rows.clear()
                    b_led.clear()
                    if done % 1000 == 0 or done == len(k_jobs):
                        print(f"  1h klines progress: {done}/{len(k_jobs)} (errors={len(k_errors)})", flush=True)

    # Step 5: Download missing fundingRate + markPriceKlines/1h and join strictly causally
    f_done_set = {
        (str(r[0]), str(r[1]))
        for r in fconn.execute("SELECT symbol, ym FROM files_ledger WHERE dataset='fundingRate'").fetchall()
    }
    m_done_set = {
        (str(r[0]), str(r[1]))
        for r in fconn.execute("SELECT symbol, ym FROM files_ledger WHERE dataset='mark_1h'").fetchall()
    }
    f_jobs = [(sym, ym) for sym, months in sym_months_needed.items() for ym in months if (sym, ym) not in f_done_set]
    m_jobs = [(sym, ym) for sym, months in sym_months_needed.items() for ym in months if (sym, ym) not in m_done_set]
    print(f"[5/6] Downloading {len(f_jobs)} funding zips & {len(m_jobs)} 1h mark zips...", flush=True)
    f_errors: list[str] = []
    m_errors: list[str] = []

    if f_jobs:
        b_rows = []
        b_led = []
        done = 0
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = {pool.submit(_fetch_funding_zip, s, y): (s, y) for s, y in f_jobs}
            for fut in as_completed(futs):
                s, y = futs[fut]
                try:
                    _, _, sha, rows = fut.result()
                    if sha is None:
                        b_led.append(("fundingRate", s, y, "ARCHIVE_404", None, 0, "binance_vision"))
                    else:
                        b_rows.extend(rows)
                        b_led.append(("fundingRate", s, y, "VERIFIED_DOWNLOAD", sha, len(rows), "binance_vision"))
                except Exception as exc:  # noqa: BLE001
                    f_errors.append(f"{s}:{y}:{type(exc).__name__}")
                done += 1
                if len(b_led) >= 150 or done == len(f_jobs):
                    if b_rows:
                        # INSERT OR IGNORE preserves OBSERVED_SETTLEMENT_MARK rows reused from cs_mapt_multiyear!
                        fconn.executemany("INSERT OR IGNORE INTO funding_events VALUES (?, ?, ?, ?, ?, ?)", b_rows)
                    if b_led:
                        fconn.executemany("INSERT OR REPLACE INTO files_ledger VALUES (?, ?, ?, ?, ?, ?, ?)", b_led)
                    fconn.commit()
                    b_rows.clear()
                    b_led.clear()
                    if done % 1500 == 0 or done == len(f_jobs):
                        print(f"  funding progress: {done}/{len(f_jobs)} (errors={len(f_errors)})", flush=True)

    if m_jobs:
        b_rows = []
        b_led = []
        done = 0
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = {pool.submit(_fetch_mark_1h_zip, s, y): (s, y) for s, y in m_jobs}
            for fut in as_completed(futs):
                s, y = futs[fut]
                try:
                    _, _, sha, rows = fut.result()
                    if sha is None:
                        b_led.append(("mark_1h", s, y, "ARCHIVE_404", None, 0, "binance_vision"))
                    else:
                        b_rows.extend(rows)
                        b_led.append(("mark_1h", s, y, "VERIFIED_DOWNLOAD", sha, len(rows), "binance_vision"))
                except Exception as exc:  # noqa: BLE001
                    m_errors.append(f"{s}:{y}:{type(exc).__name__}")
                done += 1
                if len(b_led) >= 150 or done == len(m_jobs):
                    if b_rows:
                        fconn.executemany("INSERT OR IGNORE INTO mark_1h_cache VALUES (?, ?, ?)", b_rows)
                    if b_led:
                        fconn.executemany("INSERT OR REPLACE INTO files_ledger VALUES (?, ?, ?, ?, ?, ?, ?)", b_led)
                    fconn.commit()
                    b_rows.clear()
                    b_led.clear()
                    if done % 1500 == 0 or done == len(m_jobs):
                        print(f"  mark_1h progress: {done}/{len(m_jobs)} (errors={len(m_errors)})", flush=True)

    # Strictly causal mark join: for UNRESOLVED funding events, look up mark_1h_cache.close at (funding_time_ms - 1h)
    print("[6/6] Applying strictly causal mark_1h close(T - 1h) proxy join & finalizing manifest...", flush=True)
    fconn.execute(
        """
        UPDATE funding_events
        SET
            mark_price = (
                SELECT m.close FROM mark_1h_cache m
                WHERE m.symbol = funding_events.symbol
                  AND m.ts = ((funding_events.funding_time_ms / 3600000) * 3600000 - 3600000)
            ),
            mark_price_source = 'MARK_KLINE_1H_CAUSAL_PROXY'
        WHERE mark_price_source = 'UNRESOLVED'
          AND EXISTS (
                SELECT 1 FROM mark_1h_cache m
                WHERE m.symbol = funding_events.symbol
                  AND m.ts = ((funding_events.funding_time_ms / 3600000) * 3600000 - 3600000)
          )
        """
    )
    # Drop raw mark_1h_cache after join to keep DB lean & clean
    fconn.execute("DROP TABLE IF EXISTS mark_1h_cache")
    fconn.commit()

    # Hard Holdout assertions
    k_max = int(kconn.execute("SELECT COALESCE(MAX(ts), 0) FROM klines_1h").fetchone()[0])
    f_max = int(fconn.execute("SELECT COALESCE(MAX(funding_time_ms), 0) FROM funding_events").fetchone()[0])
    assert k_max < HOLDOUT_CUTOFF_MS, f"KLINES HOLDOUT LEAK: {k_max}"
    assert f_max < HOLDOUT_CUTOFF_MS, f"FUNDING HOLDOUT LEAK: {f_max}"

    k_rows_total = int(kconn.execute("SELECT COUNT(*) FROM klines_1h").fetchone()[0])
    k_syms_total = int(kconn.execute("SELECT COUNT(DISTINCT symbol) FROM klines_1h").fetchone()[0])
    f_rows_total = int(fconn.execute("SELECT COUNT(*) FROM funding_events").fetchone()[0])
    f_syms_total = int(fconn.execute("SELECT COUNT(DISTINCT symbol) FROM funding_events").fetchone()[0])
    msrc_counts = {
        str(r[0]): int(r[1])
        for r in fconn.execute("SELECT mark_price_source, COUNT(*) FROM funding_events GROUP BY mark_price_source").fetchall()
    }
    k_led_counts = {
        str(r[0]): int(r[1])
        for r in kconn.execute("SELECT status, COUNT(*) FROM files_ledger GROUP BY status").fetchall()
    }
    f_led_counts = {
        f"{r[0]}:{r[1]}": int(r[2])
        for r in fconn.execute("SELECT dataset, status, COUNT(*) FROM files_ledger GROUP BY dataset, status").fetchall()
    }

    for c in (kconn, fconn):
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.execute("PRAGMA journal_mode = DELETE")
        c.execute("VACUUM")
        c.close()

    k_sha = _file_sha256(k_db_path)
    f_sha = _file_sha256(f_db_path)
    elapsed_s = round(time.monotonic() - t0, 2)
    manifest = {
        "schema_version": "sigforge_pit_crypto_snapshot/1",
        "built_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_seconds": elapsed_s,
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "holdout_isolated": True,
        "evidence_confidence": "ARCHIVE_EVIDENCE_RECONSTRUCTED",
        "pit_universe_db": {
            "path": str(pit_db),
            "sha256": pit_db_sha,
            "rule_fingerprint_sha256": snaps[0].rule_fingerprint_sha256 if snaps else None,
            "allowed_asset_classes": [AssetClass.CRYPTO_PERPETUAL.value],
            "rebalance_fridays": len(fridays),
            "overlap_vs_fixed20": overlap_stats,
        },
        "databases": {
            "klines_1h": {
                "filename": k_db_path.name,
                "size_bytes": k_db_path.stat().st_size,
                "sha256": k_sha,
                "rows": k_rows_total,
                "distinct_symbols": k_syms_total,
                "max_ts_utc": datetime.fromtimestamp(k_max / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if k_max else None,
                "ledger_status_counts": k_led_counts,
                "download_errors": len(k_errors),
                "download_errors_sample": k_errors[:15],
            },
            "funding_mark": {
                "filename": f_db_path.name,
                "size_bytes": f_db_path.stat().st_size,
                "sha256": f_sha,
                "rows": f_rows_total,
                "distinct_symbols": f_syms_total,
                "max_ts_utc": datetime.fromtimestamp(f_max / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if f_max else None,
                "mark_price_source_counts": msrc_counts,
                "ledger_status_counts": f_led_counts,
                "funding_errors": len(f_errors),
                "mark_errors": len(m_errors),
            },
        },
        "honest_limitations": [
            "Pre-2026-12 funding mark prices outside cs_mapt_recovery use strictly causal markPriceKlines_1h.close(T-1h) explicitly labeled MARK_KLINE_1H_CAUSAL_PROXY (NOT claimed as observed settlement mark).",
            "Free public archive lacks historical daily tickSize/stepSize/minNotional rule change dates, leverage bracket changes, and intra-day halt logs (L3 remains blocked).",
            "Delisted contract exit costs are modeled with explicit candidate stress assumptions (not observed liquidation fills).",
        ],
    }
    m_path = out_dir / "pit_crypto_snapshot_manifest.json"
    m_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    m_sha = _file_sha256(m_path)
    print(
        f"DONE in {elapsed_s}s: klines={k_db_path.stat().st_size/1e6:.2f}MB ({k_rows_total} rows, {k_syms_total} syms) | "
        f"funding={f_db_path.stat().st_size/1e6:.2f}MB ({f_rows_total} rows, {f_syms_total} syms) | manifest_sha={m_sha[:16]}...",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
