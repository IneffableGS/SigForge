"""CLI for the bookTicker collector (run / seal / audit)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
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
    run_p.add_argument("--capacity-gb", type=float, default=None)
    run_p.add_argument(
        "--watermark-check-interval-s", type=float, default=60.0
    )
    run_p.add_argument(
        "--storage-guard",
        action="store_true",
        help="enable fail-closed storage gate (system disk watermark + "
        "research budget when --capacity-gb is set)",
    )
    run_p.add_argument("--utc-clock-check", action="store_true")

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

    unit_p = sub.add_parser(
        "preflight-unit",
        help="research-unit (BTCUSDT-only) preflight: WORM + system disk "
        "watermark + research budget + single-symbol WS coverage",
    )
    unit_p.add_argument("--root", required=True)
    unit_p.add_argument("--symbols", nargs="+", required=True)
    unit_p.add_argument("--budget-gb", type=float, default=22.0)
    unit_p.add_argument("--ws-seconds", type=float, default=15.0)
    unit_p.add_argument("--skip-ws", action="store_true")

    status_p = sub.add_parser("status", help="root status: days + heartbeat")
    status_p.add_argument("--root", required=True)

    monitor_p = sub.add_parser(
        "monitor",
        help="forward-collector ops monitor: liveness + restart-safety + disk",
    )
    monitor_p.add_argument("--root", required=True)
    # Alert thresholds; defaults mirror forward_check.disk_headroom (30/10/5).
    monitor_p.add_argument("--budget-gb", type=float, default=30.0)
    monitor_p.add_argument("--warn-gb", type=float, default=10.0)
    monitor_p.add_argument("--crit-gb", type=float, default=5.0)

    args = parser.parse_args()
    if args.command == "run":
        result = asyncio.run(
            _run_collector_with_signals(
                symbols=args.symbols,
                root=args.root,
                max_seconds=_resolve_max_seconds(args.max_seconds, args.days),
                capacity_gb=args.capacity_gb,
                watermark_check_interval_s=args.watermark_check_interval_s,
                utc_clock_check=args.utc_clock_check,
                storage_guard=args.storage_guard,
            )
        )
        print(json.dumps(result, indent=2, sort_keys=True))
        return
    if args.command == "status":
        from sigforge.layer1_data.sources.bookticker.status import root_status

        print(json.dumps(root_status(root=args.root), indent=2, sort_keys=True))
        return
    if args.command == "monitor":
        sys.exit(
            _run_monitor(
                args.root,
                budget_gb=args.budget_gb,
                warn_gb=args.warn_gb,
                crit_gb=args.crit_gb,
            )
        )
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
    if args.command == "preflight-unit":
        from sigforge.layer1_data.sources.bookticker.preflight import (
            run_unit_preflight,
        )

        report = asyncio.run(
            run_unit_preflight(
                root=args.root,
                symbols=args.symbols,
                budget_gb=args.budget_gb,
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
    capacity_gb: float | None = None,
    watermark_check_interval_s: float = 60.0,
    utc_clock_check: bool = False,
    storage_guard: bool = False,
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
        capacity_gb=capacity_gb,
        watermark_check_interval_s=watermark_check_interval_s,
        utc_clock_check=utc_clock_check,
        storage_guard=storage_guard,
    )


def _run_monitor(
    root: str,
    *,
    budget_gb: float = 30.0,
    warn_gb: float = 10.0,
    crit_gb: float = 5.0,
) -> int:
    """One-shot forward-collector operational monitor.

    Reads the heartbeat (liveness), the newest collector pid file (process
    aliveness), the root status (current-day files / sealed), and disk
    headroom, then emits a structured verdict with a non-zero exit code on any
    alert. Never restarts anything: it only discovers and alerts.
    """
    import shutil
    from pathlib import Path

    from sigforge.layer1_data.sources.bookticker.forward_check import (
        disk_headroom,
        liveness_state,
        monitor_verdict,
        restart_safety,
    )
    from sigforge.layer1_data.sources.bookticker.heartbeat import heartbeat_path
    from sigforge.layer1_data.sources.bookticker.status import root_status

    root_path = Path(root)
    hb = None
    hb_path = heartbeat_path(root_path)
    if hb_path.exists():
        hb = json.loads(hb_path.read_text(encoding="utf-8"))
    live = liveness_state(hb)

    pid_file = None
    pid_path = root_path / "logs"
    if pid_path.is_dir():
        candidates = sorted(pid_path.glob("*.pid"), key=lambda p: p.stat().st_mtime)
        if candidates:
            pid_file = candidates[-1]
    process_alive = False
    if pid_file is not None:
        try:
            pid = int(pid_file.read_text(encoding="utf-8").strip())
            process_alive = _pid_alive(pid)
        except (OSError, ValueError):
            process_alive = False

    status = root_status(root=root_path)
    days = status["days"]
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    today_info = days.get(today, {})
    current_day_files = bool(today_info.get("symbols_present", 0) > 0)
    current_day_sealed = bool(today_info.get("sealed"))

    free_gb = shutil.disk_usage(str(root_path)).free / (1024 ** 3)
    root_gb = sum(
        p.stat().st_size
        for p in root_path.rglob("*")
        if p.is_file()
    ) / (1024 ** 3)
    disk = disk_headroom(
        free_gb=free_gb,
        forward_root_gb=root_gb,
        warn_gb=warn_gb,
        crit_gb=crit_gb,
        forward_budget_gb=budget_gb,
    )
    restart = restart_safety(
        heartbeat_state=live,
        process_alive=process_alive,
        current_day_files_exist=current_day_files,
        current_day_sealed=current_day_sealed,
    )
    verdict = monitor_verdict(restart=restart, disk=disk)
    report = {
        "monitor": "forward-collector-ops-v1",
        "ts": datetime.now(timezone.utc).isoformat(),
        "root": str(root_path),
        "liveness": live,
        "pid_file": str(pid_file) if pid_file else None,
        "process_alive": process_alive,
        "days": days,
        "current_day_files": current_day_files,
        "current_day_sealed": current_day_sealed,
        "disk_free_gb": round(free_gb, 2),
        "forward_root_gb": round(root_gb, 2),
        "disk": disk,
        "restart": restart,
        "verdict": verdict,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(verdict.get("exit_code", 1))


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":  # noqa: SIM108 - Windows has no kill(pid, 0)
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid)
        )
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


if __name__ == "__main__":
    main()
