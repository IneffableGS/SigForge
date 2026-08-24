"""Forward-collector ops alert: exit-code decision + append-only alert log.

The Task Scheduler automation runs ``bookticker monitor`` every 5 minutes:
exit 0 (HEALTHY) means no action; any non-zero exit appends a timestamped
alert line to ``{root}/logs/monitor-alerts.log`` (append-only; historical
alerts are never truncated). Never blind-restarts: the monitor's own
restart-safety verdict decides, and the alert path only records.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


class OpsAlertError(RuntimeError):
    """Fail-closed error when an alert cannot be recorded."""


def should_alert(exit_code: int) -> bool:
    """Any non-zero monitor exit is an alert."""
    return exit_code != 0


def append_alert(
    log_path: str | Path,
    *,
    ts: str,
    exit_code: int,
    summary: str,
) -> None:
    """Append one alert line (append-only; never truncates). Fail-closed."""
    path = Path(log_path)
    try:
        if not path.parent.exists():
            raise OSError(f"alert log directory missing: {path.parent}")
        with open(path, "a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {"ts": ts, "exit_code": int(exit_code), "summary": summary},
                    sort_keys=True,
                )
                + "\n"
            )
    except OSError as exc:
        raise OpsAlertError(f"cannot append alert log {path}: {exc}") from exc


def _cli() -> None:
    parser = argparse.ArgumentParser(prog="ops-alert")
    sub = parser.add_subparsers(dest="command", required=True)
    ap = sub.add_parser("append")
    ap.add_argument("--log", required=True)
    ap.add_argument("--exit", type=int, required=True)
    ap.add_argument("--summary", required=True)
    args = parser.parse_args()
    if args.command == "append":
        from datetime import datetime, timezone

        append_alert(
            args.log,
            ts=datetime.now(timezone.utc).isoformat(),
            exit_code=args.exit,
            summary=args.summary,
        )
        print("alert recorded")


if __name__ == "__main__":
    _cli()
