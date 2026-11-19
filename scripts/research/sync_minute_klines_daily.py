"""Sync 1-minute USD-M perpetual klines for Crypto Top 20 up to yesterday UTC (monthly Vision + daily Vision + REST).

Usage:
    python scripts/research/sync_minute_klines_daily.py [--data-dir data] [--start 2020-12-01] [--workers 4]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.crypto_index import current_symbols
from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.sources import vision_minute_klines as vm

OUT_DIR = Path("research") / "studies"
FAPI_BASE = "https://fapi.binance.com"
DEFAULT_START = date(2020, 12, 1)
DEFAULT_PURGE = ("QQQUSDT", "XAUUSDT")
RETRY_DELAYS = (1.5, 4.0)
INSERT_SQL = (
    "INSERT OR IGNORE INTO klines_1m "
    "(symbol, ts, open, high, low, close, volume, quote_volume) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
UPSERT_FILE_SQL = (
    "INSERT OR REPLACE INTO files (symbol, period, sha256, rows, stored, malformed) VALUES (?, ?, ?, ?, ?, ?)"
)


def _get_bytes(client: httpx.Client, url: str) -> tuple[int, bytes]:
    for delay in (*RETRY_DELAYS, None):
        try:
            resp = client.get(url)
            return resp.status_code, resp.content
        except httpx.TransportError:
            if delay is None:
                raise
            time.sleep(delay)
    raise AssertionError("unreachable")


def _get_json(client: httpx.Client, url: str, params: dict[str, Any] | None = None) -> tuple[int, Any]:
    for delay in (*RETRY_DELAYS, None):
        try:
            resp = client.get(url, params=params)
            if resp.status_code != 200:
                return resp.status_code, resp.text
            return resp.status_code, resp.json()
        except httpx.TransportError:
            if delay is None:
                raise
            time.sleep(delay)
    raise AssertionError("unreachable")


def _fetch_onboard_dates(client: httpx.Client) -> dict[str, date]:
    status, data = _get_json(client, f"{FAPI_BASE}/fapi/v1/exchangeInfo")
    if status != 200 or not isinstance(data, dict):
        return {}
    out: dict[str, date] = {}
    for entry in data.get("symbols") or []:
        if not isinstance(entry, dict):
            continue
        sym = entry.get("symbol")
        onboard_ms = entry.get("onboardDate")
        if isinstance(sym, str) and isinstance(onboard_ms, (int, float)) and onboard_ms > 0:
            out[sym] = datetime.fromtimestamp(float(onboard_ms) / 1000.0, tz=timezone.utc).date()
    return out


def _download_vision_period(
    client: httpx.Client,
    symbol: str,
    period: str,
    url: str,
) -> tuple[str, str, list[vm.Row] | None, str]:
    """Return (kind, sha256_or_msg, parsed_rows, url)."""
    code, content = _get_bytes(client, url)
    if code == 404:
        return "missing", "", None, url
    if code != 200:
        return "error", f"HTTP {code}", None, url
    ck_code, ck_bytes = _get_bytes(client, f"{url}.CHECKSUM")
    if ck_code != 200:
        return "error", f"checksum HTTP {ck_code}", None, url
    expected = ck_bytes.decode("utf-8", errors="replace").split()[0].lower()
    actual = hashlib.sha256(content).hexdigest().lower()
    if actual != expected:
        return "error", f"sha256 mismatch {actual[:12]} != {expected[:12]}", None, url
    rows = vm.parse_klines_1m(content, symbol)
    return "ok", actual, rows, url


def _fetch_rest_day(client: httpx.Client, symbol: str, day: date) -> tuple[str, list[vm.Row]]:
    start_ms = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)
    end_ms = start_ms + 86_400_000 - 1
    code, data = _get_json(
        client,
        f"{FAPI_BASE}/fapi/v1/klines",
        params={"symbol": symbol, "interval": "1m", "startTime": start_ms, "endTime": end_ms, "limit": 1500},
    )
    if code != 200 or not isinstance(data, list):
        return f"REST HTTP {code}: {str(data)[:160]}", []
    return "ok", vm.parse_rest_klines_1m(data, symbol)


def _store_rows(db: sqlite3.Connection, symbol: str, period: str, sha: str, rows: list[vm.Row], *, commit: bool = True) -> tuple[int, int]:
    good = [r for r in rows if vm.well_formed(r)]
    malformed = len(rows) - len(good)
    if good:
        db.executemany(INSERT_SQL, good)
    db.execute(UPSERT_FILE_SQL, (symbol, period, sha, len(rows), len(good), malformed))
    if commit:
        db.commit()
    return len(good), malformed


def _month_end_day(period: str) -> date:
    y, m = int(period[:4]), int(period[5:7])
    if m == 12:
        return date(y, 12, 31)
    return date(y, m + 1, 1) - timedelta(days=1)


def sync_minute_klines(
    *,
    data_dir: Path,
    config_dir: Path,
    start_date: date,
    end_date: date,
    purge_symbols: list[str],
    workers: int,
) -> dict[str, Any]:
    apply_data_proxy(load_sigforge_settings(config_dir))
    study_dir = data_dir / OUT_DIR
    study_dir.mkdir(parents=True, exist_ok=True)
    db_path = study_dir / vm.STORE

    symbols = current_symbols(data_dir, part="members", perp=True)

    db = sqlite3.connect(str(db_path))
    db.execute("PRAGMA temp_store = MEMORY")
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("PRAGMA synchronous = NORMAL")
    db.execute("PRAGMA cache_size = -131072")
    db.executescript(vm.SCHEMA)
    db.commit()

    removed = vm.delete_symbols(db, purge_symbols) if purge_symbols else {}

    recorded = {
        (row[0], row[1]): int(row[2] or 0)
        for row in db.execute("SELECT symbol, period, stored FROM files").fetchall()
    }
    ts_bounds = {
        row[0]: (row[1], row[2], row[3])
        for row in db.execute(
            "SELECT symbol, COUNT(*), MIN(ts), MAX(ts) FROM klines_1m GROUP BY symbol"
        ).fetchall()
    }

    last_complete_month_day = date(end_date.year, end_date.month, 1) - timedelta(days=1)
    # If end_date IS the exact last day of its month, that month can be covered by daily files until monthly zip arrives.
    current_month_start = date(end_date.year, end_date.month, 1)
    recent_days = vm.days_between(max(start_date, current_month_start), end_date) if end_date >= current_month_start else []

    errors: list[dict[str, str]] = []
    downloaded_monthly = 0
    downloaded_daily_vision = 0
    downloaded_rest_days = 0
    total_malformed = 0

    thread_state = threading.local()

    def _thread_client() -> httpx.Client:
        cli = getattr(thread_state, "client", None)
        if cli is None:
            cli = httpx.Client(verify=shared_ssl_context(), timeout=60.0, follow_redirects=True)
            thread_state.client = cli
        return cli

    with httpx.Client(verify=shared_ssl_context(), timeout=60.0, follow_redirects=True) as client:
        onboard_map = _fetch_onboard_dates(client)

        monthly_tasks: list[tuple[str, str, str]] = []
        daily_check_pairs: list[tuple[str, date]] = []

        for sym in symbols:
            onboard = onboard_map.get(sym, start_date)
            sym_start = max(start_date, onboard)
            if sym_start <= last_complete_month_day:
                for m in vm.months(sym_start.isoformat(), last_complete_month_day.isoformat()):
                    if (sym, m) not in recorded:
                        monthly_tasks.append((sym, m, vm.monthly_kline_1m_url(sym, m)))
                    elif recorded[(sym, m)] == 0 and m != last_complete_month_day.strftime("%Y-%m"):
                        # Previously recorded as empty (e.g. before listing) - skip
                        continue
            for d in recent_days:
                if d >= sym_start:
                    day_key = d.isoformat()
                    if (sym, day_key) not in recorded:
                        daily_check_pairs.append((sym, d))

        print(f"Plan: {len(monthly_tasks)} monthly zips + {len(daily_check_pairs)} recent daily checks", flush=True)

        if monthly_tasks:
            with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
                futs = {
                    pool.submit(
                        lambda s, p, u: _download_vision_period(_thread_client(), s, p, u),
                        sym,
                        period,
                        url,
                    ): (sym, period)
                    for sym, period, url in monthly_tasks
                }
                for idx, fut in enumerate(as_completed(futs), 1):
                    sym, period = futs[fut]
                    try:
                        kind, info, rows, _ = fut.result()
                    except Exception as exc:  # noqa: BLE001
                        errors.append({"symbol": sym, "period": period, "error": str(exc)})
                        continue
                    if kind == "ok" and rows is not None:
                        _, mal = _store_rows(db, sym, period, info, rows, commit=(idx % 10 == 0))
                        downloaded_monthly += 1
                        total_malformed += mal
                    elif kind == "missing":
                        m_start = max(start_date, onboard_map.get(sym, start_date), date(int(period[:4]), int(period[5:7]), 1))
                        m_end = min(end_date, _month_end_day(period))
                        if m_end >= m_start:
                            for d in vm.days_between(m_start, m_end):
                                if (sym, d.isoformat()) not in recorded:
                                    daily_check_pairs.append((sym, d))
                    else:
                        errors.append({"symbol": sym, "period": period, "error": info})
                    if idx % 10 == 0 or idx == len(futs):
                        db.commit()
                        print(f"  monthly progress: {idx}/{len(futs)} (ok={downloaded_monthly})", flush=True)

        # Ensure per-symbol gap days inside the recent window or missing REST days are filled cleanly
        rest_fallback_pairs: list[tuple[str, date]] = []
        if daily_check_pairs:
            daily_check_pairs = sorted(set(daily_check_pairs))
            with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
                futs = {
                    pool.submit(
                        lambda s, d_str, u: _download_vision_period(_thread_client(), s, d_str, u),
                        sym,
                        d.isoformat(),
                        vm.daily_kline_1m_url(sym, d),
                    ): (sym, d)
                    for sym, d in daily_check_pairs
                }
                for fut in as_completed(futs):
                    sym, d = futs[fut]
                    try:
                        kind, info, rows, _ = fut.result()
                    except Exception as exc:  # noqa: BLE001
                        errors.append({"symbol": sym, "period": d.isoformat(), "error": str(exc)})
                        continue
                    if kind == "ok" and rows is not None:
                        _, mal = _store_rows(db, sym, d.isoformat(), info, rows)
                        downloaded_daily_vision += 1
                        total_malformed += mal
                    elif kind == "missing":
                        rest_key = f"rest:{d.isoformat()}"
                        if (sym, rest_key) not in recorded:
                            rest_fallback_pairs.append((sym, d))
                    else:
                        errors.append({"symbol": sym, "period": d.isoformat(), "error": info})

        # REST gap fill for T+1 / missing days (fast: 1 call per symbol per day)
        for sym, d in sorted(rest_fallback_pairs):
            status_txt, rows = _fetch_rest_day(client, sym, d)
            if status_txt != "ok":
                errors.append({"symbol": sym, "period": f"rest:{d.isoformat()}", "error": status_txt})
                continue
            _, mal = _store_rows(db, sym, f"rest:{d.isoformat()}", "fapi-rest-1m", rows)
            downloaded_rest_days += 1
            total_malformed += mal
            time.sleep(0.05)

        # Also check if any active symbol still ends before end_date UTC (e.g. a gap day in an intermediate month)
        # Re-query max timestamp per symbol
        end_day_open_ms = int(datetime(end_date.year, end_date.month, end_date.day, 23, 59, tzinfo=timezone.utc).timestamp() * 1000)
        bounds_after = {
            row[0]: (row[1], row[2], row[3])
            for row in db.execute(
                "SELECT symbol, COUNT(*), MIN(ts), MAX(ts) FROM klines_1m GROUP BY symbol"
            ).fetchall()
        }
        for sym in symbols:
            info_row = bounds_after.get(sym)
            if info_row is None:
                continue
            _, _, max_ts = info_row
            if max_ts is not None and max_ts < end_day_open_ms:
                next_day = datetime.fromtimestamp(max_ts / 1000.0, tz=timezone.utc).date() + timedelta(days=1)
                while next_day <= end_date:
                    if (sym, next_day.isoformat()) not in recorded and (sym, f"rest:{next_day.isoformat()}") not in recorded:
                        status_txt, rows = _fetch_rest_day(client, sym, next_day)
                        if status_txt == "ok":
                            _, mal = _store_rows(db, sym, f"rest:{next_day.isoformat()}", "fapi-rest-1m", rows)
                            downloaded_rest_days += 1
                            total_malformed += mal
                    next_day += timedelta(days=1)

    coverage: dict[str, dict[str, Any]] = {}
    for sym, cnt, min_ts, max_ts in db.execute(
        "SELECT symbol, COUNT(*), MIN(ts), MAX(ts) FROM klines_1m GROUP BY symbol ORDER BY symbol"
    ).fetchall():
        coverage[sym] = {
            "rows": int(cnt),
            "first": datetime.fromtimestamp(min_ts / 1000.0, tz=timezone.utc).isoformat() if min_ts else None,
            "last": datetime.fromtimestamp(max_ts / 1000.0, tz=timezone.utc).isoformat() if max_ts else None,
        }
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()

    report = {
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "universe": "crypto_20_members_perp",
        "symbols": symbols,
        "target_start": start_date.isoformat(),
        "target_end": end_date.isoformat(),
        "deleted": removed,
        "downloaded": {
            "monthly_vision": downloaded_monthly,
            "daily_vision": downloaded_daily_vision,
            "daily_rest": downloaded_rest_days,
        },
        "malformed_dropped": total_malformed,
        "errors": errors,
        "coverage": coverage,
    }
    (study_dir / "minute_klines_status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, default=Path("data"))
    ap.add_argument("--config-dir", type=Path, default=Path("config"))
    ap.add_argument("--start", default=DEFAULT_START.isoformat())
    ap.add_argument("--end", default=yesterday.isoformat())
    ap.add_argument("--purge-symbols", nargs="*", default=list(DEFAULT_PURGE))
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)

    report = sync_minute_klines(
        data_dir=args.data_dir,
        config_dir=args.config_dir,
        start_date=date.fromisoformat(args.start),
        end_date=date.fromisoformat(args.end),
        purge_symbols=list(args.purge_symbols),
        workers=args.workers,
    )
    print(
        json.dumps(
            {
                "symbols": len(report["symbols"]),
                "target_end": report["target_end"],
                "deleted": report["deleted"],
                "downloaded": report["downloaded"],
                "errors": len(report["errors"]),
                "coverage_symbols": len(report["coverage"]),
            },
            ensure_ascii=False,
        )
    )
    return 2 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
