#!/usr/bin/env python3
"""Incremental forward auxiliary synchronizer for CS-MAPT / active crypto research (2C4G low-resource).

Accumulates four lightweight, research-critical forward datasets into an isolated directory
(default ``/data/sigforge/research/forward_aux``, strictly tagged ``>= 2026-12-01`` holdout-isolated):
  1. Daily contract rules & funding interval snapshots (``/fapi/v1/exchangeInfo`` + ``/fapi/v1/fundingInfo``)
     capturing real PIT ``tickSize``, ``stepSize``, ``minQty``, ``minNotional``, ``status``, ``fundingIntervalHours``.
  2. Observed funding settlements (``/fapi/v1/fundingRate``) with explicit interval metadata (resumable, idempotent).
  3. 1h Mark Price klines from Binance Data Vision (SHA-256 ``.CHECKSUM`` verified, resumable).
  4. Compact 1m taker-buy CVD delta (``2 * taker_buy_volume - volume``) from Binance Data Vision 1m klines
     (explicitly tagged ``MINUTE_AGGREGATED_NOT_TICK_ORDER``; only for core research symbols to keep disk tiny).

No API key required; single-concurrency by default; flock + active-backtest deferral + free-disk brake.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import shutil
import sqlite3
import time
import urllib.parse
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, IndexContractError, load_index_contract, month_view
from sigforge.layer1_data.sources.binance_vision import FileMissing, verified_zip
from sigforge.layer1_data.sources.vision_download import http_get, open_db
from sigforge.layer1_data.sources.vision_minute_klines import days_between, parse_klines_1m
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import FIXED_20_UNIVERSE

FAPI_BASE = "https://fapi.binance.com"
VISION_MARK_DAILY_BASE = "https://data.binance.vision/data/futures/um/daily/markPriceKlines"
VISION_KLINE_DAILY_BASE = "https://data.binance.vision/data/futures/um/daily/klines"
HOLDOUT_CUTOFF_ISO = "2026-12-01"

AUX_SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 15000;
CREATE TABLE IF NOT EXISTS symbols (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS funding_rates (
    symbol_id INTEGER NOT NULL,
    funding_time INTEGER NOT NULL,
    funding_rate REAL NOT NULL,
    mark_price REAL,
    funding_interval_hours INTEGER,
    PRIMARY KEY (symbol_id, funding_time)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mark_klines_1h (
    symbol_id INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    PRIMARY KEY (symbol_id, ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS minute_cvd (
    symbol_id INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    volume REAL NOT NULL,
    taker_buy_volume REAL NOT NULL,
    cvd_delta REAL NOT NULL,
    PRIMARY KEY (symbol_id, ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS files (
    dataset TEXT NOT NULL,
    symbol TEXT NOT NULL,
    period TEXT NOT NULL,
    sha256 TEXT,
    rows INTEGER NOT NULL,
    stored INTEGER NOT NULL,
    PRIMARY KEY (dataset, symbol, period)
);
CREATE TABLE IF NOT EXISTS contract_rule_snapshots (
    snapshot_date TEXT PRIMARY KEY,
    captured_at_utc TEXT NOT NULL,
    symbol_count INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    file_relpath TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pit_roster_snapshots (
    snapshot_date TEXT PRIMARY KEY,
    captured_at_utc TEXT NOT NULL,
    total_symbols INTEGER NOT NULL,
    trading_usdt_perpetuals INTEGER NOT NULL,
    events_detected INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    file_relpath TEXT NOT NULL
);
"""


def _get_json(url: str) -> Any:
    status, body = http_get(url)
    if status != 200:
        raise RuntimeError(f"HTTP {status} fetching {url}")
    return json.loads(body.decode("utf-8"))


@contextmanager
def _exclusive_lock(lock_path: Path) -> Iterator[bool]:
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
    if research_data_dir is None:
        return None
    try:
        from sigforge.application import research_runs as runs

        return runs.active(research_data_dir)
    except Exception:  # noqa: BLE001
        return None


