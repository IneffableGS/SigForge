"""Download the historical holdout data of two-stage batch 1 (CHG-2026-11-015). DATA ONLY.

Computes no return, factor value or statistic: the holdout is evaluated once, after the
preregistration is locked (``holdout_stage_run.py``). Every zip is checked against its
``.CHECKSUM``; every step is resumable (files already stored are skipped).

Writes under ``<data>/research/holdout/``:

1. ``perp_daily.db`` - USDT-M perpetual 1d bars (close, quote volume) 2020-01..2025-09 for
   every USDT perpetual in the Data Vision bucket, including delisted and renamed ones; days
   missing from a truncated monthly file are filled from the daily files;
2. ``index_history.json`` - the holdout perpetual index, monthly 2020-09..2025-09: the crypto
   20 rule (``layer0_universe.crypto_index.IndexRule``) on perpetual quote volume, listing day =
   first monthly file in the bucket;
3. ``funding.db`` (``funding_rates`` as in ``derivatives_history.db``) and ``vision.db``
   (``metrics_5m``): exactly the files the batch units read (``holdout_units.required_*``);
4. ``integrity.json`` - missing files, metrics coverage, duplicate rows, bar gaps of members.

Usage:
    python scripts/research/holdout_backfill.py [--data-dir data] [--workers 8]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.crypto_index import IndexRule, build_index_history, index_fingerprint, index_payload
from sigforge.layer0_universe.pit_membership import eligible_symbol
from sigforge.layer1_data.sources.binance_vision import (
    LISTING_URL,
    FileMissing,
    VisionStore,
    daily_kline_url,
    file_url,
    list_vision_symbols,
    monthly_file_url,
    parse_funding_rates,
    parse_klines_1d,
    parse_metrics,
    verified_zip,
)
from sigforge.layer7_evolution.research.holdout_units import (
    HOLDOUT_UNITS,
    required_funding_months,
    required_metrics_days,
)

FIRST_BAR_MONTH, LAST_MONTH = "2020-01", "2025-09"
FIRST_INDEX_MONTH = "2020-09"
CONTRACT = "holdout_perp_index20_v1"
PERP = re.compile(r"^[A-Z0-9]+USDT$")


def http_get(url: str) -> tuple[int, bytes]:
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=60) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return 404, b""
            if attempt == 5:
                return exc.code, b""
        except Exception:  # noqa: BLE001 - flaky proxy; give up after six tries
            if attempt == 5:
                raise
        time.sleep(2 + 3 * attempt)
    raise AssertionError("unreachable")


def months(first: str, last: str) -> list[str]:
    out, y, m = [], int(first[:4]), int(first[5:7])
    while f"{y}-{m:02d}" <= last:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def list_keys(prefix: str) -> list[str]:
    keys: list[str] = []
    marker = ""
    while True:
        status, body = http_get(f"{LISTING_URL}?prefix={prefix}" + (f"&marker={marker}" if marker else ""))
        if status != 200:
            raise OSError(f"HTTP {status} listing {prefix}")
        text = body.decode("utf-8")
        page = re.findall(r"<Key>([^<]+)</Key>", text)
        keys.extend(page)
        if "<IsTruncated>true</IsTruncated>" not in text or not page:
            return keys
        marker = page[-1]


def _db(path: Path, schema: str) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(schema)
    return conn


BARS_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL, PRIMARY KEY (symbol, day));
CREATE TABLE IF NOT EXISTS listing (symbol TEXT PRIMARY KEY, first_month TEXT, months TEXT);
CREATE TABLE IF NOT EXISTS files (kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, PRIMARY KEY (kind, symbol, period));
"""
FUNDING_SCHEMA = """
CREATE TABLE IF NOT EXISTS funding_rates (symbol TEXT, funding_time INTEGER, payload TEXT, PRIMARY KEY (symbol, funding_time));
CREATE TABLE IF NOT EXISTS files (kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, PRIMARY KEY (kind, symbol, period));
"""


def _fetch(url: str) -> tuple[str, bytes | None, str | None]:
    try:
        return url, verified_zip(http_get, url), None
    except FileMissing:
        return url, None, "MISSING"
    except Exception as exc:  # noqa: BLE001 - recorded per file
        return url, None, f"{type(exc).__name__}: {exc}"[:300]


