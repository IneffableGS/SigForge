"""Research-only supervisor for the Phase 13 data layer collector.

Responsibilities (data-only, never trading):
  * hold a Windows system-awake request for the whole window,
  * launch and monitor the collector child process,
  * restart the child (bounded budget + backoff) when it exits or wedges,
  * write window-scoped status so a watchdog can resume after a host
    shutdown / reboot / standby,
  * never claim continuity it cannot prove: every interruption is recorded.

No production/execution imports; no orders; no account access.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

try:  # package import under `python -m`
    from . import procutil
except ImportError:  # direct-file load in tests
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import procutil  # type: ignore

ROOT = Path(__file__).resolve().parents[3]
WINDOW_ROOT = ROOT / "data/microstructure_research/windows"
HEALTH_DIR = ROOT / "data/microstructure_research/health"
LOG_DIR = ROOT / "data/microstructure_research/logs"
CHILD_HEARTBEAT = HEALTH_DIR / "heartbeat.json"
SUPERVISOR_HEARTBEAT = HEALTH_DIR / "supervisor.json"

WINDOW_HOURS = 48
LOOP_SEC = 15
START_GRACE_SEC = 120
CHILD_STALE_AFTER_SEC = 180
RECONNECT_TOLERANCE_SEC = 300
MAX_CHILD_RESTARTS = 10
RESTART_BACKOFF_SEC = (2, 5, 10, 20, 30, 60)
HARD_GAP_LIMIT_SEC = 3 * 3600
# Status/heartbeat writes are operational state, not evidence: a transient
# failure (Windows sharing violation while a reader holds the file open) must
# not kill the window. Only a persistent inability to report status fails it.
STATUS_WRITE_MAX_CONSECUTIVE_FAILURES = 20  # ~5 minutes at the 15s cadence

RUNNING = "RUNNING"
FAILED = "FAILED"
COMPLETE_CLEAN = "COMPLETE_CLEAN"
COMPLETE_WITH_GAPS = "COMPLETE_WITH_GAPS"
STOPPED_FOR_TEST = "STOPPED_FOR_TEST"
TERMINAL_STATUSES = (FAILED, COMPLETE_CLEAN, COMPLETE_WITH_GAPS, STOPPED_FOR_TEST)

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def window_end(start: datetime, hours: int = WINDOW_HOURS) -> datetime:
    return start + timedelta(hours=hours)


def manifest_path(window_id: str) -> Path:
    return WINDOW_ROOT / window_id / "manifest.json"


def list_windows(root: Path = WINDOW_ROOT) -> list[dict]:
    windows: list[dict] = []
    if not root.exists():
        return windows
    for path in sorted(root.glob("*/manifest.json")):
        payload = procutil.read_json(path)
        if payload is not None:
            windows.append(payload)
    return windows


def resumable_windows(now: datetime, root: Path = WINDOW_ROOT) -> list[dict]:
    """Windows that are still RUNNING and not past their planned end."""
    out: list[dict] = []
    for manifest in list_windows(root):
        if manifest.get("status") != RUNNING:
            continue
        end = procutil.parse_ts(manifest.get("planned_end_utc"))
        if end is not None and end > now:
            out.append(manifest)
    return out


def newest_resumable_window(now: datetime, root: Path = WINDOW_ROOT) -> dict | None:
    candidates = resumable_windows(now, root)
    if not candidates:
        return None
    return max(candidates, key=lambda m: str(m.get("start_utc") or ""))


def continuity(
    interruptions: list[dict] | None, restart_events: list[dict] | None
) -> tuple[bool, float, int]:
    """Return (continuous, known_gap_seconds, unknown_gap_events)."""
    known = 0.0
    unknown = 0
    for entry in interruptions or []:
        value = entry.get("gap_seconds")
        if value is None:
            unknown += 1
        else:
            known += float(value)
    for entry in restart_events or []:
        value = entry.get("gap_seconds")
        if value is None:
            unknown += 1
        else:
            known += float(value)
    intact = not (interruptions or []) and not (restart_events or [])
    return intact, round(known, 1), unknown


def record_interruption(
    manifest: dict,
    *,
    detected_at: datetime,
    last_known_alive: str | None,
    reason: str,
    gap_seconds: float | None = None,
) -> dict:
    """Record one outage without double counting it.

    Incident 2026-09-12: the watchdog recomputed ``now - last_known_alive`` on
    every attempt and every value was appended, so 78 attempts summed to
    2,010,903s for an ~18h outage. The interval recorded here starts after the
    *previous* interruption was detected (or at ``last_known_alive`` for the
    first one), and the running total is capped by the time the window has
    existed.
    """
    updated = dict(manifest)
    entries = [dict(entry) for entry in (updated.get("interruptions") or [])]
    start_ts = procutil.parse_ts(last_known_alive)
    if entries:
        previous = procutil.parse_ts(entries[-1].get("detected_at"))
        if previous is not None and (start_ts is None or previous > start_ts):
            start_ts = previous
    interval: float | None
    if start_ts is not None:
        interval = max(0.0, (detected_at - start_ts).total_seconds())
    elif gap_seconds is not None:
        interval = max(0.0, float(gap_seconds))
    else:
        interval = None
    entries.append(
        {
            "detected_at": detected_at.isoformat(),
            "last_known_alive": last_known_alive,
            "gap_seconds": None if interval is None else round(interval, 1),
            "reason": reason,
        }
    )
    intact, known, unknown = continuity(entries, updated.get("restart_events"))
    window_start = procutil.parse_ts(updated.get("start_utc"))
    if window_start is not None:
        elapsed = max(0.0, (detected_at - window_start).total_seconds())
        if known > elapsed:
            known = round(elapsed, 1)
    updated["interruptions"] = entries
    updated["continuous"] = intact
    updated["gap_seconds_total"] = known
    updated["unknown_gap_events"] = unknown
    updated["updated_utc"] = detected_at.isoformat()
    return updated


def start_decision(existing: dict | None, *, now: datetime) -> tuple[str, str]:
    """Decide how to start a window addressed by id: new | adopt | refuse.

    ``adopt`` exists because a per-window Task Scheduler definition can be
    registered without ``--resume`` (incident 2026-09-12: the S4U task action
    was ``--window-id X --hours 48``), while re-registering an S4U task needs
    elevation. Starting by window id must be able to continue an existing
    RUNNING window instead of refusing (exit 4) forever — while still refusing
    to resurrect a terminal or expired one.
    """
    if existing is None:
        return "new", "no existing window record"
    end = procutil.parse_ts(existing.get("planned_end_utc"))
    if existing.get("status") == RUNNING and end is not None and end > now:
        return (
            "adopt",
            "existing RUNNING window adopted (recovery without re-registration)",
        )
    return (
        "refuse",
        "existing window is terminal or expired "
        f"(status={existing.get('status')}, planned_end={existing.get('planned_end_utc')})",
    )


def status_write_with_tolerance(
    write,
    *,
    failures: int,
    max_failures: int = STATUS_WRITE_MAX_CONSECUTIVE_FAILURES,
) -> int:
    """Run one status write, tolerating transient failures.

    Returns the new consecutive-failure count (0 after a success). Raises when
    the failure is persistent so the caller can still fail closed.
    """
    try:
        write()
    except OSError:
        failures += 1
        if failures >= max_failures:
            raise
        return failures
    return 0


def evaluate_child(
    heartbeat: dict | None,
    *,
    now: datetime,
    expected_pid: int | None = None,
    child_started_at: datetime | None = None,
    grace_until: datetime | None = None,
    disconnected_since: datetime | None = None,
) -> tuple[bool, str]:
    """Classify the child heartbeat. Drives recovery; never used to claim health."""
    current = heartbeat
    if current is not None and expected_pid is not None:
        # A launcher shim (virtualenv trampoline) makes the reported OS pid
        # differ from the interpreter pid, so accept either an exact pid match
        # or a heartbeat written after the current child was spawned.
        written = procutil.parse_ts(current.get("last_heartbeat_time"))
        fresh_by_pid = current.get("pid") == expected_pid
        fresh_by_time = (
            written is not None
            and child_started_at is not None
            and written >= child_started_at
        )
        if not (fresh_by_pid or fresh_by_time):
            current = None  # heartbeat belongs to a previous child process
    if current is None:
        if grace_until is not None and now < grace_until:
            return True, "warming up (no child heartbeat yet)"
        return False, "no child heartbeat from the current child process"
    if current.get("fatal"):
        return False, f"child fatal: {current.get('fatal_reason')}"
    if not current.get("websocket_connected"):
        if disconnected_since is not None:
            elapsed = (now - disconnected_since).total_seconds()
            if elapsed <= RECONNECT_TOLERANCE_SEC:
                return True, "reconnecting within tolerance"
            return False, f"child websocket disconnected for {elapsed:.0f}s"
        return True, "reconnecting"
    age = procutil.age_seconds(current.get("last_heartbeat_time"), now)
    if age is None:
        return False, "child heartbeat timestamp missing or unreadable"
    if age > CHILD_STALE_AFTER_SEC:
        return False, f"child heartbeat stale for {age:.0f}s"
    if not current.get("exchange_event_advancing"):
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


def _new_manifest(
    *, window_id: str, start: datetime, end: datetime, hours: int
) -> dict:
    return {
        "window_id": window_id,
        "status": RUNNING,
        "continuous": True,
        "duration_hours": hours,
        "start_utc": start.isoformat(),
        "planned_end_utc": end.isoformat(),
        "created_utc": start.isoformat(),
        "updated_utc": start.isoformat(),
        "ended_utc": None,
        "supervisor_pid": os.getpid(),
        "awake_request_held": False,
        "child_command": [
            sys.executable,
            "-m",
            "scripts.research.microstructure.collector",
        ],
        "child_restarts": 0,
        "restart_events": [],
        "interruptions": [],
        "gap_seconds_total": 0.0,
        "unknown_gap_events": 0,
        "orphan_children_killed": 0,
        "resumes": 0,
        "fatal_reason": None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DATA COLLECTION SUPERVISOR ONLY")
    parser.add_argument("--window-id", default="")
    parser.add_argument("--hours", type=int, default=WINDOW_HOURS)
    parser.add_argument("--seconds", type=int, default=None)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="resume the newest RUNNING window instead of creating a new one",
    )
    args = parser.parse_args(argv)

    now = procutil.utcnow()
    if args.resume:
        if args.window_id:
            manifest = procutil.read_json(manifest_path(args.window_id))
            if manifest is None:
                print(f"resume refused: no manifest for {args.window_id}")
                return 4
        else:
            manifest = newest_resumable_window(now)
            if manifest is None:
                print("resume refused: no RUNNING window to resume")
                return 4
        window_id = str(manifest["window_id"])
        start = procutil.parse_ts(manifest.get("start_utc")) or now
        end = procutil.parse_ts(manifest.get("planned_end_utc"))
        if manifest.get("status") != RUNNING or end is None or end <= now:
            print(
                f"resume refused: window {window_id} "
                f"status={manifest.get('status')} "
                f"planned_end={manifest.get('planned_end_utc')}"
            )
            return 4
        manifest = dict(manifest)
        manifest["resumes"] = int(manifest.get("resumes") or 0) + 1
    else:
        start = now
        window_id = args.window_id or f"phase13-{start.strftime('%Y%m%dT%H%M%SZ')}"
        existing_path = manifest_path(window_id)
        existing = (
            procutil.read_json(existing_path) if existing_path.exists() else None
        )
        if existing_path.exists() and existing is None:
            # Fail closed: an unreadable record must never be overwritten.
            print(f"refused: window {window_id} manifest is unreadable")
            return 4
        action, why = start_decision(existing, now=now)
        if action == "refuse":
            # A terminal / expired window must never be resurrected.
            print(f"refused: window {window_id} already exists ({why})")
            return 4
        if action == "adopt":
            assert existing is not None
            manifest = dict(existing)
            start = procutil.parse_ts(manifest.get("start_utc")) or now
            end = procutil.parse_ts(manifest.get("planned_end_utc"))
            assert end is not None
            manifest["resumes"] = int(manifest.get("resumes") or 0) + 1
            print(f"adopted existing RUNNING window {window_id}: {why}")
        else:
            end = window_end(start, args.hours)
            manifest = _new_manifest(
                window_id=window_id, start=start, end=end, hours=args.hours
            )

    path = manifest_path(window_id)
    lock_path = WINDOW_ROOT / window_id / "supervisor.lock"
    child_out = LOG_DIR / "collector.out.log"
    child_err = LOG_DIR / "collector.err.log"
    child_out.parent.mkdir(parents=True, exist_ok=True)
    status = RUNNING
    fatal_reason: str | None = None

    with procutil.single_instance_lock(lock_path) as held:
        if not held:
            print(f"refused: another supervisor already holds {lock_path}")
            return 3

        awake = _hold_awake()
        # An orphan child from a previous supervisor would double-write raw
        # evidence; kill it before spawning a fresh child.
        previous = procutil.read_json(SUPERVISOR_HEARTBEAT)
        orphan_pids: list[int] = []
        if previous and previous.get("window_id") == window_id:
            last_child = previous.get("last_child_heartbeat") or {}
            for candidate in (previous.get("child_pid"), last_child.get("pid")):
                if (
                    candidate
                    and int(candidate) != os.getpid()
                    and int(candidate) not in orphan_pids
                    and procutil.pid_alive(candidate) is True
                ):
                    orphan_pids.append(int(candidate))
        killed = [pid for pid in orphan_pids if procutil.terminate_pid(pid)]

        manifest.update(
            {
                "status": RUNNING,
                "supervisor_pid": os.getpid(),
                "awake_request_held": awake,
                "updated_utc": procutil.utcnow().isoformat(),
                "ended_utc": None,
                "fatal_reason": None,
                "orphan_children_killed": (
                    int(manifest.get("orphan_children_killed") or 0)
                    + len(killed)
                ),
            }
        )
        procutil.write_json(path, manifest)

        def spawn() -> subprocess.Popen:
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
        child_started_at = procutil.utcnow()
        grace_until = procutil.utcnow() + timedelta(seconds=START_GRACE_SEC)
        disconnected_since: datetime | None = None
        backoff_index = 0
        started_monotonic = time.monotonic()
        restart_events = [dict(e) for e in (manifest.get("restart_events") or [])]
        interruptions = [dict(e) for e in (manifest.get("interruptions") or [])]
        status_write_failures = 0

        def restart_child(reason: str, gap_seconds: float | None) -> bool:
            nonlocal child, child_started_at, grace_until, disconnected_since
            nonlocal backoff_index
            restart_events.append(
                {
                    "at": procutil.utcnow().isoformat(),
                    "reason": reason,
                    "gap_seconds": (
                        None if gap_seconds is None else round(gap_seconds, 1)
                    ),
                }
            )
            if len(restart_events) > MAX_CHILD_RESTARTS:
                return False
            delay = RESTART_BACKOFF_SEC[
                min(backoff_index, len(RESTART_BACKOFF_SEC) - 1)
            ]
            backoff_index += 1
            time.sleep(delay)
            child = spawn()
            child_started_at = procutil.utcnow()
            grace_until = procutil.utcnow() + timedelta(seconds=START_GRACE_SEC)
            disconnected_since = None
            return True

        try:
            while True:
                time.sleep(LOOP_SEC)
                tick = procutil.utcnow()
                heartbeat = procutil.read_json(CHILD_HEARTBEAT)
                child_status = child.poll()
                if child_status is not None:
                    gap = procutil.age_seconds(
                        (heartbeat or {}).get("last_heartbeat_time"), tick
                    )
                    if not restart_child(f"child exited code={child_status}", gap):
                        status = FAILED
                        fatal_reason = (
                            "child restart budget exhausted "
                            f"({len(restart_events)} exits)"
                        )
                        break
                    ok, reason = True, "child restarted after exit"
                else:
                    if heartbeat is not None and heartbeat.get("websocket_connected"):
                        disconnected_since = None
                    elif disconnected_since is None:
                        disconnected_since = tick
                    ok, reason = evaluate_child(
                        heartbeat,
                        now=tick,
                        expected_pid=child.pid,
                        child_started_at=child_started_at,
                        grace_until=grace_until,
                        disconnected_since=disconnected_since,
                    )
                    if not ok:
                        gap = procutil.age_seconds(
                            (heartbeat or {}).get("last_heartbeat_time"), tick
                        )
                        procutil.terminate_pid(child.pid)
                        if not restart_child(f"recovery: {reason}", gap):
                            status = FAILED
                            fatal_reason = (
                                f"child restart budget exhausted after: {reason}"
                            )
                            break
                        ok, reason = True, f"child restarted after: {reason}"

                intact, known_gap, unknown_gap = continuity(
                    interruptions, restart_events
                )
                if known_gap > HARD_GAP_LIMIT_SEC:
                    status = FAILED
                    fatal_reason = (
                        f"recorded gap {known_gap:.0f}s exceeds hard limit "
                        f"{HARD_GAP_LIMIT_SEC}s"
                    )
                    break

                manifest.update(
                    {
                        "status": status,
                        "continuous": intact,
                        "gap_seconds_total": known_gap,
                        "unknown_gap_events": unknown_gap,
                        "child_restarts": len(restart_events),
                        "restart_events": restart_events,
                        "interruptions": interruptions,
                        "supervisor_pid": os.getpid(),
                        "awake_request_held": awake,
                        "updated_utc": tick.isoformat(),
                    }
                )
                heartbeat_payload = {
                    "window_id": window_id,
                    "status": RUNNING,
                    "terminal": False,
                    "child_ok": ok,
                    "child_reason": reason,
                    "supervisor_pid": os.getpid(),
                    "child_pid": child.pid,
                    "awake_request_held": awake,
                    "start_utc": start.isoformat(),
                    "planned_end_utc": end.isoformat(),
                    "resumes": manifest.get("resumes", 0),
                    "child_restarts": len(restart_events),
                    "continuous": intact,
                    "gap_seconds_total": known_gap,
                    "restart_events": restart_events,
                    "interruptions": interruptions,
                    "last_child_heartbeat": heartbeat,
                    "checked_at": tick.isoformat(),
                }

                def _write_status() -> None:
                    """Manifest + heartbeat are operational state, not evidence."""
                    procutil.write_json(path, manifest)
                    procutil.write_json(SUPERVISOR_HEARTBEAT, heartbeat_payload)

                status_write_failures = status_write_with_tolerance(
                    _write_status, failures=status_write_failures
                )

                if args.seconds is not None and (
                    time.monotonic() - started_monotonic >= args.seconds
                ):
                    status = STOPPED_FOR_TEST
                    break
                if tick >= end:
                    intact, _, _ = continuity(interruptions, restart_events)
                    status = COMPLETE_CLEAN if intact else COMPLETE_WITH_GAPS
                    break
        except Exception as exc:  # noqa: BLE001 - fail closed, never silent
            status = FAILED
            fatal_reason = f"supervisor exception: {type(exc).__name__}: {exc}"
        finally:
            if child.poll() is None:
                procutil.terminate_pid(child.pid)
                try:
                    child.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    child.kill()
            _release_awake()
            intact, known_gap, unknown_gap = continuity(
                interruptions, restart_events
            )
            manifest.update(
                {
                    "status": status,
                    "continuous": intact,
                    "gap_seconds_total": known_gap,
                    "unknown_gap_events": unknown_gap,
                    "child_restarts": len(restart_events),
                    "restart_events": restart_events,
                    "interruptions": interruptions,
                    "fatal_reason": fatal_reason,
                    "awake_request_held": False,
                    "ended_utc": procutil.utcnow().isoformat(),
                    "updated_utc": procutil.utcnow().isoformat(),
                }
            )
            procutil.write_json(path, manifest)
            procutil.write_json(
                SUPERVISOR_HEARTBEAT,
                {
                    "window_id": window_id,
                    "status": status,
                    "terminal": True,
                    "child_ok": False,
                    "child_reason": fatal_reason or status,
                    "supervisor_pid": os.getpid(),
                    "child_pid": child.pid,
                    "awake_request_held": False,
                    "start_utc": start.isoformat(),
                    "planned_end_utc": end.isoformat(),
                    "resumes": manifest.get("resumes", 0),
                    "child_restarts": len(restart_events),
                    "continuous": intact,
                    "gap_seconds_total": known_gap,
                    "restart_events": restart_events,
                    "interruptions": interruptions,
                    "checked_at": procutil.utcnow().isoformat(),
                },
            )
    return 2 if status == FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
