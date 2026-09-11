"""Research-only supervisor for the Phase 13 L1 collector.

Holds a Windows system-awake request, launches the collector, monitors the
child heartbeat, and fails the window closed on stale/fatal/exited child
instead of silently pretending the window is healthy.

No production/execution imports; data-only.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WINDOW_ROOT = ROOT / "data/microstructure_research/windows"
CHILD_HEARTBEAT = ROOT / "data/microstructure_research/health/heartbeat.json"
SUPERVISOR_HEARTBEAT = ROOT / "data/microstructure_research/health/supervisor.json"
CHILD_STALE_AFTER_SEC = 90
LOOP_SEC = 15
WINDOW_HOURS = 72

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def window_end(start: datetime) -> datetime:
    return start + timedelta(hours=WINDOW_HOURS)


def evaluate_child(
    heartbeat: dict | None,
    *,
    now: datetime,
    grace_until: datetime | None = None,
) -> tuple[bool, str]:
    """Return (ok, reason). Stale/fatal/missing child => fail-closed."""
    if heartbeat is None:
        return False, "child heartbeat missing"
    if heartbeat.get("fatal"):
        return False, f"child fatal: {heartbeat.get('fatal_reason')}"
    if not heartbeat.get("websocket_connected"):
        return False, "child websocket disconnected"
    last = heartbeat.get("last_heartbeat_time")
    if not last:
        return False, "child heartbeat timestamp missing"
    age = (now - datetime.fromisoformat(last)).total_seconds()
    if age > CHILD_STALE_AFTER_SEC:
        return False, f"child heartbeat stale for {age:.0f}s"
    if not heartbeat.get("exchange_event_advancing"):
        if grace_until is not None and now < grace_until:
            return True, "warming up (startup grace)"
        return False, "child exchange events not advancing"
    return True, "ok"


def _hold_awake() -> bool:
    try:
        if sys.platform == "win32":
            ctypes.windll.kernel32.SetThreadExecutionState(
                ES_CONTINUOUS | ES_SYSTEM_REQUIRED
            )
            return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _release_awake() -> None:
    try:
        if sys.platform == "win32":
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    except Exception:  # noqa: BLE001
        pass


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DATA COLLECTION SUPERVISOR ONLY")
    parser.add_argument("--window-id", default="")
    parser.add_argument("--seconds", type=int, default=None)
    args = parser.parse_args(argv)

    start = datetime.now(timezone.utc)
    window_id = args.window_id or f"phase13-{start.strftime('%Y%m%dT%H%M%SZ')}"
    end = window_end(start)
    awake = _hold_awake()
    manifest = {
        "window_id": window_id,
        "start_utc": start.isoformat(),
        "planned_end_utc": end.isoformat(),
        "duration_hours": WINDOW_HOURS,
        "status": "RUNNING",
        "supervisor_pid": __import__("os").getpid(),
        "awake_request_held": awake,
        "child_command": [
            sys.executable,
            "-m",
            "scripts.research.microstructure.collector",
        ],
        "child_restarts": 0,
        "fatal_reason": None,
    }
    manifest_path = WINDOW_ROOT / window_id / "manifest.json"
    _write_json(manifest_path, manifest)

    child_out = ROOT / "data/microstructure_research/logs/collector.out.log"
    child_err = ROOT / "data/microstructure_research/logs/collector.err.log"
    child_out.parent.mkdir(parents=True, exist_ok=True)

    def spawn():
        return subprocess.Popen(
            [
                sys.executable,
                "-m",
                "scripts.research.microstructure.collector",
                "--heartbeat",
                str(CHILD_HEARTBEAT),
            ],
            cwd=str(ROOT),
            stdout=child_out.open("a", encoding="utf-8"),
            stderr=child_err.open("a", encoding="utf-8"),
        )

    child = spawn()
    grace_until = datetime.now(timezone.utc) + timedelta(seconds=120)
    start_mono = time.monotonic()
    status = "RUNNING"
    fatal_reason = None
    try:
        while True:
            time.sleep(LOOP_SEC)
            now = datetime.now(timezone.utc)
            hb = _read_json(CHILD_HEARTBEAT)
            ok, reason = evaluate_child(hb, now=now, grace_until=grace_until)
            if child.poll() is not None:
                ok, reason = False, f"child exited code={child.returncode}"
            sup_hb = {
                "window_id": window_id,
                "status": "RUNNING" if ok else "FAILED",
                "supervisor_pid": __import__("os").getpid(),
                "awake_request_held": awake,
                "start_utc": start.isoformat(),
                "planned_end_utc": end.isoformat(),
                "child_pid": child.pid,
                "child_restarts": manifest["child_restarts"],
                "last_child_heartbeat": hb,
                "stale": not ok,
                "fatal_reason": None if ok else reason,
                "checked_at": now.isoformat(),
            }
            _write_json(SUPERVISOR_HEARTBEAT, sup_hb)
            if not ok:
                status = "FAILED"
                fatal_reason = reason
                break
            if args.seconds is not None and time.monotonic() - start_mono >= args.seconds:
                status = "STOPPED_FOR_TEST"
                break
            if now >= end:
                status = "COMPLETE_PENDING_AUDIT"
                break
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
        _release_awake()
        manifest.update(
            {
                "status": status,
                "fatal_reason": fatal_reason,
                "ended_utc": datetime.now(timezone.utc).isoformat(),
            }
        )
        _write_json(manifest_path, manifest)
    return 2 if status == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
