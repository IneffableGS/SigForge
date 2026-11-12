"""Download the open / high / low / volume columns of the daily perpetual bars (HG-RESEARCH-AUTHORING-1111,
CHG-2026-11-072). Resumable; research data only.

For every symbol that is ever a member of the research universe (or every symbol of the close store with
``--all-symbols``) and every day the close store ``<data>/research/universe100/perp_daily.db`` has a bar for:

1. the monthly 1d file of Binance Data Vision (sha256 checked against its ``.CHECKSUM``);
2. for days a monthly file does not give, the daily 1d file;
3. for days neither gives (Data Vision never published a few days), one public REST ``klines`` request per day.

A row is stored in ``perp_daily_ohlc.db`` only if its close and quote volume equal the close store's bar
(``vision_daily_ohlc.consistent_rows``). Every file asked for is recorded, so a second run asks only for what is
still missing. Nothing in the close store is changed.

Usage:
    python scripts/research/download_daily_ohlc.py [--data-dir data] [--workers 6] [--all-symbols] [--limit N]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members
from sigforge.layer1_data.sources import vision_daily_ohlc as vo
from sigforge.layer1_data.sources.binance_vision import kline_file_url
from sigforge.layer1_data.sources.vision_download import download, http_get, open_db

OUT = Path("research") / "universe100"
FAPI = "https://fapi.binance.com"
REST_WORKERS = 4  # klines weight 1 per request; the IP limit is 2400 weight / minute
RATE_LIMITED = (418, 429)
Get = Callable[[str], tuple[int, bytes]]


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def load_bars(path: Path, symbols: list[str] | None) -> dict[str, dict[str, tuple[float, float]]]:
    """symbol -> day -> (close, quote_volume) of the close store."""
    bars: dict[str, dict[str, tuple[float, float]]] = {}
    wanted = set(symbols) if symbols is not None else None
    with closing(_ro(path)) as conn:
        for sym, day, close, quote in conn.execute("SELECT symbol, day, close, quote_volume FROM daily_bars"):
            if (wanted is None or sym in wanted) and close:
                bars.setdefault(sym, {})[day] = (float(close), float(quote or 0.0))
    return bars


def run(data_dir: Path, *, workers: int, all_symbols: bool = False, limit: int | None = None,
        get: Get = http_get, rest: bool = True) -> dict:
    out = data_dir / OUT
    started = datetime.now(timezone.utc)
    members = None
    if not all_symbols:
        contract = research_members(load_index_contract(data_dir / RESEARCH_CONTRACT_RELPATH))
        members = sorted({s for syms in contract.values() for s in syms})
    bars = load_bars(out / "perp_daily.db", members)
    symbols = sorted(bars)[:limit] if limit else sorted(bars)
    store = open_db(out / vo.OHLC_DB, vo.OHLC_SCHEMA)
    report: dict = {"started_utc": started.isoformat(), "symbols": len(symbols), "steps": {}}

    def have_days() -> dict[str, set[str]]:
        found: dict[str, set[str]] = {}
        for sym, day in store.execute("SELECT symbol, day FROM daily_ohlc"):
            found.setdefault(sym, set()).add(day)
        return found

    def asked(kind: str) -> set[tuple[str, str]]:
        return {(s, p) for s, p in store.execute("SELECT symbol, period FROM files WHERE kind = ?", (kind,))}

    def save(kind: str, parse):
        def _save(key, body):
            rows = parse(body, key)
            kept, dropped = vo.consistent_rows(rows, bars[key[0]])
            store.executemany("INSERT OR REPLACE INTO daily_ohlc VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", kept)
            store.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (kind, key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows), len(kept), dropped))
            store.commit()
        return _save

    def note_missing(kind: str, missing: list) -> None:
        store.executemany("INSERT OR IGNORE INTO files VALUES (?, ?, ?, NULL, 0, 0, 0)", [(kind, s, p) for s, p in missing])
        store.commit()

    def zip_rows(body, key):
        return vo.parse_klines_1d_ohlc(body, key[0])

    # 1. monthly files for every symbol-month the close store has bars in
    done = asked(vo.KIND_MONTHLY)
    jobs = {kline_file_url("um", s, "1d", m): (s, m) for s in symbols for m in vo.months_of(bars[s])
            if (s, m) not in done}
    step = download(jobs, workers, save(vo.KIND_MONTHLY, zip_rows), "ohlc monthly", get)
    note_missing(vo.KIND_MONTHLY, step["missing"])
    report["steps"]["monthly"] = {"files": len(jobs), "missing": len(step["missing"]), "errors": len(step["errors"])}

    # 2. daily files for the days the monthly files did not give
    have, done = have_days(), asked(vo.KIND_DAILY)
    jobs = {kline_file_url("um", s, "1d", d): (s, d) for s in symbols for d in bars[s]
            if d not in have.get(s, ()) and (s, d) not in done}
    step = download(jobs, workers, save(vo.KIND_DAILY, zip_rows), "ohlc daily", get)
    note_missing(vo.KIND_DAILY, step["missing"])
    report["steps"]["daily"] = {"files": len(jobs), "missing": len(step["missing"]), "errors": len(step["errors"])}

    # 3. public REST for the days Data Vision does not have, one request per day, asked once
    have, done = have_days(), asked(vo.KIND_REST)
    gaps = [(s, d) for s in symbols for d in sorted(bars[s]) if d not in have.get(s, ()) and (s, d) not in done]
    rest_report = {"days": len(gaps), "stored": 0, "not_served": 0, "errors": 0, "rate_limited": False,
                   "skipped": None}
    file_errors = report["steps"]["monthly"]["errors"] + report["steps"]["daily"]["errors"]
    if file_errors:  # files failed to download: their days are not gaps, so REST is not asked for them
        rest_report["skipped"] = f"{file_errors} file downloads failed; run again before asking REST"
    elif rest and gaps:
        def fetch(key):
            t = vo.day_start_ms(key[1])
            try:
                return key, *get(f"{FAPI}/fapi/v1/klines?symbol={key[0]}&interval=1d&startTime={t}&limit=1")
            except Exception as exc:  # noqa: BLE001 - recorded as an error, asked again by the next run
                return key, 0, str(exc).encode()

        with ThreadPoolExecutor(max_workers=REST_WORKERS) as pool:
            for key, status, body in pool.map(fetch, gaps):
                if status in RATE_LIMITED:
                    rest_report["rate_limited"] = True  # stop asking: the next run continues
                    break
                if status != 200:
                    rest_report["errors"] += 1
                    continue
                rows = vo.parse_rest_klines_ohlc(body, key[0], [key[1]])
                kept, dropped = vo.consistent_rows(rows, bars[key[0]])
                store.executemany("INSERT OR REPLACE INTO daily_ohlc VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", kept)
                store.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?, ?, ?)",
                              (vo.KIND_REST, key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows), len(kept), dropped))
                rest_report["stored" if kept else "not_served"] += 1
            store.commit()
    report["steps"]["rest"] = rest_report

    have = have_days()
    wanted = sum(len(bars[s]) for s in symbols)
    stored = sum(len(have.get(s, set()) & set(bars[s])) for s in symbols)
    differing = store.execute("SELECT COALESCE(SUM(differing), 0) FROM files").fetchone()[0]
    report.update(finished_utc=datetime.now(timezone.utc).isoformat(), bars_in_close_store=wanted, bars_stored=stored,
                  coverage=stored / wanted if wanted else None, rows_left_out_as_differing=int(differing),
                  store=(out / vo.OHLC_DB).as_posix())
    store.close()
    (out / "ohlc_status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--all-symbols", action="store_true", help="every symbol of the close store, not only members")
    parser.add_argument("--limit", type=int, default=None, help="only the first N symbols (a trial run)")
    args = parser.parse_args(argv)
    from sigforge.core.config.proxy import apply_data_proxy
    from sigforge.core.config.settings import load_sigforge_settings

    apply_data_proxy(load_sigforge_settings("config"))
    report = run(Path(args.data_dir), workers=args.workers, all_symbols=args.all_symbols, limit=args.limit)
    print(json.dumps({k: v for k, v in report.items() if k != "steps"}, ensure_ascii=False))
    print(json.dumps(report["steps"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
