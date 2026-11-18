"""Poll Binance official delisting / new-listing announcements (OI-36). Data only.

Writes ONLY <data-dir>/announcements/binance.db and status.json for each data
dir: the analysis dir and every existing trading profile dir (data/soak_demo,
data/small_live), so each runtime reads its own copy (profile isolation).
RiskAgent vetoes new positions on a delisting announcement for the symbol.

Exit codes: 0 = both catalogs read, 2 = a catalog failed.

Usage:
    python scripts/ops/sync_binance_announcements.py [--data-dir data data/soak_demo data/small_live]
"""
from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from sigforge.layer0_universe.crypto_index import IndexContractError, collection_bases
from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.http_client import market_data_sync_client
from sigforge.layer1_data.sources.binance_announcements import DB_PATH, AnnouncementStore, sync


_RETRIES = 3


def _get_with_retry(client: httpx.Client, url: str, params: dict) -> dict:
    for attempt in range(_RETRIES):
        try:
            r = client.get(url, params=params)
            r.raise_for_status()
            return r.json()
        except (httpx.TransportError, ssl.SSLError):
            if attempt == _RETRIES - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("unreachable")



def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", nargs="+", default=["data", "data/soak_demo", "data/small_live"],
                    help="each existing dir gets its own copy; missing ones are skipped")
    ap.add_argument("--config-dir", default="config")
    args = ap.parse_args(argv)

    apply_data_proxy(load_sigforge_settings(args.config_dir))
    try:  # base assets of the crypto 20 collection set + universe v2 (CHG-2026-11-013)
        bases = collection_bases(Path("data"))
    except IndexContractError as exc:
        print(f"crypto 20 index contract unavailable: {exc}")
        return 3
    dirs = [Path(d) for d in args.data_dir if Path(d).is_dir()]
    cache: dict[tuple, dict] = {}
    failed = False
    with market_data_sync_client(timeout=30.0, headers={"User-Agent": "Mozilla/5.0"}) as client:
        def get(url: str, params: dict) -> dict:
            key = (url, tuple(sorted(params.items())))
            if key not in cache:  # fetch once, write every profile's copy
                cache[key] = _get_with_retry(client, url, params)
            return cache[key]

        for data_dir in dirs:
            store = AnnouncementStore(data_dir / DB_PATH)
            report = sync(store, bases, get=get)
            report["finished_utc"] = datetime.now(timezone.utc).isoformat()
            (store.path.parent / "status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps({"data_dir": str(data_dir), **report}))
            failed = failed or bool(report["errors"])
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
