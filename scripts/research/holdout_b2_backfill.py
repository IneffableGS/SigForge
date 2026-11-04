"""Download the historical bars of two-stage batch 2, HO-TAKER-4H (CHG-2026-11-015). DATA ONLY.

Computes no factor value, return or statistic. Every zip is checked against its ``.CHECKSUM``;
resumable. Writes ``<data>/research/holdout_b2/bars_4h.db`` (``bars_4h``: market ``um`` / ``spot``,
close, volume, taker buy volume per 4h bar; ``files``: one row per verified file) and
``integrity.json`` (missing bars per market and symbol).

The 20 universe v2 symbols, monthly 4h files 2019-12..2025-09 of Binance USD-M perpetuals (taker
volume) and spot (returns). Bars missing inside a symbol's range (some monthly files are
truncated, e.g. 2022-02 ends on the 25th) are filled from the daily files.

Usage:
    python scripts/research/holdout_b2_backfill.py [--data-dir data] [--workers 8]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.sources.binance_vision import kline_file_url, parse_klines
from sigforge.layer7_evolution.research.holdout_taker_4h import BARS_SCHEMA, H4_MS, V2_SYMBOLS

ROOT = Path(__file__).resolve().parents[2]
FIRST_MONTH, LAST_MONTH = "2019-12", "2025-09"
LAST_OPEN_MS = int(datetime(2025, 10, 1, tzinfo=timezone.utc).timestamp() * 1000) - H4_MS
PREFIX = {"um": "data/futures/um/monthly/klines", "spot": "data/spot/monthly/klines"}
FILES_SCHEMA = ("CREATE TABLE IF NOT EXISTS files (kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, "
                "PRIMARY KEY (kind, symbol, period))")


def _b1():
    """HTTP, listing and parallel download helpers of the batch-1 backfill (one implementation)."""
    spec = importlib.util.spec_from_file_location("holdout_backfill", ROOT / "scripts/research/holdout_backfill.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    out = Path(args.data_dir) / "research" / "holdout_b2"
    out.mkdir(parents=True, exist_ok=True)
    apply_data_proxy(load_sigforge_settings("config"))
    b1 = _b1()
    conn = sqlite3.connect(out / "bars_4h.db")
    conn.execute(BARS_SCHEMA)
    conn.execute(FILES_SCHEMA)
    integrity: dict = {"started_utc": datetime.now(timezone.utc).isoformat(), "steps": {}}
    wanted = set(b1.months(FIRST_MONTH, LAST_MONTH))

    def saver(kind: str):
        def save(key, body):
            rows = parse_klines(body, key[1])
            conn.executemany("INSERT OR REPLACE INTO bars_4h VALUES (?, ?, ?, ?, ?, ?)",
                             [(key[0], *r) for r in rows])
            conn.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?)",
                         (kind, key[1], key[2], hashlib.sha256(body).hexdigest(), len(rows)))
            conn.commit()
        return save

    for market in ("um", "spot"):
        kind = f"{market}_4h"
        have = {(s, p) for s, p in conn.execute("SELECT symbol, period FROM files WHERE kind = ?", (kind,))}
        jobs = {}
        for sym in V2_SYMBOLS:
            keys = b1.list_keys(f"{PREFIX[market]}/{sym}/4h/")
            for month in sorted(k[-11:-4] for k in keys if k.endswith(".zip")):
                if month in wanted and (sym, month) not in have:
                    jobs[kline_file_url(market, sym, "4h", month)] = (market, sym, month)
        integrity["steps"][kind] = b1.download(jobs, args.workers, saver(kind), kind)

        # bars missing inside a symbol's range -> that day's daily file
        jobs = {}
        for sym in V2_SYMBOLS:
            opens = sorted(t for (t,) in conn.execute(
                "SELECT open_ms FROM bars_4h WHERE market = ? AND symbol = ?", (market, sym)))
            if not opens:
                continue
            present, days = set(opens), set()
            for t in range(opens[0], min(opens[-1], LAST_OPEN_MS) + 1, H4_MS):
                if t not in present:
                    days.add(datetime.fromtimestamp(t / 1000, tz=timezone.utc).date())
            for day in sorted(days):
                jobs[kline_file_url(market, sym, "4h", day.isoformat())] = (market, sym, day.isoformat())
        integrity["steps"][f"{kind}_gaps"] = {"days": len(jobs),
                                              **b1.download(jobs, args.workers, saver(f"{kind}_daily"), f"{kind} gaps")}

    missing = {}
    for market in ("um", "spot"):
        for sym in V2_SYMBOLS:
            opens = sorted(t for (t,) in conn.execute(
                "SELECT open_ms FROM bars_4h WHERE market = ? AND symbol = ?", (market, sym)))
            if opens:
                expected = (min(opens[-1], LAST_OPEN_MS) - opens[0]) // H4_MS + 1
                missing[f"{market}:{sym}"] = {"first": datetime.fromtimestamp(opens[0] / 1000, tz=timezone.utc)
                                              .isoformat(), "missing_bars": expected - len(set(opens))}
            else:
                missing[f"{market}:{sym}"] = {"first": None, "missing_bars": None}
    integrity["bars"] = missing
    integrity["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (out / "integrity.json").write_text(json.dumps(integrity, indent=2), encoding="utf-8")
    conn.close()
    errors = sum(len(v.get("errors", [])) for v in integrity["steps"].values())
    print(json.dumps({k: {kk: (vv if not isinstance(vv, list) else len(vv)) for kk, vv in v.items()}
                      for k, v in integrity["steps"].items()}, indent=1))
    print(json.dumps(missing, indent=1))
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
