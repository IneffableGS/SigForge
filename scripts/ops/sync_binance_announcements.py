"""Poll Binance official delisting / new-listing announcements (OI-36). Data only.

Writes ONLY data/announcements/binance.db and data/announcements/status.json.
A risk-event record; nothing feeds a decision.

Exit codes: 0 = both catalogs read, 2 = a catalog failed.

Usage:
    python scripts/ops/sync_binance_announcements.py [--data-dir data]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.sources.binance_announcements import DB_PATH, AnnouncementStore, sync

UNIVERSE = Path("data/universe/binance_spot_v2.json")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--config-dir", default="config")
    args = ap.parse_args(argv)

    apply_data_proxy(load_sigforge_settings(args.config_dir))
    bases = [s.split("/")[0] for s in json.loads(UNIVERSE.read_text(encoding="utf-8"))["symbols"]]
    store = AnnouncementStore(Path(args.data_dir) / DB_PATH)
    with httpx.Client(verify=shared_ssl_context(), timeout=30.0, headers={"User-Agent": "Mozilla/5.0"}) as client:
        def get(url: str, params: dict) -> dict:
            r = client.get(url, params=params)
            r.raise_for_status()
            return r.json()

        report = sync(store, bases, get=get)
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (store.path.parent / "status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    return 2 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
