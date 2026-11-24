"""Cross-timeframe OHLCV kline store (15m / 1h / 4h) for research & deep sequence training.

Eliminates the unnecessary requirement to download full 1-minute histories when a strategy
executes on >= 15m close-confirmed bars or trains multi-scale sequence models. Stores data in
``<data_dir>/research/studies/timeframe_klines.db`` with full Binance Data Vision SHA-256
verification and chunked REST gap filling up to yesterday UTC.
"""
from __future__ import annotations

import hashlib
import math
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.indicators.series import OHLCVSeries
from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.sources import vision_minute_klines as vm

FAPI_BASE = "https://fapi.binance.com"
STUDIES_RELDIR = Path("research") / "studies"
TF_STORE = "timeframe_klines.db"
TF_INTERVALS: dict[int, str] = {15: "15m", 60: "1h", 240: "4h"}
TF_STEP_MS: dict[int, int] = {tf: tf * 60_000 for tf in TF_INTERVALS}
RETRY_DELAYS = (1.0, 2.5)

SCHEMA = """
CREATE TABLE IF NOT EXISTS klines_tf (
    symbol TEXT,
    timeframe_minutes INTEGER,
    ts INTEGER,
    open REAL,
    high REAL,
    low REAL,
    close REAL,
    volume REAL,
    quote_volume REAL,
    taker_buy_volume REAL,
    PRIMARY KEY (symbol, timeframe_minutes, ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tf_files (
    symbol TEXT,
    timeframe_minutes INTEGER,
    period TEXT,
    sha256 TEXT,
    rows INTEGER,
    stored INTEGER,
    malformed INTEGER,
    PRIMARY KEY (symbol, timeframe_minutes, period)
);
"""

INSERT_SQL = (
    "INSERT OR REPLACE INTO klines_tf "
    "(symbol, timeframe_minutes, ts, open, high, low, close, volume, quote_volume, taker_buy_volume) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
UPSERT_FILE_SQL = (
    "INSERT OR REPLACE INTO tf_files "
    "(symbol, timeframe_minutes, period, sha256, rows, stored, malformed) "
    "VALUES (?, ?, ?, ?, ?, ?, ?)"
)


def timeframe_klines_db_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / STUDIES_RELDIR / TF_STORE


def ensure_taker_buy_column(db: sqlite3.Connection) -> bool:
    """Idempotently add ``taker_buy_volume REAL`` to an existing ``klines_tf`` table."""
    cols = {str(r[1]) for r in db.execute("PRAGMA table_info(klines_tf)").fetchall()}
    if "taker_buy_volume" not in cols:
        db.execute("ALTER TABLE klines_tf ADD COLUMN taker_buy_volume REAL")
        return True
    return False


def well_formed_tf(row: vm.Row, step_ms: int) -> bool:
    _, stamp, open_, high, low, close, volume, quote = row[:8]
    if stamp % step_ms or not all(math.isfinite(v) for v in (open_, high, low, close, volume, quote)):
        return False
    if min(open_, high, low, close) <= 0 or volume < 0 or quote < 0:
        return False
    if len(row) >= 9 and row[8] is not None:
        tbv = row[8]
        if not math.isfinite(tbv) or tbv < 0:
            return False
    return low <= min(open_, close) and max(open_, close) <= high


def _monthly_url(symbol: str, interval: str, period: str) -> str:
    return f"{vm.MONTHLY_1M_BASE}/{symbol}/{interval}/{symbol}-{interval}-{period}.zip"


def _daily_url(symbol: str, interval: str, day: date) -> str:
    return f"{vm.DAILY_1M_BASE}/{symbol}/{interval}/{symbol}-{interval}-{day.isoformat()}.zip"


def timeframe_klines_symbols(data_dir: Path | str) -> dict[str, dict[int, dict[str, Any]]]:
    """Return ``{symbol: {tf_minutes: coverage_dict}}`` present in ``timeframe_klines.db``."""
    db_path = timeframe_klines_db_path(data_dir)
    if not db_path.is_file():
        return {}
    out: dict[str, dict[int, dict[str, Any]]] = {}
    with closing(sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)) as con:
        has_table = con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='klines_tf'"
        ).fetchone()
        if not has_table:
            return {}
        cols = {str(r[1]) for r in con.execute("PRAGMA table_info(klines_tf)").fetchall()}
        has_tbv_col = "taker_buy_volume" in cols
        if has_tbv_col:
            pairs = con.execute(
                "SELECT symbol, timeframe_minutes, COUNT(*), MIN(ts), MAX(ts), "
                "SUM(CASE WHEN taker_buy_volume IS NOT NULL THEN 1 ELSE 0 END) "
                "FROM klines_tf GROUP BY symbol, timeframe_minutes ORDER BY symbol, timeframe_minutes"
            ).fetchall()
        else:
            pairs = [
                (*row, 0)
                for row in con.execute(
                    "SELECT symbol, timeframe_minutes, COUNT(*), MIN(ts), MAX(ts) "
                    "FROM klines_tf GROUP BY symbol, timeframe_minutes ORDER BY symbol, timeframe_minutes"
                ).fetchall()
            ]
        for sym, tf, cnt, min_ts, max_ts, tbv_cnt in pairs:
            if not cnt or min_ts is None or max_ts is None:
                continue
            tf_int = int(tf)
            out.setdefault(str(sym), {})[tf_int] = {
                "symbol": str(sym),
                "timeframe_minutes": tf_int,
                "interval": TF_INTERVALS.get(tf_int, f"{tf_int}m"),
                "bars": int(cnt),
                "start_ts": int(min_ts),
                "end_ts": int(max_ts),
                "start": datetime.fromtimestamp(int(min_ts) / 1000.0, tz=timezone.utc).date().isoformat(),
                "end": datetime.fromtimestamp(int(max_ts) / 1000.0, tz=timezone.utc).date().isoformat(),
                "has_taker_buy_volume": bool(int(tbv_cnt or 0) >= int(cnt)),
            }
    return out


