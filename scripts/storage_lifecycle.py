"""T3-A storage lifecycle CLI — capacity observability + governed maintenance.

Usage:
  python scripts/storage_lifecycle.py --data-dir data/small_live report
  python scripts/storage_lifecycle.py --data-dir data/small_live \\
      --archive-root data/archive maintenance
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sigforge.persistence.storage_lifecycle import (
    run_storage_maintenance,
    storage_snapshot,
)


def main() -> int:
    parser = argparse.ArgumentParser(prog="storage-lifecycle")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--archive-root", default="data/archive")
    parser.add_argument("action", choices=["report", "maintenance"])
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    if args.action == "report":
        out = {"snapshot": storage_snapshot(data_dir)}
    else:
        out = {
            "maintenance": run_storage_maintenance(
                data_dir, Path(args.archive_root)
            )
        }
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