def _symbol_id(conn: sqlite3.Connection, cache: dict[str, int], symbol: str) -> int:
    sid = cache.get(symbol)
    if sid is not None:
        return sid
    conn.execute("INSERT OR IGNORE INTO symbols (symbol) VALUES (?)", (symbol,))
    sid = int(conn.execute("SELECT id FROM symbols WHERE symbol = ?", (symbol,)).fetchone()[0])
    cache[symbol] = sid
    return sid


def _resolve_symbols(data_dir: Path | None, explicit: list[str] | None) -> list[str]:
    if explicit:
        return sorted({s.strip().upper() for s in explicit if s.strip()})
    out = list(FIXED_20_UNIVERSE)
    if data_dir is not None:
        idx_path = data_dir / CONTRACT_RELPATH
        if idx_path.is_file():
            try:
                contract = load_index_contract(idx_path)
                view = month_view(contract, datetime.now(timezone.utc))
                for spot in view.members:
                    out.append(contract.perp_symbol(spot))
            except IndexContractError:
                pass
    return sorted(dict.fromkeys(out))


def _sync_contract_rules(conn: sqlite3.Connection, out_dir: Path, symbols: list[str], today: date) -> tuple[dict[str, int], dict[str, Any]]:
    info = _get_json(f"{FAPI_BASE}/fapi/v1/exchangeInfo")
    funding_info = _get_json(f"{FAPI_BASE}/fapi/v1/fundingInfo")
    intervals: dict[str, int] = {}
    if isinstance(funding_info, list):
        for row in funding_info:
            if isinstance(row, dict) and row.get("symbol") and row.get("fundingIntervalHours"):
                try:
                    intervals[str(row["symbol"])] = int(row["fundingIntervalHours"])
                except (TypeError, ValueError):
                    pass

    sym_set = set(symbols)
    captured_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rules: dict[str, Any] = {}
    for entry in info.get("symbols") or []:
        if not isinstance(entry, dict):
            continue
        sym = str(entry.get("symbol") or "")
        if sym not in sym_set:
            continue
        fmap = {f.get("filterType"): f for f in (entry.get("filters") or []) if isinstance(f, dict)}
        pf = fmap.get("PRICE_FILTER") or {}
        lf = fmap.get("LOT_SIZE") or {}
        nf = fmap.get("MIN_NOTIONAL") or {}
        rules[sym] = {
            "status": entry.get("status"),
            "contractType": entry.get("contractType"),
            "onboardDate": entry.get("onboardDate"),
            "pricePrecision": entry.get("pricePrecision"),
            "quantityPrecision": entry.get("quantityPrecision"),
            "tickSize": pf.get("tickSize"),
            "stepSize": lf.get("stepSize"),
            "minQty": lf.get("minQty"),
            "maxQty": lf.get("maxQty"),
            "minNotional": nf.get("notional", nf.get("minNotional")),
            "fundingIntervalHours": intervals.get(sym, 8),
            "fundingIntervalSource": "fundingInfo" if sym in intervals else "default-8h",
        }

    snap_dir = out_dir / "contract_rules"
    snap_dir.mkdir(parents=True, exist_ok=True)
    rel = f"contract_rules/rules-{today.isoformat()}.json"
    snap_path = out_dir / rel
    payload = {
        "schema_version": "sigforge_contract_rules_snapshot/1",
        "snapshot_date_utc": today.isoformat(),
        "captured_at_utc": captured_at,
        "symbol_count": len(rules),
        "rules": rules,
    }
    raw_bytes = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if snap_path.is_file():
        # Preserve immutable historical snapshot; never overwrite an existing day's capture
        sha = hashlib.sha256(snap_path.read_bytes()).hexdigest()
        already_existed = True
    else:
        snap_path.write_bytes(raw_bytes)
        sha = hashlib.sha256(raw_bytes).hexdigest()
        already_existed = False
    conn.execute(
        "INSERT OR IGNORE INTO contract_rule_snapshots "
        "(snapshot_date, captured_at_utc, symbol_count, sha256, file_relpath) VALUES (?, ?, ?, ?, ?)",
        (today.isoformat(), captured_at, len(rules), sha, rel),
    )
    conn.commit()
    return (
        intervals,
        {
            "snapshot_date": today.isoformat(),
            "symbols_captured": len(rules),
            "sha256": sha,
            "file": rel,
            "immutable_reused": already_existed,
        },
        info,
    )


