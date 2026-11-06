"""Hourly point-in-time snapshot of Hyperliquid whale / smart-money positioning. Data only.

Writes ONLY data/hyperliquid/positioning.db (cohort members as selected from
the public leaderboard at selection time, raw positions, per-cohort per-coin
aggregates) and appends one line per run to data/hyperliquid/runs.ndjson.
Nothing feeds a decision (HG-BORROW-1025 item 3).

Exit codes: 0 = every cohort member read, 2 = some reads failed, 3 = none read.

Usage:
    python scripts/ops/snapshot_hyperliquid_positioning.py [--data-dir data] [--decision-backup]

--decision-backup (task SigForge-Hyperliquid-Decision-Backup, 01:50 / 02:20 / 02:45 UTC): take
a snapshot only if none exists yet in today's [00:00, 03:00) UTC H-HLPOS
decision window; otherwise exit 0 without touching data.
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
from sigforge.layer1_data.hyperliquid_positioning import DB_PATH, decision_backup_needed, run_live_snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--config-dir", default="config")
    parser.add_argument("--decision-backup", action="store_true")
    args = parser.parse_args(argv)
    if args.decision_backup and not decision_backup_needed(Path(args.data_dir) / DB_PATH, datetime.now(timezone.utc)):
        print(json.dumps({"decision_backup": "not needed"}))
        return 0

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
