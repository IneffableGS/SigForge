"""Probe every key-free external data source once and store the samples (observation only).

Writes ONLY data/source_health/probes.db (samples older than 30 days are pruned)
and data/source_health/latest.json (the current health report). No decision,
research or execution command is run; no credential is read or sent.

Exit codes: 0 = every probed source answered usably, 2 = some failed, 3 = all failed.

Usage:
    python scripts/ops/probe_source_health.py [--data-dir data] [--config-dir config]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.source_health import (
    DB_PATH,
    SourceHealthStore,
    default_targets,
    health_report,
    probe_targets,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--config-dir", default="config")
    args = parser.parse_args(argv)

    settings = load_sigforge_settings(args.config_dir)
    apply_data_proxy(settings)
    targets = default_targets(settings.news_feeds)
    samples = asyncio.run(probe_targets(targets))

    data_dir = Path(args.data_dir)
    store = SourceHealthStore(data_dir / DB_PATH)
    store.append(samples)
    store.prune(now=datetime.now(timezone.utc))
    report = health_report(data_dir, targets)
    latest = data_dir / DB_PATH.parent / "latest.json"
    latest.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    failed = sorted(s["source_id"] for s in samples if not s["ok"])
    print(f"probed={len(samples)} failed={len(failed)} {' '.join(failed)}".rstrip())
    if not samples or len(failed) == len(samples):
        return 3
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
