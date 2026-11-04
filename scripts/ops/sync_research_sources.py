"""Sync the research sources: Coin Metrics Community, DefiLlama history, attention (OI-33 follow-up),
the Arkham x402 free networks/status snapshot (SIWX sign-in), plus the keyed LunarCrush /
Arkham snapshots when their keys are set.

Writes ONLY data/research_sources/free_sources.db, data/research_sources/arkham_free.db,
data/research_sources/keyed_sources.db and data/research_sources/status.json. Keys (and the
per-run sign-in key) stay in this process's memory and are never written. Data only;
nothing feeds a decision.

Exit codes: 0 = every source synced (keyed ones without a key are skipped), 2 = a source failed.

Usage:
    python scripts/ops/sync_research_sources.py [--data-dir data] [--days 400]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from sigforge.layer0_universe.crypto_index import IndexContractError, collection_bases
from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_provider_env_settings, load_sigforge_settings
from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.sources.arkham_x402 import ArkhamFreeStore, sync_network_status
from sigforge.layer1_data.sources.keyed_research_sources import (
    AccessDenied,
    KeyedSourceStore,
    sync_arkham,
    sync_lunarcrush,
)
from sigforge.layer1_data.sources.research_free_sources import (
    ResearchSourceStore,
    sync_attention,
    sync_coinmetrics,
    sync_defillama,
)

# Wikimedia rejects (403) clients without an identifying User-Agent with a contact URL.
USER_AGENT = "SigForge-research/1.0 (+https://github.com/IneffableGS/SigForge)"


RETRIES = 3  # transient TLS / connection drops through the local proxy (seen 2026-10-26)


def _with_retry(send):
    for attempt in range(RETRIES):
        try:
            return send()
        except (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ReadError):
            if attempt == RETRIES - 1:
                raise
            time.sleep(2 * (attempt + 1))


def _get_with_retry(client: httpx.Client, url: str, params: dict | None, headers: dict | None = None):
    return _with_retry(lambda: client.get(url, params=params or None, headers=headers))


def _keyed_get(client: httpx.Client, headers: dict):
    def get(url: str, params: dict):
        r = _get_with_retry(client, url, params, headers)
        if r.status_code in (401, 402, 403):
            raise AccessDenied(f"HTTP {r.status_code} (key without permission or plan)")
        r.raise_for_status()
        return r.json()
    return get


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
            r = _get_with_retry(client, url, params)
            r.raise_for_status()
            return r.json()

        def post(url: str, headers: dict):
            return _with_retry(lambda: client.post(url, json={}, headers=headers))

        arkham_free = ArkhamFreeStore(root / "arkham_free.db")
        for name, job in (("coinmetrics", lambda: sync_coinmetrics(store, get, days=args.days)),
                          ("defillama", lambda: sync_defillama(store, get)),
                          ("attention", lambda: sync_attention(store, get, days=args.days)),
                          ("arkham_networks", lambda: sync_network_status(arkham_free, post))):
            try:
                report[name] = job()
                report["errors"] += report[name].pop("errors", [])
            except Exception as exc:  # noqa: BLE001 - one source failing must not stop the others
                report["errors"].append(f"{name}: {type(exc).__name__}: {exc}"[:300])

        env = load_provider_env_settings()
        try:  # base assets of the crypto 20 collection set + universe v2 (CHG-2026-11-013)
            bases = collection_bases(args.data_dir)
        except IndexContractError as exc:
            report["errors"].append(f"index contract: {exc}"[:300])
            bases = []
        keyed = KeyedSourceStore(root / "keyed_sources.db")
        report["skipped"] = {}
        jobs = (
            ("lunarcrush", env.lunarcrush_api_key, lambda k: {"Authorization": f"Bearer {k}"},
             lambda get: sync_lunarcrush(keyed, get, bases)),
            ("arkham", env.arkham_api_key, lambda k: {"API-Key": k}, lambda get: sync_arkham(keyed, get)),
        )
        for name, key, headers, job in jobs:
            if not (key or "").strip():
                report["skipped"][name] = "no_key"
                continue
            try:
                report[name] = job(_keyed_get(client, headers(key.strip())))
                report["errors"] += report[name].pop("errors", [])
            except Exception as exc:  # noqa: BLE001 - reported, never raised
                report["errors"].append(f"{name}: {type(exc).__name__}: {exc}"[:300])
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (root / "status.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))
    return 2 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