def download(jobs: dict[str, tuple], workers: int, save, label: str) -> dict[str, list]:
    """jobs: url -> key; save(key, body) stores one verified file. Returns missing / error lists."""
    report: dict[str, list] = {"missing": [], "errors": []}
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_fetch, url) for url in jobs]
        for fut in as_completed(futures):
            url, body, err = fut.result()
            if err == "MISSING":
                report["missing"].append(list(jobs[url]))
            elif err:
                report["errors"].append([*jobs[url], err])
            else:
                save(jobs[url], body)
            done += 1
            if done % 2000 == 0:
                print(f"{label}: {done}/{len(jobs)}", flush=True)
    print(f"{label}: {done}/{len(jobs)} done, {len(report['missing'])} missing, {len(report['errors'])} errors",
          flush=True)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    out = Path(args.data_dir) / "research" / "holdout"
    out.mkdir(parents=True, exist_ok=True)
    apply_data_proxy(load_sigforge_settings("config"))
    started = datetime.now(timezone.utc)
    integrity: dict = {"started_utc": started.isoformat(), "steps": {}}

    # 1. every USDT perpetual in the bucket and its monthly 1d files
    bars = _db(out / "perp_daily.db", BARS_SCHEMA)
    listed = {s: json.loads(m) for s, m in bars.execute("SELECT symbol, months FROM listing")}
    symbols = [s for s in list_vision_symbols(http_get, "data/futures/um/monthly/klines/")
               if PERP.match(s) and eligible_symbol(s)]
    todo = [s for s in symbols if s not in listed]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for sym, keys in zip(todo, pool.map(lambda s: list_keys(f"data/futures/um/monthly/klines/{s}/1d/"), todo)):
            found = sorted(k[-11:-4] for k in keys if k.endswith(".zip"))
            if found:
                bars.execute("INSERT OR REPLACE INTO listing VALUES (?, ?, ?)", (sym, found[0], json.dumps(found)))
                listed[sym] = found
    bars.commit()
    wanted = set(months(FIRST_BAR_MONTH, LAST_MONTH))
    have = {(s, p) for s, p in bars.execute("SELECT symbol, period FROM files WHERE kind = 'klines'")}
    jobs = {monthly_file_url("klines", s, m): (s, m) for s, ms in listed.items() for m in ms
            if m in wanted and (s, m) not in have}

    def save_bars(key, body):
        rows = parse_klines_1d(body, key[0])
        bars.executemany("INSERT OR REPLACE INTO daily_bars VALUES (?, ?, ?, ?)", rows)
        bars.execute("INSERT OR REPLACE INTO files VALUES ('klines', ?, ?, ?, ?)",
                     (key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows)))
        bars.commit()

    integrity["steps"]["klines"] = {"symbols": len(listed), **download(jobs, args.workers, save_bars, "klines")}

    # 1b. days missing inside a symbol's range (some monthly files are truncated, e.g. 2022-02 ends on the
    # 25th for ~48 perpetuals) from the daily files; a day without a daily file stays missing
    have_days: dict[str, set[str]] = {}
    for sym, day in bars.execute("SELECT symbol, day FROM daily_bars"):
        have_days.setdefault(sym, set()).add(day)
    jobs = {}
    for sym, days_ in have_days.items():
        lo, hi = date.fromisoformat(min(days_)), date.fromisoformat(max(days_))
        for i in range((hi - lo).days + 1):
            day = (lo + timedelta(days=i)).isoformat()
            if day not in days_:
                jobs[daily_kline_url(sym, date.fromisoformat(day))] = (sym, day)

    def save_daily_bar(key, body):
        rows = parse_klines_1d(body, key[0])
        bars.executemany("INSERT OR REPLACE INTO daily_bars VALUES (?, ?, ?, ?)", rows)
        bars.execute("INSERT OR REPLACE INTO files VALUES ('klines_daily', ?, ?, ?, ?)",
                     (key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows)))
        bars.commit()

    integrity["steps"]["kline_gaps"] = {"days": len(jobs),
                                        **download(jobs, args.workers, save_daily_bar, "kline gaps")}

    # 2. the holdout perpetual index
    volume: dict[str, dict[str, float]] = {}
    close: dict[str, dict[str, float]] = {}
    for sym, day, c, qv in bars.execute("SELECT symbol, day, close, quote_volume FROM daily_bars"):
        volume.setdefault(sym, {})[day] = qv
        close.setdefault(sym, {})[day] = c
    first_day = {s: f"{ms[0]}-01" for s, ms in listed.items()}
    rule = IndexRule()
    history = build_index_history(months(FIRST_INDEX_MONTH, LAST_MONTH), volume, first_day, first_day,
                                  rule=rule, daily_close=close)
    index = {"contract": CONTRACT, **index_payload(history, rule), "fingerprint": index_fingerprint(history, rule),
             "generated_at": started.isoformat(),
             "sources": {"bars": "data.binance.vision futures/um monthly klines 1d (quote volume, close)",
                         "listing": "first monthly file in the bucket", "symbols": len(listed)},
             "limitations": [
                 "ranked by USDT-M perpetual quote volume (the production index ranks spot quote volume)",
                 "listing day = first day of the first monthly file in the bucket",
                 "a ticker reused for a different asset is one symbol; the 95% completeness of the "
                 "90-day volume window keeps it out for about 90 days after a long gap",
             ]}
    (out / "index_history.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    index_months = {m.month: m.members for m in history}
    integrity["steps"]["index"] = {"months": len(history), "fingerprint": index["fingerprint"],
                                   "underfilled": [m.month for m in history if m.flags],
                                   "distinct_members": len({s for m in history for s in m.members})}

    # 3. funding and metrics files the units read
    funding = _db(out / "funding.db", FUNDING_SCHEMA)
    have = {(s, p) for s, p in funding.execute("SELECT symbol, period FROM files")}
    need = set().union(*(required_funding_months(u, index_months) for u in HOLDOUT_UNITS))
    jobs = {monthly_file_url("fundingRate", s, m): (s, m) for s, m in sorted(need) if (s, m) not in have}

    def save_funding(key, body):
        rows = parse_funding_rates(body, key[0])
        funding.executemany("INSERT OR REPLACE INTO funding_rates VALUES (?, ?, ?)",
                            [(s, t, json.dumps({"fundingRate": repr(r), "source": "data.binance.vision"}))
                             for s, t, r in rows])
        funding.execute("INSERT OR REPLACE INTO files VALUES ('fundingRate', ?, ?, ?, ?)",
                        (key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows)))
        funding.commit()

    integrity["steps"]["funding"] = {"files": len(need), **download(jobs, args.workers, save_funding, "funding")}

    store = VisionStore(out / "vision.db")
    with sqlite3.connect(store.path) as conn:
        have = {(s, d) for s, d in conn.execute("SELECT symbol, day FROM files WHERE kind = 'metrics'")}
    need_days = set().union(*(required_metrics_days(u, index_months) for u in HOLDOUT_UNITS))
    jobs = {file_url("metrics", s, d): (s, d.isoformat()) for s, d in sorted(need_days)
            if (s, d.isoformat()) not in have}
    duplicates: Counter = Counter()

    def save_metrics(key, body):
        rows = parse_metrics(body, key[0])
        stamps = Counter(r[1] for r in rows)
        conflicting = sum(1 for ts, n in stamps.items() if n > 1 and len({r[2:] for r in rows if r[1] == ts}) > 1)
        if conflicting:
            duplicates[key[0]] += conflicting
        store.save("metrics", key[0], date.fromisoformat(key[1]), hashlib.sha256(body).hexdigest(), rows)

    integrity["steps"]["metrics"] = {"files": len(need_days),
                                     **download(jobs, args.workers, save_metrics, "metrics"),
                                     "conflicting_duplicate_timestamps": dict(duplicates)}

    # 4. integrity: metrics coverage and member bar gaps (no returns, no factor values)
    with sqlite3.connect(store.path) as conn:
        per_day = {(s, d): n for s, d, n in conn.execute(
            "SELECT symbol, date(ts_ms / 1000 - 300, 'unixepoch'), COUNT(*) FROM metrics_5m GROUP BY 1, 2")}
    thin = sorted(f"{s} {d.isoformat()}" for s, d in need_days if per_day.get((s, d.isoformat()), 0) < 144)
    integrity["metrics_coverage"] = {"needed_days": len(need_days), "days_below_50pct": len(thin),
                                     "examples": thin[:50]}
    gaps = []
    for month, members in index_months.items():
        start = date.fromisoformat(f"{month}-01")
        end = (start + timedelta(days=32)).replace(day=1)
        for s in members:
            missing = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days)
                       if (start + timedelta(days=i)).isoformat() not in close.get(s, {})]
            if missing:
                gaps.append({"symbol": s, "month": month, "missing_days": len(missing)})
    integrity["member_bar_gaps"] = gaps
    integrity["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (out / "integrity.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in integrity.items() if k != "member_bar_gaps"}, indent=2)[:4000])
    errors = sum(len(step.get("errors", [])) for step in integrity["steps"].values())
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
