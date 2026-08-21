"""CLI for the bookTicker collector (run / seal / audit)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone

from sigforge.layer1_data.sources.bookticker.collector import run_collector
from sigforge.layer1_data.sources.bookticker.manifest import build_day_manifest


def main() -> None:
    parser = argparse.ArgumentParser(prog="bookticker-collector")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run")
    run_p.add_argument("--root", required=True)
    run_p.add_argument("--symbols", nargs="+", required=True)
    run_p.add_argument("--max-seconds", type=float)
    run_p.add_argument("--days", type=int, default=7)

    seal_p = sub.add_parser("seal")
    seal_p.add_argument("--root", required=True)
    seal_p.add_argument("--day", required=True)  # YYYY-MM-DD
    seal_p.add_argument("--symbols", nargs="+", required=True)

    audit_p = sub.add_parser("audit")
    audit_p.add_argument("--root", required=True)
    audit_p.add_argument("--start", required=True)
    audit_p.add_argument("--end", required=True)
    audit_p.add_argument("--out", required=True)

    args = parser.parse_args()
    if args.command == "run":
        result = asyncio.run(
            run_collector(
                symbols=args.symbols,
                root=args.root,
                max_seconds=args.max_seconds,
            )
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return
    if args.command == "seal":
        day = datetime.strptime(args.day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        manifest = build_day_manifest(
            root=args.root,
            day=day,
            symbols=args.symbols,
            run_id="manual-seal",
            collector_version="0.1.0",
        )
        print(json.dumps(manifest, indent=2, sort_keys=True))
        return
    if args.command == "audit":
        print("NOT_IMPLEMENTED (Task 8)", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