def symbol_timeframe_coverage(
    symbol: str,
    timeframe_minutes: int,
    data_dir: Path | str,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Read local coverage for ``(symbol, timeframe_minutes)`` in ``timeframe_klines.db``."""
    sym = str(symbol or "").strip().upper()
    tf = int(timeframe_minutes)
    ref_day = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date() - timedelta(days=1)
    by_sym = timeframe_klines_symbols(data_dir)
    slot = (by_sym.get(sym) or {}).get(tf)
    if not slot:
        return {
            "symbol": sym,
            "timeframe_minutes": tf,
            "interval": TF_INTERVALS.get(tf, f"{tf}m"),
            "rows": 0,
            "first": None,
            "last": None,
            "days_covered": 0,
            "is_fresh_to_yesterday": False,
            "needs_hydration": True,
        }
    first_d = date.fromisoformat(slot["start"])
    last_d = date.fromisoformat(slot["end"])
    fresh = last_d >= ref_day - timedelta(days=1)
    days = max(1, (last_d - first_d).days + 1)
    return {
        "symbol": sym,
        "timeframe_minutes": tf,
        "interval": slot["interval"],
        "rows": slot["bars"],
        "first": slot["start"],
        "last": slot["end"],
        "days_covered": days,
        "is_fresh_to_yesterday": fresh,
        "needs_hydration": slot["bars"] < 30 or not fresh,
    }


def load_timeframe_klines_db(
    data_dir: Path | str,
    symbol: str,
    timeframe_minutes: int,
    *,
    start_ts: int | None = None,
    end_ts: int | None = None,
) -> OHLCVSeries:
    """Load bars for ``(symbol, timeframe_minutes)`` from ``timeframe_klines.db``."""
    db_path = timeframe_klines_db_path(data_dir)
    if not db_path.is_file():
        raise FileNotFoundError(f"{TF_STORE} not found at {db_path}")
    sym = str(symbol).strip().upper()
    tf = int(timeframe_minutes)
    clauses = ["symbol = ?", "timeframe_minutes = ?"]
    params: list[Any] = [sym, tf]
    if start_ts is not None:
        clauses.append("ts >= ?")
        params.append(int(start_ts))
    if end_ts is not None:
        clauses.append("ts <= ?")
        params.append(int(end_ts))
    with closing(sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)) as con:
        cols = {str(r[1]) for r in con.execute("PRAGMA table_info(klines_tf)").fetchall()}
        has_tbv_col = "taker_buy_volume" in cols
        sel_cols = (
            "ts, open, high, low, close, volume, quote_volume, taker_buy_volume"
            if has_tbv_col
            else "ts, open, high, low, close, volume, quote_volume"
        )
        sql = f"SELECT {sel_cols} FROM klines_tf WHERE {' AND '.join(clauses)} ORDER BY ts ASC"
        rows = con.execute(sql, params).fetchall()
    if not rows:
        raise ValueError(f"no {tf}m bars found for symbol={sym!r} in {db_path}")
    arr = np.asarray(rows, dtype=np.float64)
    tbv = None
    if has_tbv_col and any(r[7] is not None for r in rows):
        tbv = arr[:, 7]
    return OHLCVSeries(
        ts=arr[:, 0].astype(np.int64),
        open=arr[:, 1],
        high=arr[:, 2],
        low=arr[:, 3],
        close=arr[:, 4],
        volume=arr[:, 5],
        timeframe_minutes=tf,
        quote_volume=arr[:, 6],
        taker_buy_volume=tbv,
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


def _download_vision_zip(client: httpx.Client, symbol: str, url: str) -> tuple[str, str, list[vm.Row] | None]:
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


def _fetch_rest_range(
    client: httpx.Client,
    symbol: str,
    interval: str,
    step_ms: int,
    start_day: date,
    end_day: date,
) -> tuple[str, list[vm.Row]]:
    cur_ms = int(datetime(start_day.year, start_day.month, start_day.day, tzinfo=timezone.utc).timestamp() * 1000)
    end_ms = int(datetime(end_day.year, end_day.month, end_day.day, tzinfo=timezone.utc).timestamp() * 1000) + 86_400_000 - 1
    out: list[vm.Row] = []
    while cur_ms <= end_ms:
        code, data = _get_json(
            client,
            f"{FAPI_BASE}/fapi/v1/klines",
            params={"symbol": symbol, "interval": interval, "startTime": cur_ms, "endTime": end_ms, "limit": 1500},
        )
        if code != 200 or not isinstance(data, list):
            return f"REST HTTP {code}: {str(data)[:160]}", out
        if not data:
            break
        batch = vm.parse_rest_klines_1m(data, symbol, include_taker_buy=True)
        out.extend(batch)
        last_ts = max(r[1] for r in batch)
        if last_ts < cur_ms or len(batch) < 1500:
            break
        cur_ms = last_ts + step_ms
    return "ok", out


def _store_tf_rows(
    db: sqlite3.Connection,
    symbol: str,
    tf: int,
    step_ms: int,
    period: str,
    sha: str,
    rows: list[vm.Row],
) -> tuple[int, int]:
    good = [
        (r[0], tf, r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8] if len(r) >= 9 else None)
        for r in rows
        if well_formed_tf(r, step_ms)
    ]
    malformed = len(rows) - len(good)
    if good:
        db.executemany(INSERT_SQL, good)
    db.execute(UPSERT_FILE_SQL, (symbol, tf, period, sha, len(rows), len(good), malformed))
    db.commit()
    return len(good), malformed


def _month_end_day(period: str) -> date:
    y, m = int(period[:4]), int(period[5:7])
    return date(y, 12, 31) if m == 12 else date(y, m + 1, 1) - timedelta(days=1)


def _group_consecutive_days(days: list[date]) -> list[tuple[date, date]]:
    if not days:
        return []
    ordered = sorted(set(days))
    spans: list[tuple[date, date]] = []
    s = prev = ordered[0]
    for d in ordered[1:]:
        if (d - prev).days == 1:
            prev = d
        else:
            spans.append((s, prev))
            s = prev = d
    spans.append((s, prev))
    return spans


def hydrate_symbol_timeframe_klines(
    symbol: str,
    timeframe_minutes: int,
    *,
    data_dir: Path | str,
    config_dir: Path | str | None = Path("config"),
    lookback_days: int = 365,
    end_date: date | None = None,
    now: datetime | None = None,
    http_client: httpx.Client | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Download SHA-256 verified Vision archives + chunked REST fallback (including taker_buy_volume) for 15m/1h/4h bars."""
    sym = str(symbol or "").strip().upper()
    tf = int(timeframe_minutes)
    if not sym:
        raise ValueError("symbol is required")
    if tf not in TF_INTERVALS:
        raise ValueError(f"timeframe_minutes must be one of {tuple(TF_INTERVALS)}; got {tf}")
    interval = TF_INTERVALS[tf]
    step_ms = TF_STEP_MS[tf]

    cfg_root = Path(config_dir) if config_dir else Path("config")
    if cfg_root.is_dir() and (cfg_root / "sigforge.toml").is_file():
        apply_data_proxy(load_sigforge_settings(cfg_root))

    ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    target_end = end_date or (ref_now.date() - timedelta(days=1))
    default_start = target_end - timedelta(days=max(14, int(lookback_days)))

    db_path = timeframe_klines_db_path(data_dir)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(db_path), timeout=30.0)
    db.execute("PRAGMA temp_store = MEMORY")
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("PRAGMA synchronous = NORMAL")
    db.executescript(SCHEMA)
    ensure_taker_buy_column(db)
    db.commit()

    recorded = (
        {}
        if force_refresh
        else {
            row[0]: int(row[1] or 0)
            for row in db.execute(
                "SELECT period, stored FROM tf_files WHERE symbol = ? AND timeframe_minutes = ?",
                (sym, tf),
            ).fetchall()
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

        missing_days: list[date] = []
        if sym_start <= last_complete_month_day:
            for period in vm.months(sym_start.isoformat(), last_complete_month_day.isoformat()):
                if period in recorded:
                    continue
                kind, info, rows = _download_vision_zip(client, sym, _monthly_url(sym, interval, period))
                if kind == "ok" and rows is not None:
                    _, mal = _store_tf_rows(db, sym, tf, step_ms, period, info, rows)
                    monthly_ok += 1
                    malformed_total += mal
                elif kind == "missing":
                    m_start = max(sym_start, date(int(period[:4]), int(period[5:7]), 1))
                    m_end = min(target_end, _month_end_day(period))
                    if m_end >= m_start:
                        missing_days.extend(d for d in vm.days_between(m_start, m_end) if d.isoformat() not in recorded)
                else:
                    errors.append({"period": period, "error": info})

        if target_end >= current_month_start:
            recent_start = max(sym_start, current_month_start)
            missing_days.extend(d for d in vm.days_between(recent_start, target_end) if d.isoformat() not in recorded)

        rest_days: list[date] = []
        for d in sorted(set(missing_days)):
            day_key = d.isoformat()
            if day_key in recorded:
                continue
            # Only attempt daily Vision zips for recent 35 days; older missing windows jump straight to chunked REST
            if (target_end - d).days <= 35:
                kind, info, rows = _download_vision_zip(client, sym, _daily_url(sym, interval, d))
                if kind == "ok" and rows is not None:
                    _, mal = _store_tf_rows(db, sym, tf, step_ms, day_key, info, rows)
                    daily_ok += 1
                    malformed_total += mal
                    continue
                if kind == "error":
                    errors.append({"period": day_key, "error": info})
                    continue
            if f"rest:{day_key}" not in recorded:
                rest_days.append(d)

        for s_day, e_day in _group_consecutive_days(rest_days):
            status_txt, rows = _fetch_rest_range(client, sym, interval, step_ms, s_day, e_day)
            if status_txt == "ok":
                _, mal = _store_tf_rows(
                    db,
                    sym,
                    tf,
                    step_ms,
                    f"rest:{s_day.isoformat()}..{e_day.isoformat()}",
                    f"fapi-rest-{interval}",
                    rows,
                )
                for d in vm.days_between(s_day, e_day):
                    db.execute(UPSERT_FILE_SQL, (sym, tf, f"rest:{d.isoformat()}", f"fapi-rest-{interval}", len(rows), len(rows), 0))
                db.commit()
                rest_ok += 1
                malformed_total += mal
            else:
                errors.append({"period": f"rest:{s_day.isoformat()}..{e_day.isoformat()}", "error": status_txt})
    finally:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.close()
        if own_client:
            client.close()

    cov = symbol_timeframe_coverage(sym, tf, data_dir, now=ref_now)
    return {
        "symbol": sym,
        "timeframe_minutes": tf,
        "interval": interval,
        "hydrated": bool(monthly_ok or daily_ok or rest_ok),
        "downloaded": {
            "monthly_vision": monthly_ok,
            "daily_vision": daily_ok,
            "rest_chunks": rest_ok,
        },
        "malformed_dropped": malformed_total,
        "errors": errors,
        "coverage": cov,
    }
