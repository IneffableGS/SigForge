#!/usr/bin/env python3
"""Lightweight Binance Data Vision kline synchronizer for ACTIVE crypto USDT-M perpetuals.

Features:
- Strictly active crypto USDT-M perpetuals only (status == "TRADING", contractType == "PERPETUAL",
  underlyingType == "COIN", quoteAsset == "USDT"). Excludes delisted, SETTLING, TradFi, and index contracts.
- Transparent, reproducible ranking by live 24h USDT quote volume (saved to universe_snapshot.json).
- Supports 1m, 15m, 1h, 4h, 1d directly from Binance Data Vision (monthly + daily archives, no API key).
- Defaults to each coin's real exchangeInfo onboardDate (since listing).
- SHA-256 checksum verification via repo helper (sigforge.layer1_data.sources.binance_vision.verified_zip).
- Ultra-compact SQLite storage: one DB per interval, integer symbol_id, PRIMARY KEY (symbol_id, ts) WITHOUT ROWID.
- Fully resumable (skips already stored periods) and protected by a free-disk safety brake (--min-free-gb).

Note on research methodology: excluding delisted contracts avoids studying dead pairs, but introduces
survivorship bias into historical backtest PnL. Treat results accordingly.

Usage examples:
  # Preview selected coins, date ranges, and estimated disk usage (no kline download):
  python scripts/research/sync_active_klines.py --out-dir data/research/active_klines --top-n 100 --intervals 1m 15m 1h 4h 1d --dry-run

  # Download 15m/1h/4h/1d since listing for top 100 active crypto USDT-M perpetuals:
  python scripts/research/sync_active_klines.py --out-dir /data/sigforge/research/active_klines --top-n 100 --intervals 15m 1h 4h 1d --workers 2

  # Add 1m since listing (with disk brake at 10 GB free):
  python scripts/research/sync_active_klines.py --out-dir /data/sigforge/research/active_klines --top-n 100 --intervals 1m --workers 2 --min-free-gb 10

  # Or limit 1m to top 20 coins / from 2024-01-01 to keep a 60G disk comfortable:
  python scripts/research/sync_active_klines.py --out-dir /data/sigforge/research/active_klines --top-n 100 --intervals 1m --1m-top 20 --1m-start 2024-01-01 --workers 2
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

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


def select_active_universe(
    *,
    top_n: int,
    explicit_symbols: list[str] | None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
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

    if explicit_symbols:
        wanted = {s.strip().upper() for s in explicit_symbols if s.strip()}
        eligible_by_sym = {r["symbol"]: r for r in eligible}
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
    return selected, stats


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
) -> tuple[str, str | None, int, list[tuple], int, str | None]:
    try:
        zip_bytes = verified_zip(http_get, url)
    except FileMissing:
        return url, None, 0, [], 0, "MISSING"
    except Exception as exc:  # noqa: BLE001
        return url, None, 0, [], 0, f"{type(exc).__name__}: {exc}"[:240]
    sha256 = hashlib.sha256(zip_bytes).hexdigest()
    raw_rows = parse_klines_1m(zip_bytes, symbol, include_taker_buy=False)
    good = [r for r in raw_rows if _well_formed_interval(r, interval_ms)]
    malformed = len(raw_rows) - len(good)
    return url, sha256, len(raw_rows), good, malformed, None


def _sync_interval(
    *,
    out_dir: Path,
    interval: str,
    symbols: list[dict[str, Any]],
    start_override: date | None,
    workers: int,
    min_free_gb: float,
    yesterday: date,
) -> dict[str, Any]:
    interval_ms = INTERVAL_MS[interval]
    db_path = out_dir / f"klines_{interval}.db"
    conn = open_db(db_path, SCHEMA_TEMPLATE)
    sym_cache: dict[str, int] = {
        str(r[1]): int(r[0]) for r in conn.execute("SELECT id, symbol FROM symbols").fetchall()
    }
    stored_periods: set[tuple[str, str]] = {
        (str(r[0]), str(r[1])) for r in conn.execute("SELECT symbol, period FROM files WHERE sha256 IS NOT NULL").fetchall()
    }

    current_month_start = date(yesterday.year, yesterday.month, 1)
    # Monthly archives for the previous month may lag 1-3 days; allow daily fallback when monthly is missing.
    prev_month_end = current_month_start - timedelta(days=1)
    prev_month_ym = f"{prev_month_end.year:04d}-{prev_month_end.month:02d}"

    summary = {
        "interval": interval,
        "db_path": str(db_path),
        "symbols": len(symbols),
        "files_fetched": 0,
        "files_skipped": 0,
        "files_missing": 0,
        "files_error": 0,
        "rows_stored": 0,
        "rows_malformed": 0,
        "stopped_low_disk": False,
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
                monthly_jobs.append((ym, _monthly_url(sym, interval, ym)))

        missing_months: list[str] = []
        if monthly_jobs:
            sid = _symbol_id(conn, sym_cache, sym)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(_fetch_and_parse, url, sym, interval_ms): ym for ym, url in monthly_jobs}
                for fut in as_completed(futs):
                    ym = futs[fut]
                    _, sha, n_rows, good, malformed, err = fut.result()
                    if err == "MISSING":
                        summary["files_missing"] += 1
                        if ym == prev_month_ym:
                            missing_months.append(ym)
                        continue
                    if err:
                        summary["files_error"] += 1
                        print(f"[ERR] {interval} {sym} {ym}: {err}", flush=True)
                        continue
                    conn.executemany(
                        "INSERT OR IGNORE INTO klines "
                        "(symbol_id, ts, open, high, low, close, volume, quote_volume) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [(sid, r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in good],
                    )
                    conn.execute(
                        "INSERT OR REPLACE INTO files (symbol, period, sha256, rows, stored, malformed) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (sym, ym, sha, n_rows, len(good), malformed),
                    )
                    conn.commit()
                    stored_periods.add((sym, ym))
                    summary["files_fetched"] += 1
                    summary["rows_stored"] += len(good)
                    summary["rows_malformed"] += malformed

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

        daily_jobs = [
            (d.isoformat(), _daily_url(sym, interval, d))
            for d in daily_dates
            if (sym, d.isoformat()) not in stored_periods
        ]
        summary["files_skipped"] += len(daily_dates) - len(daily_jobs)

        if daily_jobs:
            sid = _symbol_id(conn, sym_cache, sym)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(_fetch_and_parse, url, sym, interval_ms): day for day, url in daily_jobs}
                for fut in as_completed(futs):
                    day_str = futs[fut]
                    _, sha, n_rows, good, malformed, err = fut.result()
                    if err == "MISSING":
                        summary["files_missing"] += 1
                        continue
                    if err:
                        summary["files_error"] += 1
                        print(f"[ERR] {interval} {sym} {day_str}: {err}", flush=True)
                        continue
                    conn.executemany(
                        "INSERT OR IGNORE INTO klines "
                        "(symbol_id, ts, open, high, low, close, volume, quote_volume) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [(sid, r[1], r[2], r[3], r[4], r[5], r[6], r[7]) for r in good],
                    )
                    conn.execute(
                        "INSERT OR REPLACE INTO files (symbol, period, sha256, rows, stored, malformed) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (sym, day_str, sha, n_rows, len(good), malformed),
                    )
                    conn.commit()
                    stored_periods.add((sym, day_str))
                    summary["files_fetched"] += 1
                    summary["rows_stored"] += len(good)
                    summary["rows_malformed"] += malformed

        if idx % 10 == 0 or idx == len(symbols):
            db_mb = db_path.stat().st_size / (1024 ** 2) if db_path.exists() else 0.0
            print(
                f"[{interval}] {idx}/{len(symbols)} {sym} done | "
                f"stored={summary['rows_stored']:,} rows | db={db_mb:.1f} MB | "
                f"free={shutil.disk_usage(out_dir).free / (1024 ** 3):.1f} GB",
                flush=True,
            )

    conn.close()
    summary["db_size_mb"] = round(db_path.stat().st_size / (1024 ** 2), 2) if db_path.exists() else 0.0
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", default="data/research/active_klines")
    parser.add_argument("--top-n", type=int, default=100, help="Top N active crypto USDT-M perpetuals by 24h volume (0 = all)")
    parser.add_argument("--symbols", default="", help="Optional comma-separated symbol list (active only)")
    parser.add_argument("--intervals", nargs="+", choices=list(INTERVAL_MS), default=["15m", "1h", "4h", "1d"])
    parser.add_argument("--start", default=None, help="Optional YYYY-MM-DD floor (omit = from each coin's onboardDate)")
    parser.add_argument("--1m-start", dest="start_1m", default=None, help="Optional YYYY-MM-DD floor specifically for 1m")
    parser.add_argument("--1m-top", dest="top_1m", type=int, default=0, help="Optional cap on number of symbols for 1m (0 = same as selected)")
    parser.add_argument("--workers", type=int, default=2, help="Parallel downloads per symbol (2 recommended for 2C4G)")
    parser.add_argument("--min-free-gb", type=float, default=10.0, help="Safety brake: stop if free disk falls below this GB")
    parser.add_argument("--dry-run", action="store_true", help="List selected universe and disk estimates only")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    explicit = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    start_floor = _parse_iso_date(args.start)
    start_1m = _parse_iso_date(args.start_1m) or start_floor
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)

    selected, stats = select_active_universe(top_n=args.top_n, explicit_symbols=explicit)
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
    snapshot_path = out_dir / "universe_snapshot.json"
    snapshot_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"Selected {len(selected)} active crypto USDT-M perpetuals "
        f"(eligible={stats['eligible_active_crypto_perp']}, "
        f"excluded_non_trading={stats['excluded_non_trading']}, "
        f"excluded_non_perp_or_non_coin={stats['excluded_non_perpetual_or_non_coin']}).",
        flush=True,
    )
    print(f"Snapshot saved: {snapshot_path}", flush=True)
    print("Disk size estimates (normalized WITHOUT ROWID SQLite, ~56 B/row):", flush=True)
    est_total = 0.0
    for iv in args.intervals:
        iv_syms = selected[: args.top_1m] if (iv == "1m" and args.top_1m > 0) else selected
        iv_start = start_1m if iv == "1m" else start_floor
        est = _estimate_gb(iv_syms, iv, iv_start, yesterday)
        est_total += est
        print(f"  {iv:>3}: {len(iv_syms):>3} symbols, start={iv_start.isoformat() if iv_start else 'onboardDate'} -> ~{est:.2f} GB", flush=True)
    free_gb = shutil.disk_usage(out_dir).free / (1024 ** 3)
    print(f"  TOTAL est: ~{est_total:.2f} GB | current free disk: {free_gb:.2f} GB | brake: {args.min_free_gb:.2f} GB", flush=True)

    if args.dry_run:
        print("Top 20 selected:", ", ".join(s["symbol"] for s in selected[:20]), flush=True)
        return 0

    if est_total > max(0.0, free_gb - args.min_free_gb):
        print(
            f"[WARN] Estimated size (~{est_total:.2f} GB) exceeds safe headroom "
            f"({free_gb - args.min_free_gb:.2f} GB). The --min-free-gb brake will stop automatically if reached.",
            flush=True,
        )

    reports = []
    # Fetch coarser timeframes first (small, fast, high utility) before 1m.
    ordered = sorted(args.intervals, key=lambda iv: -INTERVAL_MS[iv])
    for iv in ordered:
        iv_syms = selected[: args.top_1m] if (iv == "1m" and args.top_1m > 0) else selected
        iv_start = start_1m if iv == "1m" else start_floor
        rep = _sync_interval(
            out_dir=out_dir,
            interval=iv,
            symbols=iv_syms,
            start_override=iv_start,
            workers=max(1, args.workers),
            min_free_gb=args.min_free_gb,
            yesterday=yesterday,
        )
        reports.append(rep)
        if rep["stopped_low_disk"]:
            break

    report_path = out_dir / "sync_report.json"
    report_path.write_text(json.dumps({"updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "reports": reports}, indent=2) + "\n", encoding="utf-8")
    print(f"Report saved: {report_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
