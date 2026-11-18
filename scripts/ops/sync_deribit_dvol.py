"""Sync Deribit DVOL hourly candles for BTC and ETH (OI-36). Data only, research-only.

Writes ONLY data/deribit/dvol.db and data/deribit/status.json. The first run
backfills --backfill-days; later runs fetch only the hours after the last one stored.

Exit codes: 0 = both currencies synced, 2 = a currency failed.

Usage:
    python scripts/ops/sync_deribit_dvol.py [--data-dir data] [--backfill-days 365]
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

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.http_client import market_data_sync_client
from sigforge.layer1_data.sources.deribit_dvol import DB_PATH, URL, DvolStore, sync


_RETRIES = 3


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--config-dir", default="config")
    ap.add_argument("--backfill-days", type=int, default=365)
    args = ap.parse_args(argv)

    apply_data_proxy(load_sigforge_settings(args.config_dir))
    store = DvolStore(Path(args.data_dir) / DB_PATH)
    with market_data_sync_client(timeout=30.0) as client:
        def get(params: dict) -> dict:
            for attempt in range(_RETRIES):
                try:
                    r = client.get(URL, params=params)
                    r.raise_for_status()
                    return r.json()
                except (httpx.TransportError, ssl.SSLError):
                    if attempt == _RETRIES - 1:
                        raise
                    time.sleep(1.5 * (attempt + 1))
            raise RuntimeError("unreachable")

        report = sync(store, get=get, backfill_days=args.backfill_days)
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (store.path.parent / "status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    return 2 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