def _sync_full_pit_roster(
    conn: sqlite3.Connection,
    out_dir: Path,
    exchange_info: dict[str, Any],
    intervals: dict[str, int],
    today: date,
) -> dict[str, Any]:
    """Freeze full-market Binance UM exchangeInfo + fundingInfo + 24h liquidity into an immutable daily PIT roster.

    Appends listing, delisting, status-change, and contract-rule-change diffs to ``pit_roster/universe_events.ndjson``.
    Existing snapshot files for ``today`` are NEVER overwritten (idempotent & tamper-evident).
    """
    roster_dir = out_dir / "pit_roster"
    roster_dir.mkdir(parents=True, exist_ok=True)
    rel = f"pit_roster/roster-{today.isoformat()}.json.gz"
    snap_path = out_dir / rel
    captured_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if snap_path.is_file():
        existing_bytes = snap_path.read_bytes()
        sha = hashlib.sha256(existing_bytes).hexdigest()
        existing_doc = json.loads(gzip.decompress(existing_bytes).decode("utf-8"))
        conn.execute(
            "INSERT OR IGNORE INTO pit_roster_snapshots "
            "(snapshot_date, captured_at_utc, total_symbols, trading_usdt_perpetuals, events_detected, sha256, file_relpath) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                today.isoformat(),
                str(existing_doc.get("captured_at_utc") or captured_at),
                int(existing_doc.get("total_symbols") or 0),
                int(existing_doc.get("trading_usdt_perpetuals") or 0),
                0,
                sha,
                rel,
            ),
        )
        conn.commit()
        return {
            "snapshot_date": today.isoformat(),
            "total_symbols": int(existing_doc.get("total_symbols") or 0),
            "trading_usdt_perpetuals": int(existing_doc.get("trading_usdt_perpetuals") or 0),
            "events_detected": 0,
            "sha256": sha,
            "file": rel,
            "immutable_reused": True,
        }

    # Fetch 24h liquidity metadata (best-effort; never blocks roster capture)
    ticker_map: dict[str, dict[str, Any]] = {}
    ticker_source = "binance-fapi-ticker-24hr"
    try:
        t24 = _get_json(f"{FAPI_BASE}/fapi/v1/ticker/24hr")
        if isinstance(t24, list):
            for row in t24:
                if isinstance(row, dict) and row.get("symbol"):
                    ticker_map[str(row["symbol"])] = {
                        "quoteVolume": row.get("quoteVolume"),
                        "volume": row.get("volume"),
                        "count": row.get("count"),
                        "lastPrice": row.get("lastPrice"),
                    }
    except Exception as exc:  # noqa: BLE001
        ticker_source = f"UNAVAILABLE:{type(exc).__name__}"

    contracts: dict[str, dict[str, Any]] = {}
    trading_usdt_perps = 0
    for entry in exchange_info.get("symbols") or []:
        if not isinstance(entry, dict) or not entry.get("symbol"):
            continue
        sym = str(entry["symbol"])
        fmap = {f.get("filterType"): f for f in (entry.get("filters") or []) if isinstance(f, dict)}
        pf = fmap.get("PRICE_FILTER") or {}
        lf = fmap.get("LOT_SIZE") or {}
        nf = fmap.get("MIN_NOTIONAL") or {}
        is_trading_usdt_perp = (
            entry.get("status") == "TRADING"
            and entry.get("contractType") == "PERPETUAL"
            and entry.get("quoteAsset") == "USDT"
        )
        if is_trading_usdt_perp:
            trading_usdt_perps += 1
        contracts[sym] = {
            "status": entry.get("status"),
            "contractType": entry.get("contractType"),
            "baseAsset": entry.get("baseAsset"),
            "quoteAsset": entry.get("quoteAsset"),
            "marginAsset": entry.get("marginAsset"),
            "onboardDate": entry.get("onboardDate"),
            "deliveryDate": entry.get("deliveryDate"),
            "pricePrecision": entry.get("pricePrecision"),
            "quantityPrecision": entry.get("quantityPrecision"),
            "tickSize": pf.get("tickSize"),
            "stepSize": lf.get("stepSize"),
            "minQty": lf.get("minQty"),
            "maxQty": lf.get("maxQty"),
            "minNotional": nf.get("notional", nf.get("minNotional")),
            "fundingIntervalHours": intervals.get(sym, 8),
            "fundingIntervalSource": "fundingInfo" if sym in intervals else "default-8h",
            "ticker_24h": ticker_map.get(sym),
        }

    # Compare against the most recent prior snapshot (if any) to record PIT lifecycle & rule diffs
    events: list[dict[str, Any]] = []
    prior_snaps = sorted(p for p in roster_dir.glob("roster-*.json.gz") if p.name < snap_path.name)
    if prior_snaps:
        prev_doc = json.loads(gzip.decompress(prior_snaps[-1].read_bytes()).decode("utf-8"))
        prev_contracts = prev_doc.get("contracts") or {}
        prev_date = prev_doc.get("snapshot_date_utc")
        tracked_rule_fields = ("status", "tickSize", "stepSize", "minNotional", "fundingIntervalHours", "contractType")
        for sym in sorted(set(contracts) | set(prev_contracts)):
            cur_c = contracts.get(sym)
            prv_c = prev_contracts.get(sym)
            if prv_c is None and cur_c is not None:
                events.append({
                    "event_type": "CONTRACT_ADDED",
                    "symbol": sym,
                    "snapshot_date_utc": today.isoformat(),
                    "prev_snapshot_date_utc": prev_date,
                    "captured_at_utc": captured_at,
                    "new_status": cur_c.get("status"),
                    "contractType": cur_c.get("contractType"),
                    "onboardDate": cur_c.get("onboardDate"),
                    "confidence": "AUTHORITATIVE_OBSERVED",
                })
            elif prv_c is not None and cur_c is None:
                events.append({
                    "event_type": "CONTRACT_REMOVED_FROM_EXCHANGEINFO",
                    "symbol": sym,
                    "snapshot_date_utc": today.isoformat(),
                    "prev_snapshot_date_utc": prev_date,
                    "captured_at_utc": captured_at,
                    "prev_status": prv_c.get("status"),
                    "confidence": "AUTHORITATIVE_OBSERVED",
                })
            elif prv_c is not None and cur_c is not None:
                changes = {
                    f: {"before": prv_c.get(f), "after": cur_c.get(f)}
                    for f in tracked_rule_fields
                    if prv_c.get(f) != cur_c.get(f)
                }
                if changes:
                    events.append({
                        "event_type": "STATUS_CHANGE" if "status" in changes else "RULE_CHANGE",
                        "symbol": sym,
                        "snapshot_date_utc": today.isoformat(),
                        "prev_snapshot_date_utc": prev_date,
                        "captured_at_utc": captured_at,
                        "changes": changes,
                        "confidence": "AUTHORITATIVE_OBSERVED",
                    })

    payload = {
        "schema_version": "sigforge_pit_forward_roster/1",
        "snapshot_date_utc": today.isoformat(),
        "captured_at_utc": captured_at,
        "evidence_confidence": "AUTHORITATIVE_OBSERVED",
        "holdout_isolated": True,
        "holdout_cutoff_utc": f"{HOLDOUT_CUTOFF_ISO}T00:00:00Z",
        "sources": {
            "exchangeInfo": f"{FAPI_BASE}/fapi/v1/exchangeInfo",
            "fundingInfo": f"{FAPI_BASE}/fapi/v1/fundingInfo",
            "ticker24hr": ticker_source,
        },
        "total_symbols": len(contracts),
        "trading_usdt_perpetuals": trading_usdt_perps,
        "events_detected_vs_prior": len(events),
        "contracts": contracts,
    }
    gz_bytes = gzip.compress((json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"), mtime=0)
    tmp_path = snap_path.with_suffix(".gz.tmp")
    tmp_path.write_bytes(gz_bytes)
    tmp_path.replace(snap_path)
    sha = hashlib.sha256(gz_bytes).hexdigest()

    if events:
        with (roster_dir / "universe_events.ndjson").open("a", encoding="utf-8") as fh:
            for ev in events:
                fh.write(json.dumps(ev, ensure_ascii=False, sort_keys=True) + "\n")

    conn.execute(
        "INSERT OR IGNORE INTO pit_roster_snapshots "
        "(snapshot_date, captured_at_utc, total_symbols, trading_usdt_perpetuals, events_detected, sha256, file_relpath) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (today.isoformat(), captured_at, len(contracts), trading_usdt_perps, len(events), sha, rel),
    )
    conn.commit()
    return {
        "snapshot_date": today.isoformat(),
        "total_symbols": len(contracts),
        "trading_usdt_perpetuals": trading_usdt_perps,
        "events_detected": len(events),
        "sha256": sha,
        "file": rel,
        "immutable_reused": False,
    }


def _sync_funding(
    conn: sqlite3.Connection,
    sym_cache: dict[str, int],
    symbols: list[str],
    intervals: dict[str, int],
    start_date: date,
) -> dict[str, Any]:
    start_floor_ms = int(datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc).timestamp() * 1000)
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    rows_stored = 0
    errors: list[str] = []
    for sym in symbols:
        sid = _symbol_id(conn, sym_cache, sym)
        last_ts = conn.execute("SELECT MAX(funding_time) FROM funding_rates WHERE symbol_id = ?", (sid,)).fetchone()[0]
        cursor = max(start_floor_ms, int(last_ts) + 1) if last_ts is not None else start_floor_ms
        iv_h = intervals.get(sym, 8)
        while cursor < now_ms:
            q = urllib.parse.urlencode({"symbol": sym, "startTime": cursor, "endTime": now_ms, "limit": 1000})
            try:
                batch = _get_json(f"{FAPI_BASE}/fapi/v1/fundingRate?{q}")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{sym}:{type(exc).__name__}")
                break
            if not isinstance(batch, list) or not batch:
                break
            to_insert = []
            max_ft = cursor
            for row in batch:
                try:
                    ft = int(row["fundingTime"])
                    fr = float(row["fundingRate"])
                    mp_raw = row.get("markPrice")
                    mp = float(mp_raw) if (mp_raw not in (None, "")) else None
                    if math.isfinite(fr):
                        to_insert.append((sid, ft, fr, mp if (mp is not None and math.isfinite(mp)) else None, iv_h))
                        if ft > max_ft:
                            max_ft = ft
                except (KeyError, TypeError, ValueError):
                    continue
            if to_insert:
                conn.executemany(
                    "INSERT OR IGNORE INTO funding_rates "
                    "(symbol_id, funding_time, funding_rate, mark_price, funding_interval_hours) VALUES (?, ?, ?, ?, ?)",
                    to_insert,
                )
                conn.commit()
                rows_stored += len(to_insert)
            if len(batch) < 1000 or max_ft < cursor:
                break
            cursor = max_ft + 1
            time.sleep(0.05)
    return {"rows_inserted_attempted": rows_stored, "errors": errors[:20]}


def _sync_mark_1h(
    conn: sqlite3.Connection,
    sym_cache: dict[str, int],
    symbols: list[str],
    days: list[date],
    out_dir: Path,
    min_free_gb: float,
) -> dict[str, Any]:
    stored_files = {
        (str(r[0]), str(r[1]))
        for r in conn.execute("SELECT symbol, period FROM files WHERE dataset = 'mark_1h' AND sha256 IS NOT NULL").fetchall()
    }
    fetched = skipped = missing = errors = rows = 0
    for sym in symbols:
        if shutil.disk_usage(out_dir).free / (1024 ** 3) < min_free_gb:
            break
        sid = _symbol_id(conn, sym_cache, sym)
        for d in days:
            ds = d.isoformat()
            if (sym, ds) in stored_files:
                skipped += 1
                continue
            url = f"{VISION_MARK_DAILY_BASE}/{sym}/1h/{sym}-1h-{ds}.zip"
            try:
                zbytes = verified_zip(http_get, url)
            except FileMissing:
                missing += 1
                continue
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            sha = hashlib.sha256(zbytes).hexdigest()
            parsed = parse_klines_1m(zbytes, sym, include_taker_buy=False)
            good = [
                (sid, r[1], r[2], r[3], r[4], r[5])
                for r in parsed
                if r[1] % 3_600_000 == 0 and min(r[2], r[3], r[4], r[5]) > 0
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO mark_klines_1h (symbol_id, ts, open, high, low, close) VALUES (?, ?, ?, ?, ?, ?)",
                good,
            )
            conn.execute(
                "INSERT OR REPLACE INTO files (dataset, symbol, period, sha256, rows, stored) VALUES ('mark_1h', ?, ?, ?, ?, ?)",
                (sym, ds, sha, len(parsed), len(good)),
            )
            conn.commit()
            stored_files.add((sym, ds))
            fetched += 1
            rows += len(good)
    return {"files_fetched": fetched, "files_skipped": skipped, "files_missing": missing, "files_error": errors, "rows_stored": rows}


def _sync_minute_cvd(
    conn: sqlite3.Connection,
    sym_cache: dict[str, int],
    symbols: list[str],
    days: list[date],
    out_dir: Path,
    min_free_gb: float,
) -> dict[str, Any]:
    stored_files = {
        (str(r[0]), str(r[1]))
        for r in conn.execute("SELECT symbol, period FROM files WHERE dataset = 'minute_cvd' AND sha256 IS NOT NULL").fetchall()
    }
    fetched = skipped = missing = errors = rows = 0
    for sym in symbols:
        if shutil.disk_usage(out_dir).free / (1024 ** 3) < min_free_gb:
            break
        sid = _symbol_id(conn, sym_cache, sym)
        for d in days:
            ds = d.isoformat()
            if (sym, ds) in stored_files:
                skipped += 1
                continue
            url = f"{VISION_KLINE_DAILY_BASE}/{sym}/1m/{sym}-1m-{ds}.zip"
            try:
                zbytes = verified_zip(http_get, url)
            except FileMissing:
                missing += 1
                continue
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            sha = hashlib.sha256(zbytes).hexdigest()
            parsed = parse_klines_1m(zbytes, sym, include_taker_buy=True)
            good = []
            for r in parsed:
                if len(r) < 9 or r[8] is None or r[1] % 60_000 != 0:
                    continue
                vol, tbv = float(r[6]), float(r[8])
                if not (math.isfinite(vol) and math.isfinite(tbv)) or vol < 0 or tbv < 0:
                    continue
                good.append((sid, int(r[1]), vol, tbv, 2.0 * tbv - vol))
            conn.executemany(
                "INSERT OR IGNORE INTO minute_cvd (symbol_id, ts, volume, taker_buy_volume, cvd_delta) VALUES (?, ?, ?, ?, ?)",
                good,
            )
            conn.execute(
                "INSERT OR REPLACE INTO files (dataset, symbol, period, sha256, rows, stored) VALUES ('minute_cvd', ?, ?, ?, ?, ?)",
                (sym, ds, sha, len(parsed), len(good)),
            )
            conn.commit()
            stored_files.add((sym, ds))
            fetched += 1
            rows += len(good)
    return {
        "files_fetched": fetched,
        "files_skipped": skipped,
        "files_missing": missing,
        "files_error": errors,
        "rows_stored": rows,
        "cvd_provenance": "MINUTE_AGGREGATED_NOT_TICK_ORDER",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", default="/data/sigforge/research/forward_aux")
    parser.add_argument("--research-data-dir", default="/data/sigforge/research")
    parser.add_argument("--symbols", default="", help="Optional comma-separated symbol override")
    parser.add_argument("--start", default=HOLDOUT_CUTOFF_ISO, help="Start UTC date for incremental backfill (default: 2026-12-01)")
    parser.add_argument("--lookback-days", type=int, default=7, help="Daily lookback window for Vision mark/CVD sync (0 = from --start)")
    parser.add_argument("--skip-cvd", action="store_true", help="Skip 1m CVD sync")
    parser.add_argument("--min-free-gb", type=float, default=10.0)
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    research_dir = Path(args.research_data_dir) if args.research_data_dir else None

    with _exclusive_lock(out_dir / ".sync_forward_aux.lock") as locked:
        if not locked:
            print("[SKIP] Another sync_forward_aux process holds the lock.", flush=True)
            return 0
        if _active_research_run(research_dir) is not None:
            print("[DEFER] Active heavy research run detected; deferring forward_aux sync.", flush=True)
            return 0
        if shutil.disk_usage(out_dir).free / (1024 ** 3) < args.min_free_gb:
            print("[STOP] Free disk below --min-free-gb threshold.", flush=True)
            return 0

        explicit = [s for s in args.symbols.split(",") if s.strip()] if args.symbols else None
        symbols = _resolve_symbols(research_dir, explicit)
        today = datetime.now(timezone.utc).date()
        yesterday = today - timedelta(days=1)
        start_date = date.fromisoformat(args.start)
        vision_start = max(start_date, yesterday - timedelta(days=args.lookback_days - 1)) if args.lookback_days > 0 else start_date
        days = days_between(vision_start, yesterday) if vision_start <= yesterday else []

        db_path = out_dir / "forward_aux.db"
        conn = open_db(db_path, AUX_SCHEMA)
        sym_cache = {str(r[1]): int(r[0]) for r in conn.execute("SELECT id, symbol FROM symbols").fetchall()}

        intervals, rules_rep, exchange_info = _sync_contract_rules(conn, out_dir, symbols, today)
        pit_roster_rep = _sync_full_pit_roster(conn, out_dir, exchange_info, intervals, today)
        funding_rep = _sync_funding(conn, sym_cache, symbols, intervals, start_date)
        mark_rep = _sync_mark_1h(conn, sym_cache, symbols, days, out_dir, args.min_free_gb)
        cvd_rep = (
            {"skipped": True}
            if args.skip_cvd
            else _sync_minute_cvd(conn, sym_cache, symbols, days, out_dir, args.min_free_gb)
        )
        conn.close()

        summary = {
            "schema_version": "sigforge_forward_aux_sync/2",
            "updated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "holdout_isolated": True,
            "holdout_cutoff_utc": f"{HOLDOUT_CUTOFF_ISO}T00:00:00Z",
            "exploratory_tuning_forbidden": True,
            "symbols_count": len(symbols),
            "symbols": symbols,
            "db_path": str(db_path),
            "db_size_mb": round(db_path.stat().st_size / (1024 ** 2), 2) if db_path.exists() else 0.0,
            "contract_rules": rules_rep,
            "pit_roster": pit_roster_rep,
            "funding": funding_rep,
            "mark_1h": mark_rep,
            "minute_cvd": cvd_rep,
        }
        (out_dir / "sync_report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        with (out_dir / "sync_history.ndjson").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(summary, ensure_ascii=False) + "\n")
        print(json.dumps({k: summary[k] for k in ("updated_at_utc", "symbols_count", "db_size_mb", "contract_rules", "pit_roster", "funding", "mark_1h", "minute_cvd")}, ensure_ascii=False), flush=True)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
