"""Single-symbol on-demand 1-minute kline hydration from Binance Data Vision.

Reuses the existing SHA-256-verified Binance Data Vision parser and SQLite schema in
``sigforge.layer1_data.sources.vision_minute_klines`` so any finalist selected by the
Research Target Council outside Crypto Top 20 can be cleanly backtested on real 1m history
up to yesterday UTC.
"""
from __future__ import annotations

import hashlib
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.sources import vision_minute_klines as vm

FAPI_BASE = "https://fapi.binance.com"
STUDIES_RELDIR = Path("research") / "studies"
DEFAULT_LOOKBACK_DAYS = 365
RETRY_DELAYS = (1.0, 2.5)
INSERT_SQL = (
    "INSERT OR REPLACE INTO klines_1m "
    "(symbol, ts, open, high, low, close, volume, quote_volume, taker_buy_volume) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
UPSERT_FILE_SQL = (
    "INSERT OR REPLACE INTO files (symbol, period, sha256, rows, stored, malformed) VALUES (?, ?, ?, ?, ?, ?)"
)


def minute_db_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / STUDIES_RELDIR / vm.STORE


def symbol_minute_coverage(
    symbol: str,
    data_dir: Path | str,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Read existing 1m kline coverage for ``symbol`` in ``minute_klines.db``."""
    sym = str(symbol or "").strip().upper()
    ref_day = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date() - timedelta(days=1)
    db_path = minute_db_path(data_dir)
    if not db_path.is_file():
        return {
            "symbol": sym,
            "db_exists": False,
            "rows": 0,
            "first": None,
            "last": None,
            "days_covered": 0,
            "expected_bars": 0,
            "completeness_pct": 0.0,
            "missing_bars": 0,
            "files_count": 0,
            "sha256_verified_files": 0,
            "malformed_dropped": 0,
            "is_fresh_to_yesterday": False,
            "needs_hydration": True,
            "has_taker_buy_volume": False,
        }
    has_tbv = False
    files_count = 0
    sha256_verified_files = 0
    malformed_dropped = 0
    try:
        with sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True) as conn:
            has_table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='klines_1m'"
            ).fetchone()
            if not has_table:
                row = (0, None, None)
            else:
                row = conn.execute(
                    "SELECT COUNT(*), MIN(ts), MAX(ts) FROM klines_1m WHERE symbol = ?",
                    (sym,),
                ).fetchone() or (0, None, None)
                cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(klines_1m)").fetchall()}
                if "taker_buy_volume" in cols and int(row[0] or 0) > 0:
                    head_ok = conn.execute(
                        "SELECT taker_buy_volume IS NOT NULL FROM klines_1m WHERE symbol = ? ORDER BY ts ASC LIMIT 1",
                        (sym,),
                    ).fetchone()
                    tail_ok = conn.execute(
                        "SELECT taker_buy_volume IS NOT NULL FROM klines_1m WHERE symbol = ? ORDER BY ts DESC LIMIT 1",
                        (sym,),
                    ).fetchone()
                    has_tbv = bool(head_ok and head_ok[0] and tail_ok and tail_ok[0])
            has_files = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'"
            ).fetchone()
            if has_files:
                f_row = conn.execute(
                    "SELECT COUNT(*), COALESCE(SUM(malformed), 0), "
                    "COALESCE(SUM(CASE WHEN sha256 IS NOT NULL AND LENGTH(sha256) = 64 THEN 1 ELSE 0 END), 0) "
                    "FROM files WHERE symbol = ?",
                    (sym,),
                ).fetchone()
                if f_row:
                    files_count = int(f_row[0] or 0)
                    malformed_dropped = int(f_row[1] or 0)
                    sha256_verified_files = int(f_row[2] or 0)
    except sqlite3.Error:
        row = (0, None, None)

    cnt = int(row[0] or 0)
    min_ts, max_ts = row[1], row[2]
    first_iso = datetime.fromtimestamp(min_ts / 1000.0, tz=timezone.utc).date().isoformat() if min_ts else None
    last_dt = datetime.fromtimestamp(max_ts / 1000.0, tz=timezone.utc) if max_ts else None
    last_iso = last_dt.date().isoformat() if last_dt else None
    days_covered = max(1, (last_dt.date() - date.fromisoformat(first_iso)).days + 1) if (first_iso and last_dt) else 0
    expected_bars = ((int(max_ts) - int(min_ts)) // 60_000) + 1 if (cnt > 0 and min_ts is not None and max_ts is not None and int(max_ts) >= int(min_ts)) else 0
    missing_bars = max(0, expected_bars - cnt)
    completeness_pct = round(min(100.0, (cnt / expected_bars) * 100.0), 2) if expected_bars > 0 else 0.0
    # Require >= 30 days (or whatever exists if recently onboarded) and fresh through yesterday - 1d tolerance.
    fresh = bool(last_dt is not None and last_dt.date() >= ref_day - timedelta(days=1))
    needs = cnt < 1440 or not fresh
    return {
        "symbol": sym,
        "db_exists": True,
        "rows": cnt,
        "first": first_iso,
        "last": last_iso,
        "days_covered": days_covered,
        "expected_bars": expected_bars,
        "completeness_pct": completeness_pct,
        "missing_bars": missing_bars,
        "files_count": files_count,
        "sha256_verified_files": sha256_verified_files,
        "malformed_dropped": malformed_dropped,
        "is_fresh_to_yesterday": fresh,
        "needs_hydration": needs,
        "has_taker_buy_volume": has_tbv,
    }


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


def _fetch_onboard_date(client: httpx.Client, symbol: str) -> date | None:
    code, payload = _get_json(client, f"{FAPI_BASE}/fapi/v1/exchangeInfo")
    if code != 200 or not isinstance(payload, dict):
        return None
    for entry in payload.get("symbols") or []:
        if isinstance(entry, dict) and entry.get("symbol") == symbol:
            onboard_ms = entry.get("onboardDate")
            if isinstance(onboard_ms, (int, float)) and onboard_ms > 0:
                return datetime.fromtimestamp(float(onboard_ms) / 1000.0, tz=timezone.utc).date()
    return None


def _download_vision_period(
    client: httpx.Client,
    symbol: str,
    url: str,
) -> tuple[str, str, list[vm.Row] | None]:
    code, content = _get_bytes(client, url)
    if code == 404:
        return "missing", "", None
    if code != 200:
        return "error", f"HTTP {code}", None
    ck_code, ck_bytes = _get_bytes(client, f"{url}.CHECKSUM")
    if ck_code != 200:
        return "error", f"checksum HTTP {ck_code}", None
    expected = ck_bytes.decode("utf-8", errors="replace").split()[0].lower()
    actual = hashlib.sha256(content).hexdigest().lower()
    if actual != expected:
        return "error", f"sha256 mismatch {actual[:12]} != {expected[:12]}", None
    return "ok", actual, vm.parse_klines_1m(content, symbol, include_taker_buy=True)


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
    return "ok", vm.parse_rest_klines_1m(data, symbol, include_taker_buy=True)


def _store_rows(
    db: sqlite3.Connection,
    symbol: str,
    period: str,
    sha: str,
    rows: list[vm.Row],
) -> tuple[int, int]:
    good = [
        (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8] if len(r) >= 9 else None)
        for r in rows
        if vm.well_formed(r)
    ]
    malformed = len(rows) - len(good)
    if good:
        db.executemany(INSERT_SQL, good)
    db.execute(UPSERT_FILE_SQL, (symbol, period, sha, len(rows), len(good), malformed))
    db.commit()
    return len(good), malformed


def _month_end_day(period: str) -> date:
    y, m = int(period[:4]), int(period[5:7])
    return date(y, 12, 31) if m == 12 else date(y, m + 1, 1) - timedelta(days=1)


def hydrate_symbol_minute_klines(
    symbol: str,
    *,
    data_dir: Path | str,
    config_dir: Path | str | None = Path("config"),
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    end_date: date | None = None,
    now: datetime | None = None,
    http_client: httpx.Client | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Incrementally download SHA-256-verified 1m klines (including taker_buy_volume) up to ``end_date``."""
    sym = str(symbol or "").strip().upper()
    if not sym:
        raise ValueError("symbol is required")
    cfg_root = Path(config_dir) if config_dir else Path("config")
    if cfg_root.is_dir():
        apply_data_proxy(load_sigforge_settings(cfg_root))

    ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    target_end = end_date or (ref_now.date() - timedelta(days=1))
    default_start = target_end - timedelta(days=max(7, int(lookback_days)))

    db_path = minute_db_path(data_dir)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    db = sqlite3.connect(str(db_path), timeout=30.0)
    db.execute("PRAGMA temp_store = MEMORY")
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("PRAGMA synchronous = NORMAL")
    db.executescript(vm.SCHEMA)
    vm.ensure_taker_buy_column(db)
    db.commit()

    recorded = (
        {}
        if force_refresh
        else {
            row[0]: int(row[1] or 0)
            for row in db.execute("SELECT period, stored FROM files WHERE symbol = ?", (sym,)).fetchall()
        }
    )

    own_client = http_client is None
    client = http_client or httpx.Client(verify=shared_ssl_context(), timeout=45.0, follow_redirects=True)
    errors: list[dict[str, str]] = []
    monthly_ok = daily_ok = rest_ok = malformed_total = 0

    try:
        onboard = _fetch_onboard_date(client, sym)
        sym_start = max(default_start, onboard) if onboard else default_start
        last_complete_month_day = date(target_end.year, target_end.month, 1) - timedelta(days=1)
        current_month_start = date(target_end.year, target_end.month, 1)

        daily_candidates: list[date] = []
        if sym_start <= last_complete_month_day:
            for period in vm.months(sym_start.isoformat(), last_complete_month_day.isoformat()):
                if period in recorded:
                    continue
                kind, info, rows = _download_vision_period(client, sym, vm.monthly_kline_1m_url(sym, period))
                if kind == "ok" and rows is not None:
                    _, mal = _store_rows(db, sym, period, info, rows)
                    monthly_ok += 1
                    malformed_total += mal
                elif kind == "missing":
                    m_start = max(sym_start, date(int(period[:4]), int(period[5:7]), 1))
                    m_end = min(target_end, _month_end_day(period))
                    if m_end >= m_start:
                        daily_candidates.extend(
                            d for d in vm.days_between(m_start, m_end) if d.isoformat() not in recorded
                        )
                else:
                    errors.append({"period": period, "error": info})

        if target_end >= current_month_start:
            recent_start = max(sym_start, current_month_start)
            daily_candidates.extend(
                d for d in vm.days_between(recent_start, target_end) if d.isoformat() not in recorded
            )

        rest_candidates: list[date] = []
        for d in sorted(set(daily_candidates)):
            day_key = d.isoformat()
            if day_key in recorded:
                continue
            kind, info, rows = _download_vision_period(client, sym, vm.daily_kline_1m_url(sym, d))
            if kind == "ok" and rows is not None:
                _, mal = _store_rows(db, sym, day_key, info, rows)
                daily_ok += 1
                malformed_total += mal
            elif kind == "missing":
                if f"rest:{day_key}" not in recorded:
                    rest_candidates.append(d)
            else:
                errors.append({"period": day_key, "error": info})

        for d in sorted(rest_candidates):
            status_txt, rows = _fetch_rest_day(client, sym, d)
            if status_txt == "ok":
                _, mal = _store_rows(db, sym, f"rest:{d.isoformat()}", "fapi-rest-1m", rows)
                rest_ok += 1
                malformed_total += mal
            else:
                errors.append({"period": f"rest:{d.isoformat()}", "error": status_txt})
    finally:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.close()
        if own_client:
            client.close()

    cov = symbol_minute_coverage(sym, data_dir, now=ref_now)
    return {
        "symbol": sym,
        "hydrated": bool(monthly_ok or daily_ok or rest_ok),
        "downloaded": {
            "monthly_vision": monthly_ok,
            "daily_vision": daily_ok,
            "daily_rest": rest_ok,
        },
        "malformed_dropped": malformed_total,
        "errors": errors,
        "coverage": cov,
    }
