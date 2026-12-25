#!/usr/bin/env python3
"""Lightweight Binance Data Vision kline synchronizer for ACTIVE crypto USDT-M perpetuals.

Features:
- Strictly active crypto USDT-M perpetuals only (status == "TRADING", contractType == "PERPETUAL",
  underlyingType == "COIN", quoteAsset == "USDT"). Excludes delisted, SETTLING, TradFi, and index contracts.
- Transparent, reproducible ranking by live 24h USDT quote volume (saved to universe_snapshot.json),
  plus incremental universe modes (``existing`` / ``frozen`` / ``refresh``) to prevent unplanned symbol drift.
- Supports 1m, 15m, 1h, 4h, 1d directly from Binance Data Vision (monthly + daily archives, no API key).
- Defaults to each coin's real exchangeInfo onboardDate (since listing).
- SHA-256 checksum verification via repo helper (sigforge.layer1_data.sources.binance_vision.verified_zip).
- Ultra-compact SQLite storage: one DB per interval, integer symbol_id, PRIMARY KEY (symbol_id, ts) WITHOUT ROWID.
- Fully resumable (skips already stored periods across main + holdout DBs), records missing archives to avoid
  hammering confirmed old 404s while automatically retrying recent late archives (<7d), and enforces a free-disk
  safety brake (--min-free-gb).
- Overlap protection via non-blocking flock and optional active-backtest deferral so sync never contends
  with heavy research runs on 2C4G hosts.
- Governance Holdout isolation: when ``--holdout-cutoff`` and ``--holdout-dir`` are configured, newly fetched
  periods at/after the cutoff (e.g. ``2026-12-01``) are stored in the isolated holdout directory while preserving
  existing main DB files without rewriting multi-gigabyte historical archives.

Note on research methodology: excluding delisted contracts avoids studying dead pairs, but introduces
survivorship bias into historical backtest PnL. Treat results accordingly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from sigforge.layer1_data.sources.binance_vision import FileMissing, verified_zip
from sigforge.layer1_data.sources.vision_download import PERP, http_get, months, open_db
from sigforge.layer1_data.sources.vision_minute_klines import days_between, parse_klines_1m

FAPI_BASE = "https://fapi.binance.com"
VISION_MONTHLY_BASE = "https://data.binance.vision/data/futures/um/monthly/klines"
VISION_DAILY_BASE = "https://data.binance.vision/data/futures/um/daily/klines"

INTERVAL_MS: dict[str, int] = {
    "1m": 60_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
}

# Conservative SQLite byte/row estimates (normalized symbol_id + WITHOUT ROWID) for --dry-run planning.
EST_BYTES_PER_ROW = 56
SCHEMA_TEMPLATE = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 15000;
CREATE TABLE IF NOT EXISTS symbols (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS klines (
    symbol_id INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    quote_volume REAL NOT NULL,
    PRIMARY KEY (symbol_id, ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS files (
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    sha256 TEXT,
    rows INTEGER NOT NULL,
    stored INTEGER NOT NULL,
    malformed INTEGER NOT NULL,
    PRIMARY KEY (symbol, period)
);
CREATE TABLE IF NOT EXISTS missing_archives (
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    last_checked_utc TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 1,
    reason TEXT NOT NULL,
    PRIMARY KEY (symbol, period)
);
"""


def _get_json(url: str) -> Any:
    status, body = http_get(url)
    if status != 200:
        raise RuntimeError(f"HTTP {status} fetching {url}")
    return json.loads(body.decode("utf-8"))


def _well_formed_interval(row: tuple, interval_ms: int) -> bool:
    _, stamp, open_, high, low, close, volume, quote = row[:8]
    if stamp % interval_ms != 0:
        return False
    if not all(math.isfinite(v) for v in (open_, high, low, close, volume, quote)):
        return False
    if min(open_, high, low, close) <= 0 or volume < 0 or quote < 0:
        return False
    return low <= min(open_, close) and max(open_, close) <= high


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


