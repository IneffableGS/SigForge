"""Sync Binance Data Vision USDⓈ-M daily metrics / bookDepth for the collection set (OI-36). Data only.

Symbols: the crypto 20 index collection set in force plus universe v2 (CHG-2026-11-013).

Writes ONLY data/binance_vision/vision.db (rows + per-file sha256) and
data/binance_vision/status.json (last run, cross-check vs derivatives_history.db).
Nothing feeds a decision.

Exit codes: 0 = no errors (unpublished days are normal), 2 = some files failed.

Usage:
    python scripts/ops/sync_binance_vision.py [--data-dir data] [--days 30] [--kinds metrics bookDepth]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from sigforge.layer0_universe.crypto_index import IndexContractError, collection_symbols
from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.sources.binance_vision import KINDS, VisionStore, cross_check_open_interest, sync

# CHG-2026-11-056: public files, so a dropped connection is retried (a status code is returned to the caller);
# behind a TUN proxy the first download of a run failed with an SSL EOF
FETCH_RETRY_DELAYS_S = (2.0, 5.0)


def download(client: httpx.Client, url: str) -> tuple[int, bytes]:
    for delay in (*FETCH_RETRY_DELAYS_S, None):
        try:
            r = client.get(url)
            return r.status_code, r.content
        except httpx.TransportError:
            if delay is None:
                raise
            time.sleep(delay)
    raise AssertionError("unreachable")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--config-dir", default="config")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--kinds", nargs="+", default=list(KINDS), choices=list(KINDS))
    args = ap.parse_args(argv)

    apply_data_proxy(load_sigforge_settings(args.config_dir))
    root = Path(args.data_dir) / "binance_vision"
    try:  # the crypto 20 collection set + universe v2 (CHG-2026-11-013)
        symbols = collection_symbols(args.data_dir, perp=True)
    except IndexContractError as exc:
        root.mkdir(parents=True, exist_ok=True)
        (root / "status.json").write_text(json.dumps({"finished_utc": datetime.now(timezone.utc).isoformat(),
                                                       "errors": [f"index contract: {exc}"]}), encoding="utf-8")
        print(f"crypto 20 index contract unavailable: {exc}")
        return 3
    store = VisionStore(root / "vision.db")
    with httpx.Client(verify=shared_ssl_context(), timeout=60.0, follow_redirects=True) as client:
        def get(url: str) -> tuple[int, bytes]:
            return download(client, url)

        report = sync(store, symbols, days=args.days, kinds=args.kinds, get=get)
    report["cross_check_open_interest"] = cross_check_open_interest(store, Path(args.data_dir) / "derivatives_history.db")
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (root / "status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "errors"} | {"errors": len(report["errors"])}))
    return 2 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
