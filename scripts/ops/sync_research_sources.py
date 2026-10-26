"""Sync the free research sources: Coin Metrics Community, DefiLlama history, attention (OI-33 follow-up).

Writes ONLY data/research_sources/free_sources.db and data/research_sources/status.json.
Data only; nothing feeds a decision.

Exit codes: 0 = all three synced, 2 = a source failed.

Usage:
    python scripts/ops/sync_research_sources.py [--data-dir data] [--days 400]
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
from sigforge.layer1_data.sources.research_free_sources import (
    ResearchSourceStore,
    sync_attention,
    sync_coinmetrics,
    sync_defillama,
)

# Wikimedia rejects (403) clients without an identifying User-Agent with a contact URL.
USER_AGENT = "SigForge-research/1.0 (+https://github.com/IneffableGS/SigForge)"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--config-dir", default="config")
    ap.add_argument("--days", type=int, default=400, help="Coin Metrics / Wikipedia look-back")
    args = ap.parse_args(argv)

    apply_data_proxy(load_sigforge_settings(args.config_dir))
    root = Path(args.data_dir) / "research_sources"
    store = ResearchSourceStore(root / "free_sources.db")
    report: dict = {"errors": []}
    with httpx.Client(verify=shared_ssl_context(), timeout=60.0, headers={"User-Agent": USER_AGENT},
                      follow_redirects=True) as client:
        def get(url: str, params: dict):
            r = client.get(url, params=params or None)
            r.raise_for_status()
            return r.json()

        for name, job in (("coinmetrics", lambda: sync_coinmetrics(store, get, days=args.days)),
                          ("defillama", lambda: sync_defillama(store, get)),
                          ("attention", lambda: sync_attention(store, get, days=args.days))):
            try:
                report[name] = job()
                report["errors"] += report[name].pop("errors", [])
            except Exception as exc:  # noqa: BLE001 - one source failing must not stop the others
                report["errors"].append(f"{name}: {type(exc).__name__}: {exc}"[:300])
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (root / "status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    return 2 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