@contextmanager
def _exclusive_lock(lock_path: Path) -> Iterator[bool]:
    """Non-blocking cross-process lock to prevent overlapping sync executions."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = lock_path.open("a+", encoding="utf-8")
    acquired = False
    try:
        if os.name == "posix":
            import fcntl

            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except BlockingIOError:
                acquired = False
        else:
            acquired = True
        if acquired:
            fh.seek(0)
            fh.truncate()
            fh.write(json.dumps({"pid": os.getpid(), "started_utc": datetime.now(timezone.utc).isoformat()}) + "\n")
            fh.flush()
        yield acquired
    finally:
        if acquired and os.name == "posix":
            import fcntl

            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def _active_research_run(research_data_dir: Path | None) -> dict[str, Any] | None:
    """Return active research run metadata if a heavy backtest is running, else None."""
    if research_data_dir is None:
        return None
    try:
        from sigforge.application import research_runs as runs

        return runs.active(research_data_dir)
    except Exception:  # noqa: BLE001
        return None


def _period_is_holdout(period: str, holdout_cutoff: date | None) -> bool:
    if holdout_cutoff is None:
        return False
    if len(period) == 7:
        return period >= f"{holdout_cutoff.year:04d}-{holdout_cutoff.month:02d}"
    return period >= holdout_cutoff.isoformat()


def _period_end_date(period: str) -> date:
    if len(period) == 7:
        y, m = int(period[:4]), int(period[5:7])
        nxt = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        return nxt - timedelta(days=1)
    return date.fromisoformat(period)


def _should_skip_missing(
    period: str,
    missing_meta: tuple[str, int] | None,
    *,
    yesterday: date,
    recheck_missing_days: int,
) -> bool:
    if missing_meta is None:
        return False
    _, attempts = missing_meta
    # Always re-check recent periods (late archive publication window).
    age_days = (yesterday - _period_end_date(period)).days
    if age_days <= recheck_missing_days:
        return False
    return attempts >= 2


def select_active_universe(
    *,
    top_n: int,
    explicit_symbols: list[str] | None,
) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, dict[str, Any]]]:
    """Fetch live Binance exchangeInfo + 24h tickers and return active crypto USDT-M perpetuals."""
    info = _get_json(f"{FAPI_BASE}/fapi/v1/exchangeInfo")
    tickers = _get_json(f"{FAPI_BASE}/fapi/v1/ticker/24hr")

    vol_map: dict[str, float] = {}
    if isinstance(tickers, list):
        for t in tickers:
            sym = t.get("symbol")
            if isinstance(sym, str):
                try:
                    vol_map[sym] = float(t.get("quoteVolume") or 0.0)
                except (TypeError, ValueError):
                    vol_map[sym] = 0.0

    stats = {
        "total_exchange_info": 0,
        "excluded_non_usdt_or_pattern": 0,
        "excluded_non_trading": 0,
        "excluded_non_perpetual_or_non_coin": 0,
        "eligible_active_crypto_perp": 0,
    }
    eligible: list[dict[str, Any]] = []
    for entry in info.get("symbols") or []:
        if not isinstance(entry, dict):
            continue
        stats["total_exchange_info"] += 1
        sym = str(entry.get("symbol") or "")
        if entry.get("quoteAsset") != "USDT" or not PERP.match(sym):
            stats["excluded_non_usdt_or_pattern"] += 1
            continue
        if entry.get("status") != "TRADING":
            stats["excluded_non_trading"] += 1
            continue
        if entry.get("contractType") != "PERPETUAL" or entry.get("underlyingType") != "COIN":
            stats["excluded_non_perpetual_or_non_coin"] += 1
            continue
        onboard_ms = entry.get("onboardDate")
        if not isinstance(onboard_ms, (int, float)) or onboard_ms <= 0:
            continue
        onboard_day = datetime.fromtimestamp(float(onboard_ms) / 1000.0, tz=timezone.utc).date()
        stats["eligible_active_crypto_perp"] += 1
        eligible.append(
            {
                "symbol": sym,
                "onboard_date": onboard_day.isoformat(),
                "quote_volume_24h_usdt": round(vol_map.get(sym, 0.0), 2),
                "status": "TRADING",
            }
        )

    eligible.sort(key=lambda r: (-r["quote_volume_24h_usdt"], r["symbol"]))
    eligible_by_sym = {r["symbol"]: r for r in eligible}

    if explicit_symbols:
        wanted = {s.strip().upper() for s in explicit_symbols if s.strip()}
        missing = sorted(wanted - set(eligible_by_sym))
        if missing:
            print(
                f"[WARN] Excluded (not currently TRADING crypto USDT-M perpetual): {', '.join(missing)}",
                flush=True,
            )
        selected = [eligible_by_sym[s] for s in sorted(wanted) if s in eligible_by_sym]
        selected.sort(key=lambda r: (-r["quote_volume_24h_usdt"], r["symbol"]))
    elif top_n > 0:
        selected = eligible[:top_n]
    else:
        selected = eligible

    for rank, item in enumerate(selected, start=1):
        item["rank_24h_volume"] = rank
    return selected, stats, eligible_by_sym


def _existing_db_symbols(db_path: Path) -> list[str]:
    if not db_path.is_file():
        return []
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        return [str(r[0]) for r in conn.execute("SELECT symbol FROM symbols ORDER BY symbol").fetchall()]
    finally:
        conn.close()


def _estimate_gb(symbols: list[dict[str, Any]], interval: str, start_override: date | None, yesterday: date) -> float:
    interval_sec = INTERVAL_MS[interval] / 1000.0
    total_rows = 0.0
    for item in symbols:
        onboard = date.fromisoformat(item["onboard_date"])
        begin = max(onboard, start_override) if start_override else onboard
        if begin > yesterday:
            continue
        days = (yesterday - begin).days + 1
        total_rows += days * (86400.0 / interval_sec)
    return (total_rows * EST_BYTES_PER_ROW) / (1024 ** 3)


def _symbol_id(conn: sqlite3.Connection, cache: dict[str, int], symbol: str) -> int:
    sid = cache.get(symbol)
    if sid is not None:
        return sid
    conn.execute("INSERT OR IGNORE INTO symbols (symbol) VALUES (?)", (symbol,))
    row = conn.execute("SELECT id FROM symbols WHERE symbol = ?", (symbol,)).fetchone()
    sid = int(row[0])
    cache[symbol] = sid
    return sid


def _monthly_url(symbol: str, interval: str, ym: str) -> str:
    return f"{VISION_MONTHLY_BASE}/{symbol}/{interval}/{symbol}-{interval}-{ym}.zip"


def _daily_url(symbol: str, interval: str, day: date) -> str:
    return f"{VISION_DAILY_BASE}/{symbol}/{interval}/{symbol}-{interval}-{day.isoformat()}.zip"


def _fetch_and_parse(
    url: str,
    symbol: str,
    interval_ms: int,
    *,
    retry_attempts: int = 3,
) -> tuple[str, str | None, int, list[tuple], int, str | None]:
    last_err: str | None = None
    for attempt in range(max(1, retry_attempts)):
        try:
            zip_bytes = verified_zip(http_get, url)
            sha256 = hashlib.sha256(zip_bytes).hexdigest()
            raw_rows = parse_klines_1m(zip_bytes, symbol, include_taker_buy=False)
            good = [r for r in raw_rows if _well_formed_interval(r, interval_ms)]
            malformed = len(raw_rows) - len(good)
            return url, sha256, len(raw_rows), good, malformed, None
        except FileMissing:
            return url, None, 0, [], 0, "MISSING"
        except Exception as exc:  # noqa: BLE001
            last_err = f"{type(exc).__name__}: {exc}"[:240]
            if attempt + 1 < retry_attempts:
                time.sleep(min(15.0, 2.0 * (2 ** attempt)))
    return url, None, 0, [], 0, last_err or "UNKNOWN_ERROR"


def _record_missing(conn: sqlite3.Connection, symbol: str, period: str, reason: str, now_iso: str) -> None:
    conn.execute(
        "INSERT INTO missing_archives (symbol, period, last_checked_utc, attempts, reason) "
        "VALUES (?, ?, ?, 1, ?) "
        "ON CONFLICT(symbol, period) DO UPDATE SET "
        "last_checked_utc = excluded.last_checked_utc, "
        "attempts = missing_archives.attempts + 1, "
        "reason = excluded.reason",
        (symbol, period, now_iso, reason),
    )


def _sync_interval(
    *,
    out_dir: Path,
    holdout_dir: Path | None,
    holdout_cutoff: date | None,
    interval: str,
    symbols: list[dict[str, Any]],
    start_override: date | None,
    workers: int,
    min_free_gb: float,
    yesterday: date,
    recheck_missing_days: int = 7,
    research_data_dir: Path | None = None,
) -> dict[str, Any]:
    interval_ms = INTERVAL_MS[interval]
    main_db_path = out_dir / f"klines_{interval}.db"
    main_conn = open_db(main_db_path, SCHEMA_TEMPLATE)
    main_sym_cache: dict[str, int] = {
        str(r[1]): int(r[0]) for r in main_conn.execute("SELECT id, symbol FROM symbols").fetchall()
    }
    stored_periods: set[tuple[str, str]] = {
        (str(r[0]), str(r[1]))
        for r in main_conn.execute("SELECT symbol, period FROM files WHERE sha256 IS NOT NULL").fetchall()
    }
    missing_ledger: dict[tuple[str, str], tuple[str, int]] = {
        (str(r[0]), str(r[1])): (str(r[2]), int(r[3]))
        for r in main_conn.execute("SELECT symbol, period, last_checked_utc, attempts FROM missing_archives").fetchall()
    }

    holdout_conn: sqlite3.Connection | None = None
    holdout_db_path: Path | None = None
    holdout_sym_cache: dict[str, int] = {}
    if holdout_dir is not None and holdout_cutoff is not None:
        holdout_dir.mkdir(parents=True, exist_ok=True)
        holdout_db_path = holdout_dir / f"klines_{interval}.db"
        holdout_conn = open_db(holdout_db_path, SCHEMA_TEMPLATE)
        holdout_sym_cache = {
            str(r[1]): int(r[0]) for r in holdout_conn.execute("SELECT id, symbol FROM symbols").fetchall()
        }
        stored_periods.update(
            (str(r[0]), str(r[1]))
            for r in holdout_conn.execute("SELECT symbol, period FROM files WHERE sha256 IS NOT NULL").fetchall()
        )
        for r in holdout_conn.execute("SELECT symbol, period, last_checked_utc, attempts FROM missing_archives").fetchall():
            missing_ledger[(str(r[0]), str(r[1]))] = (str(r[2]), int(r[3]))

    def _target_for(period: str) -> tuple[sqlite3.Connection, dict[str, int], bool]:
        if holdout_conn is not None and _period_is_holdout(period, holdout_cutoff):
            return holdout_conn, holdout_sym_cache, True
        return main_conn, main_sym_cache, False

    current_month_start = date(yesterday.year, yesterday.month, 1)
    prev_month_end = current_month_start - timedelta(days=1)
    prev_month_ym = f"{prev_month_end.year:04d}-{prev_month_end.month:02d}"
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    summary: dict[str, Any] = {
        "interval": interval,
        "db_path": str(main_db_path),
        "holdout_db_path": str(holdout_db_path) if holdout_db_path else None,
        "holdout_cutoff_utc": holdout_cutoff.isoformat() if holdout_cutoff else None,
        "symbols": len(symbols),
        "files_fetched": 0,
        "files_fetched_holdout": 0,
        "files_skipped": 0,
        "files_skipped_known_missing": 0,
        "files_missing": 0,
        "files_error": 0,
        "rows_stored": 0,
        "rows_stored_holdout": 0,
        "rows_malformed": 0,
        "stopped_low_disk": False,
        "deferred_active_backtest": False,
        "errors": [],
    }

    for idx, item in enumerate(symbols, start=1):
        free_gb = shutil.disk_usage(out_dir).free / (1024 ** 3)
        if free_gb < min_free_gb:
            print(
                f"[STOP] Free disk {free_gb:.2f} GB < --min-free-gb {min_free_gb:.2f} GB. "
                f"Progress saved cleanly at {interval} {idx}/{len(symbols)} ({item['symbol']}).",
                flush=True,
            )
            summary["stopped_low_disk"] = True
            break

        if idx % 10 == 1 and _active_research_run(research_data_dir) is not None:
            print(
                f"[DEFER] Active heavy backtest detected at {interval} {idx}/{len(symbols)}; pausing sync cleanly.",
                flush=True,
            )
            summary["deferred_active_backtest"] = True
            break

        sym = item["symbol"]
        onboard = date.fromisoformat(item["onboard_date"])
        begin = max(onboard, start_override) if start_override else onboard
        if begin > yesterday:
            continue

        monthly_jobs: list[tuple[str, str]] = []
        if begin < current_month_start:
            last_full = prev_month_end
            for ym in months(begin.isoformat(), last_full.isoformat()):
                if (sym, ym) in stored_periods:
                    summary["files_skipped"] += 1
                    continue
                if _should_skip_missing(
                    ym, missing_ledger.get((sym, ym)), yesterday=yesterday, recheck_missing_days=recheck_missing_days
                ):
                    summary["files_skipped_known_missing"] += 1
                    continue
                monthly_jobs.append((ym, _monthly_url(sym, interval, ym)))

        missing_months: list[str] = []
        if monthly_jobs:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(_fetch_and_parse, url, sym, interval_ms): ym for ym, url in monthly_jobs}
                for fut in as_completed(futs):
                    ym = futs[fut]
                    _, sha, n_rows, good, malformed, err = fut.result()
                    t_conn, t_cache, is_ho = _target_for(ym)
                    if err == "MISSING":
                        summary["files_missing"] += 1
                        _record_missing(t_conn, sym, ym, "VISION_404", now_iso)
                        t_conn.commit()
                        if ym == prev_month_ym:
                            missing_months.append(ym)
                        continue
                    if err:
                        summary["files_error"] += 1
                        summary["errors"].append(f"{sym}:{ym}:{err}")
                        print(f"[ERR] {interval} {sym} {ym}: {err}", flush=True)
                        continue
                    sid = _symbol_id(t_conn, t_cache, sym)
                    t_conn.executemany(
                        "INSERT OR IGNORE INTO klines "
                        "(symbol_id, ts, open, high, low, close, volume, quote_volume) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [(sid, r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in good],
                    )
                    t_conn.execute(
                        "INSERT OR REPLACE INTO files (symbol, period, sha256, rows, stored, malformed) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (sym, ym, sha, n_rows, len(good), malformed),
                    )
                    t_conn.execute("DELETE FROM missing_archives WHERE symbol = ? AND period = ?", (sym, ym))
                    t_conn.commit()
                    stored_periods.add((sym, ym))
                    summary["files_fetched"] += 1
                    summary["rows_stored"] += len(good)
                    summary["rows_malformed"] += malformed
                    if is_ho:
                        summary["files_fetched_holdout"] += 1
                        summary["rows_stored_holdout"] += len(good)

        daily_dates: list[date] = []
        cur_start = max(begin, current_month_start)
        if cur_start <= yesterday:
            daily_dates.extend(days_between(cur_start, yesterday))
        for ym in missing_months:
            y, m = int(ym[:4]), int(ym[5:7])
            d0 = max(begin, date(y, m, 1))
            d1 = min(yesterday, prev_month_end)
            if d0 <= d1:
                daily_dates.extend(days_between(d0, d1))

        daily_jobs: list[tuple[str, str]] = []
        for d in daily_dates:
            ds = d.isoformat()
            if (sym, ds) in stored_periods:
                summary["files_skipped"] += 1
                continue
            if _should_skip_missing(
                ds, missing_ledger.get((sym, ds)), yesterday=yesterday, recheck_missing_days=recheck_missing_days
            ):
                summary["files_skipped_known_missing"] += 1
                continue
            daily_jobs.append((ds, _daily_url(sym, interval, d)))

        if daily_jobs:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(_fetch_and_parse, url, sym, interval_ms): day for day, url in daily_jobs}
                for fut in as_completed(futs):
                    day_str = futs[fut]
                    _, sha, n_rows, good, malformed, err = fut.result()
                    t_conn, t_cache, is_ho = _target_for(day_str)
                    if err == "MISSING":
                        summary["files_missing"] += 1
                        _record_missing(t_conn, sym, day_str, "VISION_404", now_iso)
                        t_conn.commit()
                        continue
                    if err:
                        summary["files_error"] += 1
                        summary["errors"].append(f"{sym}:{day_str}:{err}")
                        print(f"[ERR] {interval} {sym} {day_str}: {err}", flush=True)
                        continue
                    sid = _symbol_id(t_conn, t_cache, sym)
                    t_conn.executemany(
                        "INSERT OR IGNORE INTO klines "
                        "(symbol_id, ts, open, high, low, close, volume, quote_volume) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [(sid, r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in good],
                    )
                    t_conn.execute(
                        "INSERT OR REPLACE INTO files (symbol, period, sha256, rows, stored, malformed) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (sym, day_str, sha, n_rows, len(good), malformed),
                    )
                    t_conn.execute("DELETE FROM missing_archives WHERE symbol = ? AND period = ?", (sym, day_str))
                    t_conn.commit()
                    stored_periods.add((sym, day_str))
                    summary["files_fetched"] += 1
                    summary["rows_stored"] += len(good)
                    summary["rows_malformed"] += malformed
                    if is_ho:
                        summary["files_fetched_holdout"] += 1
                        summary["rows_stored_holdout"] += len(good)

        if idx % 20 == 0 or idx == len(symbols):
            db_mb = main_db_path.stat().st_size / (1024 ** 2) if main_db_path.exists() else 0.0
            ho_mb = holdout_db_path.stat().st_size / (1024 ** 2) if (holdout_db_path and holdout_db_path.exists()) else 0.0
            print(
                f"[{interval}] {idx}/{len(symbols)} {sym} done | "
                f"fetched={summary['files_fetched']} rows={summary['rows_stored']:,} | "
                f"main={db_mb:.1f} MB holdout={ho_mb:.1f} MB | "
                f"free={shutil.disk_usage(out_dir).free / (1024 ** 3):.1f} GB",
                flush=True,
            )

    main_conn.close()
    if holdout_conn is not None:
        holdout_conn.close()
    summary["db_size_mb"] = round(main_db_path.stat().st_size / (1024 ** 2), 2) if main_db_path.exists() else 0.0
    summary["holdout_db_size_mb"] = (
        round(holdout_db_path.stat().st_size / (1024 ** 2), 2)
        if (holdout_db_path and holdout_db_path.exists())
        else 0.0
    )
    summary["errors"] = summary["errors"][:50]
    return summary


def _write_holdout_manifest(holdout_dir: Path, holdout_cutoff: date, reports: list[dict[str, Any]]) -> None:
    manifest = {
        "schema_version": "sigforge_active_klines_holdout_manifest/1",
        "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "holdout_isolated": True,
        "holdout_cutoff_utc": f"{holdout_cutoff.isoformat()}T00:00:00Z",
        "exploratory_tuning_forbidden": True,
        "governance_note": (
            "Periods >= holdout_cutoff_utc synced after holdout isolation are stored strictly in this "
            "isolated directory and MUST NOT be auto-loaded into exploratory parameter-tuning samples. "
            "Historical periods 2026-12-01..2026-12-22 pre-existing in main active_klines/*.db remain "
            "immutable to avoid rewriting 12.2 GiB SQLite stores; research loaders must always enforce "
            "ts < 2026-12-01T00:00:00Z."
        ),
        "intervals": [
            {
                "interval": r["interval"],
                "holdout_db_path": r.get("holdout_db_path"),
                "holdout_db_size_mb": r.get("holdout_db_size_mb", 0.0),
                "files_fetched_holdout": r.get("files_fetched_holdout", 0),
                "rows_stored_holdout": r.get("rows_stored_holdout", 0),
            }
            for r in reports
        ],
    }
    holdout_dir.mkdir(parents=True, exist_ok=True)
    (holdout_dir / "holdout_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", default="data/research/active_klines")
    parser.add_argument("--top-n", type=int, default=100, help="Top N active crypto USDT-M perpetuals by 24h volume (0 = all)")
    parser.add_argument("--symbols", default="", help="Optional comma-separated symbol list (active only)")
    parser.add_argument("--intervals", nargs="+", choices=list(INTERVAL_MS), default=["15m", "1h", "4h", "1d"])
    parser.add_argument("--start", default=None, help="Optional YYYY-MM-DD floor (omit = from each coin's onboardDate)")
    parser.add_argument("--1m-start", dest="start_1m", default=None, help="Optional YYYY-MM-DD floor specifically for 1m")
    parser.add_argument("--1m-top", dest="top_1m", type=int, default=0, help="Optional cap on number of symbols for 1m (0 = same as selected)")
    parser.add_argument("--workers", type=int, default=None, help="Parallel downloads per symbol (default: 1 in --incremental, 2 otherwise)")
    parser.add_argument("--min-free-gb", type=float, default=10.0, help="Safety brake: stop if free disk falls below this GB")
    parser.add_argument(
        "--universe-mode",
        choices=("existing", "frozen", "refresh"),
        default=None,
        help="existing: update only symbols already in each DB; frozen: reuse universe_snapshot.json; refresh: live top-N",
    )
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Low-resource daily incremental mode (defaults: --universe-mode existing, --workers 1, lock + backtest deferral)",
    )
    parser.add_argument(
        "--holdout-cutoff",
        default=None,
        help="Optional ISO date (e.g. 2026-12-01); newly fetched periods >= cutoff route into --holdout-dir",
    )
    parser.add_argument(
        "--holdout-dir",
        default=None,
        help="Isolated directory for forward periods >= --holdout-cutoff (default: <out-dir>_holdout when cutoff is set)",
    )
    parser.add_argument(
        "--research-data-dir",
        default=None,
        help="Formal SigForge --data-dir to check for active heavy backtest runs (defer sync if busy)",
    )
    parser.add_argument(
        "--recheck-missing-days",
        type=int,
        default=7,
        help="Re-attempt 404 archives younger than this many days (late archive tolerance); older confirmed 404s are skipped",
    )
    parser.add_argument("--dry-run", action="store_true", help="List selected universe and disk estimates only")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    universe_mode = args.universe_mode or ("existing" if args.incremental else "refresh")
    workers = args.workers if args.workers is not None else (1 if args.incremental else 2)
    holdout_cutoff = _parse_iso_date(args.holdout_cutoff)
    holdout_dir = (
        Path(args.holdout_dir)
        if args.holdout_dir
        else (out_dir.parent / f"{out_dir.name}_holdout" if holdout_cutoff else None)
    )
    research_data_dir = Path(args.research_data_dir) if args.research_data_dir else None

    explicit = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    start_floor = _parse_iso_date(args.start)
    start_1m = _parse_iso_date(args.start_1m) or start_floor
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)

    with _exclusive_lock(out_dir / ".sync_active_klines.lock") as locked:
        if not locked:
            print("[SKIP] Another sync_active_klines process holds the lock; exiting cleanly.", flush=True)
            return 0

        active_run = _active_research_run(research_data_dir)
        if active_run is not None and not args.dry_run:
            print(
                f"[DEFER] Heavy research run active ({active_run.get('record_id')}); skipping sync to protect 2C4G host.",
                flush=True,
            )
            return 0

        selected, stats, eligible_by_sym = select_active_universe(top_n=args.top_n, explicit_symbols=explicit)
        snapshot_path = out_dir / "universe_snapshot.json"
        existing_snapshot: dict[str, Any] | None = None
        if snapshot_path.is_file():
            try:
                existing_snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                existing_snapshot = None

        if universe_mode == "frozen" and existing_snapshot and isinstance(existing_snapshot.get("symbols"), list):
            frozen_syms: list[dict[str, Any]] = []
            for entry in existing_snapshot["symbols"]:
                sym = str(entry.get("symbol") or "")
                if sym in eligible_by_sym:
                    frozen_syms.append(eligible_by_sym[sym])
            if frozen_syms:
                selected = frozen_syms

        if universe_mode == "refresh" or not snapshot_path.is_file():
            snapshot = {
                "selected_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "rule": (
                    "active crypto USDT-M perpetuals (status=TRADING, contractType=PERPETUAL, underlyingType=COIN, quoteAsset=USDT), "
                    + (f"explicit symbols ({len(selected)})" if explicit else (f"top {args.top_n} by 24h quoteVolume" if args.top_n > 0 else "all eligible"))
                ),
                "excludes_delisted": True,
                "survivorship_bias_note": "Delisted contracts excluded by owner request; historical backtests carry survivorship bias.",
                "filter_stats": stats,
                "yesterday_utc": yesterday.isoformat(),
                "symbols": selected,
            }
            snapshot_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        print(
            f"Sync mode={universe_mode} incremental={args.incremental} workers={workers} "
            f"yesterday_utc={yesterday.isoformat()} holdout_cutoff={holdout_cutoff or 'NONE'} "
            f"(eligible_active={stats['eligible_active_crypto_perp']})",
            flush=True,
        )

        if args.dry_run:
            est_total = 0.0
            for iv in args.intervals:
                iv_syms = selected[: args.top_1m] if (iv == "1m" and args.top_1m > 0) else selected
                if universe_mode == "existing":
                    db_syms = _existing_db_symbols(out_dir / f"klines_{iv}.db")
                    if db_syms:
                        iv_syms = [eligible_by_sym[s] for s in db_syms if s in eligible_by_sym]
                iv_start = start_1m if iv == "1m" else start_floor
                est = _estimate_gb(iv_syms, iv, iv_start, yesterday)
                est_total += est
                print(f"  {iv:>3}: {len(iv_syms):>3} symbols, start={iv_start.isoformat() if iv_start else 'onboardDate'} -> ~{est:.2f} GB", flush=True)
            free_gb = shutil.disk_usage(out_dir).free / (1024 ** 3)
            print(f"  TOTAL est: ~{est_total:.2f} GB | current free disk: {free_gb:.2f} GB | brake: {args.min_free_gb:.2f} GB", flush=True)
            return 0

        reports: list[dict[str, Any]] = []
        # Fetch coarser timeframes first (small, fast, high utility) before 1m.
        ordered = sorted(args.intervals, key=lambda iv: -INTERVAL_MS[iv])
        for iv in ordered:
            iv_syms = selected[: args.top_1m] if (iv == "1m" and args.top_1m > 0) else selected
            if universe_mode == "existing":
                db_syms = _existing_db_symbols(out_dir / f"klines_{iv}.db")
                if db_syms:
                    active_iv = [eligible_by_sym[s] for s in db_syms if s in eligible_by_sym]
                    dropped = sorted(set(db_syms) - set(eligible_by_sym))
                    if dropped:
                        print(f"[{iv}] Skipped {len(dropped)} non-TRADING/delisted symbols: {', '.join(dropped[:10])}", flush=True)
                    iv_syms = active_iv
            iv_start = start_1m if iv == "1m" else start_floor
            rep = _sync_interval(
                out_dir=out_dir,
                holdout_dir=holdout_dir,
                holdout_cutoff=holdout_cutoff,
                interval=iv,
                symbols=iv_syms,
                start_override=iv_start,
                workers=max(1, workers),
                min_free_gb=args.min_free_gb,
                yesterday=yesterday,
                recheck_missing_days=args.recheck_missing_days,
                research_data_dir=research_data_dir,
            )
            reports.append(rep)
            if rep["stopped_low_disk"] or rep["deferred_active_backtest"]:
                break

        run_summary = {
            "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "mode": universe_mode,
            "incremental": bool(args.incremental),
            "workers": max(1, workers),
            "yesterday_utc": yesterday.isoformat(),
            "holdout_cutoff_utc": holdout_cutoff.isoformat() if holdout_cutoff else None,
            "holdout_dir": str(holdout_dir) if holdout_dir else None,
            "free_disk_gb_after": round(shutil.disk_usage(out_dir).free / (1024 ** 3), 2),
            "reports": reports,
        }
        report_path = out_dir / "sync_report.json"
        report_path.write_text(json.dumps(run_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        history_path = out_dir / "sync_history.ndjson"
        with history_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(run_summary, ensure_ascii=False) + "\n")
        if holdout_dir is not None and holdout_cutoff is not None:
            _write_holdout_manifest(holdout_dir, holdout_cutoff, reports)
        print(f"Report saved: {report_path}", flush=True)
        has_errors = any(r.get("files_error", 0) > 0 for r in reports)
        return 2 if has_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
