"""Hourly point-in-time snapshot of Hyperliquid whale / smart-money positioning. Data only.

Writes ONLY data/hyperliquid/positioning.db (cohort members as selected from
the public leaderboard at selection time, raw positions, per-cohort per-coin
aggregates) and appends one line per run to data/hyperliquid/runs.ndjson.
Nothing feeds a decision (HG-BORROW-1025 item 3).

Exit codes: 0 = every cohort member read, 2 = some reads failed, 3 = none read.

Usage:
    python scripts/ops/snapshot_hyperliquid_positioning.py [--data-dir data]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.hyperliquid_positioning import DB_PATH, run_live_snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--config-dir", default="config")
    args = parser.parse_args(argv)

    apply_data_proxy(load_sigforge_settings(args.config_dir))
    result = asyncio.run(run_live_snapshot(args.data_dir))
    log = Path(args.data_dir) / DB_PATH.parent / "runs.ndjson"
    with log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(result, sort_keys=True) + "\n")
    print(json.dumps(result))
    if result["read_ok"] == 0:
        return 3
    return 2 if result["read_failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
