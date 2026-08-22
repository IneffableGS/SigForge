"""CLI for the bookTicker collector (run / seal / audit)."""

from __future__ import annotations

import argparse
import asyncio
import json
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer1_data.sources.bookticker.collector import run_collector
from sigforge.layer1_data.sources.bookticker.manifest import build_day_manifest


def _resolve_max_seconds(
    max_seconds: float | None, days: int | None
) -> float | None:
    """A bounded run may be expressed in days (24h each) or seconds.

    ``days=0`` / ``None`` means unbounded (the collector runs until stopped
    gracefully, rolling over and sealing completed UTC days).
    """
    if max_seconds is not None:
        return max_seconds
    if days:
        return float(days) * 86400.0
    return None


def _is_sealable_day(day: datetime, now: datetime | None = None) -> bool:
    """A day can be sealed only once it is complete (strictly before today).

    Sealing today or any future day would certify a partial day as complete;
    the collector auto-seals the previous day at UTC rollover, so a manual
    seal is legitimate only for a day that has already ended.
    """
    today = (now or datetime.now(timezone.utc)).date()
    return day.date() < today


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
    audit_p.add_argument("--symbols", nargs="+", default=None)

    pre_p = sub.add_parser("preflight")
    pre_p.add_argument("--root", required=True)
    pre_p.add_argument("--ws-seconds", type=float, default=15.0)
    pre_p.add_argument("--skip-ws", action="store_true")

    status_p = sub.add_parser("status", help="root status: days + heartbeat")
    status_p.add_argument("--root", required=True)

    args = parser.parse_args()
    if args.command == "run":
        result = asyncio.run(
            _run_collector_with_signals(
                symbols=args.symbols,
                root=args.root,
                max_seconds=_resolve_max_seconds(args.max_seconds, args.days),
            )
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return
    if args.command == "status":
        from sigforge.layer1_data.sources.bookticker.status import root_status

        print(json.dumps(root_status(root=args.root), indent=2, sort_keys=True))
        return
    if args.command == "seal":
        day = datetime.strptime(args.day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if not _is_sealable_day(day):
            print(
                f"FAIL: cannot seal {args.day}: today/future days are partial "
                "by construction (WORM: seal only completed UTC days)"
            )
            return 4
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
        from datetime import timedelta

        from sigforge.layer1_data.sources.bookticker.audit import run_spike_audit
        from sigforge.layer7_evolution.research.wave2a import PANEL_SYMBOLS

        start = datetime.strptime(args.start, "%Y-%m-%d").replace(
            tzinfo=timezone.utc
        )
        end = datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        report = run_spike_audit(
            root=args.root,
            store_path=Path(args.root) / "spike.db",
            symbols=args.symbols or list(PANEL_SYMBOLS),
            start_day=start,
            end_day=end,
            snapshot_dir=Path(args.root) / "snapshot",
        )
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        print(f"verdict={report['verdict']}")
        for reason in report["fail_reasons"]:
            print(f"FAIL_REASON: {reason}")
        sys.exit(0 if report["verdict"] == "PASS" else 1)
    if args.command == "preflight":
        from sigforge.layer1_data.sources.bookticker.preflight import run_preflight

        report = asyncio.run(
            run_preflight(
                root=args.root,
                ws_seconds=args.ws_seconds,
                ws_checker=None if not args.skip_ws else _noop_ws_checker,
            )
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        sys.exit(0 if report["verdict"] == "PASS" else 1)


async def _noop_ws_checker(symbols, seconds):
    return {
        "connected": True,
        "messages": 0,
        "symbols_with_events": list(symbols),
        "missing_symbols": [],
    }


async def _run_collector_with_signals(
    *,
    symbols: list[str],
    root: str,
    max_seconds: float | None,
) -> dict:
    """Run the collector with Ctrl+C / Ctrl+Break mapped to graceful stop.

    The signal handler sets a stop event instead of raising KeyboardInterrupt,
    so the collector closes writers, flushes data, writes the final heartbeat,
    and returns its summary (printed by the caller) instead of dying silently
    or hanging on cancellation.
    """
    stop_event = asyncio.Event()

    def _request_stop(*_args) -> None:
        stop_event.set()

    for sig_name in ("SIGINT", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, _request_stop)
        except (ValueError, OSError):
            continue
    return await run_collector(
        symbols=symbols,
        root=root,
        max_seconds=max_seconds,
        stop_event=stop_event,
    )


if __name__ == "__main__":
    main()
