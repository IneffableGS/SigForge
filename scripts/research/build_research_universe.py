"""Build the research universe "加密 100" (HG-UNIVERSE-DISCOVERY-1105 item 1, CHG-2026-11-023). DATA ONLY.

Computes no return, factor or statistic. Resumable: stored files are skipped.

1. ``<data>/research/universe100/perp_daily.db`` - USDT-M perpetual 1d bars (close, quote volume) for every
   USDT perpetual in the Data Vision bucket, delisted and renamed ones included. Seeded once, read-only,
   from the holdout store (``research/holdout/perp_daily.db``, 2020-01..2025-09, its file checksums
   copied); later months from the monthly files; the current month from the daily files; days missing
   inside a symbol's range from the daily files.
2. ``<data>/universe/binance_perp_index100_v1.json`` - monthly membership 2020-09..the current month
   (``layer0_universe.research_universe``), fingerprinted. Crypto only: each run stores the public
   ``GET /fapi/v1/exchangeInfo`` classification (``contract_types``, kept for contracts delisted later) and
   excludes ``research_universe.non_crypto_symbols``; with no stored classification at all it refuses to build.
   Past months whose members differ from the previous contract are listed in ``integrity.json``
   (``changed_past_months``, ``research_universe.changed_months``): a forward unit may already have read them.
   Days no Data Vision file has (2026-10-28 is missing from every um 1d file) come from public REST
   ``GET /fapi/v1/klines``, asked once per day (``files`` kind ``klines_rest``); Data Vision rows are never replaced.
3. ``<data>/research/universe100/integrity.json`` - per step: files, missing, errors; members per month.

Usage:
    python scripts/research/build_research_universe.py [--data-dir data] [--workers 8]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.pit_membership import eligible_symbol
from sigforge.layer0_universe.research_universe import (
    RESEARCH_CONTRACT_RELPATH,
    TRADIFI_PERPETUAL_START_MONTH,
    build_research_history,
    changed_months,
    non_crypto_exclusion_months,
    research_members,
    write_research_contract,
)
from sigforge.layer1_data.sources.binance_vision import (
    daily_kline_url,
    list_vision_symbols,
    monthly_file_url,
    parse_klines_1d,
)
from sigforge.layer1_data.sources.research_derivatives import is_settled
from sigforge.layer1_data.sources.vision_download import (
    PERP,
    download,
    http_get,
    list_keys,
    months,
    open_db,
    parse_rest_klines_1d,
    rest_gap_days,
)

FIRST_BAR_MONTH, FIRST_INDEX_MONTH = "2020-01", "2020-09"
OUT = Path("research") / "universe100"
HOLDOUT_BARS = Path("research") / "holdout" / "perp_daily.db"
BARS_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL, PRIMARY KEY (symbol, day));
CREATE TABLE IF NOT EXISTS listing (symbol TEXT PRIMARY KEY, first_month TEXT, months TEXT);
CREATE TABLE IF NOT EXISTS files (kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, PRIMARY KEY (kind, symbol, period));
CREATE TABLE IF NOT EXISTS contract_types (symbol TEXT PRIMARY KEY, contract_type TEXT, underlying_type TEXT, last_seen TEXT);
"""
FAPI = "https://fapi.binance.com"
REST_WORKERS = 4  # klines weight 1 per request; the IP limit is 2400 weight / minute
RATE_LIMITED = (418, 429)


