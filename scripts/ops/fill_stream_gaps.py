"""Fill trade data into stream-collector gaps and write the gap report. Data only.

Reads data/market_streams/stream_1s.db (read-only) and writes ONLY
data/market_streams/stream_1s_fill.db (filled trade seconds + fill_log) and
data/market_streams/gap_report.json. Quotes (best bid / ask) cannot be recovered
and are never synthesized.

Exit codes: 0 = all symbols ok, 2 = some failed.

Usage:
    python scripts/ops/fill_stream_gaps.py [--data-dir data] [--max-gaps-per-symbol N]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import sys
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.stream_gap_fill import GapFillStore, fill_all, gap_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--config-dir", default="config")
    parser.add_argument("--max-gaps-per-symbol", type=int, default=None)
    args = parser.parse_args(argv)

    apply_data_proxy(load_sigforge_settings(args.config_dir))
    streams = Path(args.data_dir) / "market_streams"
    stream_db, fill_db = streams / "stream_1s.db", streams / "stream_1s_fill.db"
    if not stream_db.is_file():
        print(f"no stream store at {stream_db}")
        return 0
    with sqlite3.connect(f"file:{stream_db.as_posix()}?mode=ro", uri=True) as conn:
        symbols = [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM stream_1s ORDER BY symbol")]

    results = asyncio.run(fill_all(stream_db=stream_db, fill_db=fill_db, symbols=symbols,
                                   max_gaps_per_symbol=args.max_gaps_per_symbol))
    report = gap_report(stream_db, GapFillStore(fill_db), symbols)
    report["last_fill_run"] = results
    (streams / "gap_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    failed = [r for r in results if "error" in r]
    filled = sum(r.get("gaps_filled", 0) for r in results)
    print(f"symbols={len(symbols)} gaps_filled={filled} failed={len(failed)}")
    for r in failed:
        print(f"  FAIL {r['symbol']}: {r['error']}")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
