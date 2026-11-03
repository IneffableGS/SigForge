"""Complete R2 probe-day ingestion (idempotent, resumable).

Ensures every (symbol, probe-day) file in the probe manifest is ingested into
the R2 data layer store. Skips days already present (checked at 01:00:00Z of the day,
past the first event). Prints per-day progress.
"""

from __future__ import annotations

import json
import argparse
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer7_evolution.research.book_ticker_providers import (
    BinanceOfficialBookTickerProvider,
)
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore


def main() -> int:
    parser = argparse.ArgumentParser(prog="r2-official-ingest-complete")
    parser.add_argument("--root", default="data/r2_l1_official")
    parser.add_argument("--store", default=None)
    args = parser.parse_args()
    root = Path(args.root)
    store_path = args.store or (root / "r2_l1.db")
    manifest = json.loads(
        (root / "evidence" / "probe_manifest.json").read_text(encoding="utf-8")
    )
    store = MicrostructureStore(store_path)
    days: set[tuple[str, str]] = set()
    for symbol, ts_list in manifest["probes"].items():
        exchange = symbol.replace("/", "")
        for ts in ts_list:
            day = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).strftime(
                "%Y-%m-%d"
            )
            days.add((exchange, day))
    done = 0
    for exchange, day in sorted(days):
        store_symbol = exchange.replace("USDT", "/USDT")
        day_start = int(
            datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
            * 1000
        )
        row = store.latest_l1_row(symbol=store_symbol, ts_ms=day_start + 3_600_000)
        if row is not None and row["ts_ms"] >= day_start:
            print(f"skip {exchange} {day}")
            continue
        zip_path = root / "zips" / exchange / f"{exchange}-bookTicker-{day}.zip"
        provider = BinanceOfficialBookTickerProvider(symbol=exchange)
        inserted, rejected = store.ingest(provider.iter_rows(zip_path))
        done += 1
        print(f"ingest {exchange} {day}: inserted={inserted} rejected={len(rejected)}")
    print(f"done: {done} days ingested, total rows={store.count()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