def _seed_from_holdout(bars: sqlite3.Connection, holdout: Path) -> int:
    if bars.execute("SELECT COUNT(*) FROM daily_bars").fetchone()[0] or not holdout.exists():
        return 0
    with closing(sqlite3.connect(f"file:{holdout.as_posix()}?mode=ro", uri=True)) as src:
        for table, width in (("daily_bars", 4), ("listing", 3), ("files", 5)):
            rows = src.execute(f"SELECT * FROM {table}").fetchall()
            bars.executemany(f"INSERT OR IGNORE INTO {table} VALUES ({', '.join('?' * width)})", rows)
    bars.commit()
    return bars.execute("SELECT COUNT(*) FROM daily_bars").fetchone()[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    out = data / OUT
    apply_data_proxy(load_sigforge_settings("config"))
    started = datetime.now(timezone.utc)
    today = started.date()
    this_month, last_full_month = today.strftime("%Y-%m"), (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    integrity: dict = {"started_utc": started.isoformat(), "steps": {}}

    bars = open_db(out / "perp_daily.db", BARS_SCHEMA)
    integrity["steps"]["seed"] = {"rows_from_holdout": _seed_from_holdout(bars, data / HOLDOUT_BARS)}

    # 1. every eligible USDT perpetual in the bucket and its monthly 1d files (re-listed: new months appear)
    symbols = [s for s in list_vision_symbols(http_get, "data/futures/um/monthly/klines/")
               if PERP.match(s) and eligible_symbol(s)]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for sym, keys in zip(symbols, pool.map(lambda s: list_keys(f"data/futures/um/monthly/klines/{s}/1d/"), symbols)):
            found = sorted(k[-11:-4] for k in keys if k.endswith(".zip"))
            if found:
                bars.execute("INSERT OR REPLACE INTO listing VALUES (?, ?, ?)", (sym, found[0], json.dumps(found)))
    bars.commit()
    listed = {s: json.loads(m) for s, m in bars.execute("SELECT symbol, months FROM listing")}
    have = {(s, p) for s, p in bars.execute("SELECT symbol, period FROM files WHERE kind = 'klines'")}
    wanted = set(months(FIRST_BAR_MONTH, last_full_month))
    jobs = {monthly_file_url("klines", s, m): (s, m) for s, ms in listed.items() for m in ms
            if m in wanted and (s, m) not in have}

    def save(kind):
        def _save(key, body):
            rows = parse_klines_1d(body, key[0])
            bars.executemany("INSERT OR REPLACE INTO daily_bars VALUES (?, ?, ?, ?)", rows)
            bars.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?)",
                         (kind, key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows)))
            bars.commit()
        return _save

    integrity["steps"]["klines_monthly"] = {"symbols": len(listed), "files": len(jobs),
                                            **download(jobs, args.workers, save("klines"), "klines monthly")}

    # 2. the current month from the daily files, for symbols trading last month
    active = [s for s, ms in listed.items() if last_full_month in ms]
    have_daily = {(s, p) for s, p in bars.execute("SELECT symbol, period FROM files WHERE kind = 'klines_daily'")}
    days = [today.replace(day=1) + timedelta(days=i) for i in range((today - today.replace(day=1)).days)]
    jobs = {daily_kline_url(s, d): (s, d.isoformat()) for s in active for d in days
            if (s, d.isoformat()) not in have_daily}
    def settle(missing: list) -> int:
        """Daily files still missing after the publication lag are recorded (sha256 NULL), not requested again."""
        rows = [("klines_daily", s, d, None, 0) for s, d in missing if is_settled(d, today)]
        bars.executemany("INSERT OR IGNORE INTO files VALUES (?, ?, ?, ?, ?)", rows)
        bars.commit()
        return len(rows)

    step = download(jobs, args.workers, save("klines_daily"), "klines daily")
    integrity["steps"]["klines_current_month"] = {"symbols": len(active), "files": len(jobs), **step,
                                                  "settled_missing": settle(step["missing"])}

    # 3. days missing inside a symbol's range (truncated monthly files) from the daily files
    have_days: dict[str, set[str]] = {}
    for sym, day in bars.execute("SELECT symbol, day FROM daily_bars"):
        have_days.setdefault(sym, set()).add(day)
    have_daily = {(s, p) for s, p in bars.execute("SELECT symbol, period FROM files WHERE kind = 'klines_daily'")}
    jobs = {}
    for sym, days_ in have_days.items():
        lo, hi = date.fromisoformat(min(days_)), date.fromisoformat(max(days_))
        for i in range((hi - lo).days + 1):
            day = (lo + timedelta(days=i)).isoformat()
            if day not in days_ and (sym, day) not in have_daily:
                jobs[daily_kline_url(sym, date.fromisoformat(day))] = (sym, day)
    step = download(jobs, args.workers, save("klines_daily"), "kline gaps")
    integrity["steps"]["kline_gaps"] = {"days": len(jobs), **step, "settled_missing": settle(step["missing"])}

    # 3b. days Data Vision never published (2026-10-28 is in no um 1d monthly or daily file): public REST klines,
    #     asked once per day; a day REST does not serve either (a delisted contract) is recorded, not asked again
    have_days = {}
    for sym, day in bars.execute("SELECT symbol, day FROM daily_bars"):
        have_days.setdefault(sym, set()).add(day)
    tried = {(s, p) for s, p in bars.execute("SELECT symbol, period FROM files WHERE kind = 'klines_rest'")}
    gaps = [(s, d) for s, ds in rest_gap_days(have_days, tried, today=today).items() for d in ds]
    limited: list[int] = []

    def fetch_bar(key):
        if limited:
            return key, None, b"skipped after a rate-limit response"
        t = int(datetime.fromisoformat(key[1]).replace(tzinfo=timezone.utc).timestamp() * 1000)
        try:
            status, body = http_get(f"{FAPI}/fapi/v1/klines?symbol={key[0]}&interval=1d&startTime={t}&limit=1")
        except Exception as exc:  # noqa: BLE001 - retried on the next run
            return key, None, f"{type(exc).__name__}: {exc}".encode()[:200]
        if status in RATE_LIMITED:
            limited.append(status)
        return key, status, body

    filled, absent, errors = 0, 0, []
    with ThreadPoolExecutor(max_workers=REST_WORKERS) as pool:
        for key, status, body in pool.map(fetch_bar, gaps):
            if status == 200:
                rows = parse_rest_klines_1d(body, key[0], {key[1]})
                bars.executemany("INSERT OR IGNORE INTO daily_bars VALUES (?, ?, ?, ?)", rows)
                bars.execute("INSERT OR REPLACE INTO files VALUES ('klines_rest', ?, ?, ?, ?)",
                             (*key, hashlib.sha256(body).hexdigest() if rows else None, len(rows)))
                filled, absent = filled + bool(rows), absent + (not rows)
            elif status == 400:  # unknown symbol: delisted, REST no longer serves it
                bars.execute("INSERT OR REPLACE INTO files VALUES ('klines_rest', ?, ?, NULL, 0)", key)
                absent += 1
            else:
                errors.append([*key, status if status is not None else body.decode(errors="replace")])
    bars.commit()
    integrity["steps"]["kline_rest_fill"] = {"days": len(gaps), "filled": filled, "absent": absent,
                                             "rate_limited": bool(limited), "errors": errors[:50],
                                             "error_count": len(errors)}

    # 4. crypto only: the exchangeInfo classification (stored, so a contract delisted later stays classified)
    info_error = None
    try:
        status, raw = http_get(f"{FAPI}/fapi/v1/exchangeInfo")
        if status != 200:
            raise OSError(f"HTTP {status}")
        rows = [(x["symbol"], x.get("contractType"), x.get("underlyingType")) for x in json.loads(raw)["symbols"]]
        bars.executemany("INSERT OR REPLACE INTO contract_types VALUES (?, ?, ?, ?)",
                         [(*r, started.isoformat()) for r in rows])
        bars.commit()
    except Exception as exc:  # noqa: BLE001 - the stored classification is used, or the build refuses
        info_error = f"{type(exc).__name__}: {exc}"[:300]
    known = bars.execute("SELECT symbol, contract_type, underlying_type FROM contract_types").fetchall()
    integrity["steps"]["classification"] = {"exchange_info_error": info_error, "classified": len(known)}
    if not known:
        integrity["refused"] = "no exchangeInfo classification stored: TradFi / index perpetuals cannot be excluded"
        (out / "integrity.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
        print(integrity["refused"], file=sys.stderr)
        return 2
    excluded_from = {s: m for s, m in non_crypto_exclusion_months(known).items() if s in listed}
    excluded = set(excluded_from)
    integrity["steps"]["classification"]["excluded_in_bucket"] = sorted(excluded)
    integrity["steps"]["classification"]["tradifi_cutoff_month"] = TRADIFI_PERPETUAL_START_MONTH

    # 5. the research universe
    volume: dict[str, dict[str, float]] = {}
    close: dict[str, dict[str, float]] = {}
    for sym, day, c, qv in bars.execute("SELECT symbol, day, close, quote_volume FROM daily_bars"):
        volume.setdefault(sym, {})[day] = qv
        close.setdefault(sym, {})[day] = c
    first_day = {s: f"{ms[0]}-01" for s, ms in listed.items()}
    history = build_research_history(months(FIRST_INDEX_MONTH, this_month), volume, first_day, close,
                                     excluded_from_month=excluded_from)
    previous, previous_error = {}, None
    if (data / RESEARCH_CONTRACT_RELPATH).exists():
        try:
            previous = research_members(load_index_contract(data / RESEARCH_CONTRACT_RELPATH))
        except Exception as exc:  # noqa: BLE001 - recorded; the rebuilt contract replaces it
            previous_error = f"{type(exc).__name__}: {exc}"[:300]
    changed = changed_months(previous, {m.month: list(m.members) for m in history}, before=this_month)
    body = write_research_contract(
        data / RESEARCH_CONTRACT_RELPATH, history, generated_at=started.isoformat(),
        sources={"bars": "data.binance.vision futures/um klines 1d (quote volume, close); 2020-01..2025-09 seeded "
                         "from research/holdout/perp_daily.db", "listing": "first monthly file in the bucket",
                 "symbols": len(listed),
                 "rest_fill": "fapi/v1/klines 1d for days in no Data Vision file (files kind klines_rest)",
                 "classification": "fapi/v1/exchangeInfo contractType / underlyingType (stored per run); excluded: "
                                   "not a PERPETUAL on a COIN, plus research_universe.DELISTED_INDEX_PERPETUALS",
                 "excluded_non_crypto": sorted(excluded)})
    integrity["steps"]["universe"] = {
        "months": len(history), "fingerprint": body["fingerprint"],
        "underfilled": [m.month for m in history if m.flags],
        "distinct_members": len({s for m in history for s in m.members}),
        # past months whose members differ from the previous contract (forward units may have read them)
        "changed_past_months": changed, "previous_contract_error": previous_error,
        "members_per_month": {m.month: len(m.members) for m in history}}
    integrity["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (out / "integrity.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in integrity["steps"]["universe"].items() if k != "members_per_month"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
