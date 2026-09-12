"""Research-only watchdog that keeps the Phase 13 supervisor alive.

Invoked by Windows Task Scheduler every few minutes. It is the supervision
layer above the supervisor: if the host shut down, rebooted, slept or the
supervisor died, collection is resumed for the *same* window and the outage
is recorded as an interruption. It never creates a new window, never touches
raw evidence, and never imports production/execution code.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

try:  # package import under `python -m`
    from . import procutil, supervisor
except ImportError:  # direct-file load in tests
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import procutil  # type: ignore
    import supervisor  # type: ignore

ROOT = Path(__file__).resolve().parents[3]
HEALTH_DIR = ROOT / "data/microstructure_research/health"
LOG_DIR = ROOT / "data/microstructure_research/logs"
SUPERVISOR_HEARTBEAT = HEALTH_DIR / "supervisor.json"
WATCHDOG_STATE = HEALTH_DIR / "watchdog.json"
WATCHDOG_LOG = LOG_DIR / "watchdog.jsonl"

SUPERVISOR_STALE_AFTER_SEC = 60.0
START_VERIFY_SEC = 45.0
DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP

NOOP = "NOOP"
START = "START"
REFUSE = "REFUSE"


def decide(
    *, now: datetime, supervisor_heartbeat: dict | None, window: dict | None
) -> tuple[str, str]:
    """Pure decision: what should the watchdog do right now?"""
    if window is None:
        return NOOP, "no RUNNING window (new window requires human authorization)"
    window_id = window.get("window_id")
    end = procutil.parse_ts(window.get("planned_end_utc"))
    if end is None:
        return REFUSE, "window has no readable planned_end_utc"
    if now >= end:
        return NOOP, "window planned end reached; awaiting human audit"
    heartbeat = supervisor_heartbeat
    if not heartbeat or heartbeat.get("window_id") != window_id:
        return START, "no supervisor heartbeat recorded for this window"
    if heartbeat.get("terminal") is True:
        return NOOP, (
            f"supervisor reported terminal status {heartbeat.get('status')}"
        )
    age = procutil.age_seconds(heartbeat.get("checked_at"), now)
    if age is None:
        return START, "supervisor heartbeat timestamp missing or unreadable"
    if age > SUPERVISOR_STALE_AFTER_SEC:
        return START, f"supervisor heartbeat stale for {age:.0f}s"
    return NOOP, "supervisor alive"


def _spawn_supervisor(window_id: str) -> subprocess.Popen:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    out = (LOG_DIR / "supervisor.out.log").open("a", encoding="utf-8")
    err = (LOG_DIR / "supervisor.err.log").open("a", encoding="utf-8")
    flags = DETACHED if sys.platform == "win32" else 0
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "scripts.research.microstructure.supervisor",
            "--resume",
            "--window-id",
            window_id,
        ],
        cwd=str(ROOT),
        stdout=out,
        stderr=err,
        creationflags=flags,
    )


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DATA COLLECTION WATCHDOG ONLY")
    parser.add_argument(
        "--once",
        action="store_true",
        help="single pass (the only supported mode; used by Task Scheduler)",
    )
    parser.add_argument(
        "--verify-seconds", type=float, default=START_VERIFY_SEC
    )
    parser.add_argument(
        "--no-start",
        action="store_true",
        help="diagnostic: report the decision without starting anything",
    )
    args = parser.parse_args(argv)

    now = procutil.utcnow()
    window = supervisor.newest_resumable_window(now)
    heartbeat = procutil.read_json(SUPERVISOR_HEARTBEAT)
    action, reason = decide(
        now=now, supervisor_heartbeat=heartbeat, window=window
    )

    record: dict = {
        "checked_at": now.isoformat(),
        "action": action,
        "reason": reason,
        "window_id": (window or {}).get("window_id"),
        "supervisor_pid": (heartbeat or {}).get("supervisor_pid"),
        "child_pid": (heartbeat or {}).get("child_pid"),
        "started_supervisor_pid": None,
        "killed_stale_supervisor_pid": None,
        "resumed": False,
        "outcome": action,
    }
    exit_code = 0

    if action == START and not args.no_start:
        window_id = str(window["window_id"])
        # 1) A hung supervisor must not be left running beside a fresh one.
        stale_pid = (heartbeat or {}).get("supervisor_pid")
        if (
            heartbeat
            and heartbeat.get("window_id") == window_id
            and stale_pid
            and procutil.pid_alive(stale_pid) is True
        ):
            if procutil.terminate_pid(stale_pid):
                record["killed_stale_supervisor_pid"] = int(stale_pid)
            else:
                record["outcome"] = "REFUSED_STALE_SUPERVISOR_ALIVE"
                record["reason"] = (
                    f"stale supervisor pid {stale_pid} could not be terminated"
                )
                exit_code = 2

        if exit_code == 0:
            # 2) Record the outage before resuming, so the window can never be
            #    presented as continuous when it was not.
            last_alive = (heartbeat or {}).get("checked_at")
            gap = procutil.age_seconds(last_alive, now)
            path = supervisor.manifest_path(window_id)
            manifest = procutil.read_json(path)
            if manifest is None:
                record["outcome"] = "REFUSED_MANIFEST_UNREADABLE"
                record["reason"] = f"manifest of {window_id} is unreadable"
                exit_code = 2
            else:
                manifest = supervisor.record_interruption(
                    manifest,
                    detected_at=now,
                    last_known_alive=last_alive,
                    reason=reason,
                    gap_seconds=gap,
                )
                procutil.write_json(path, manifest)
                record["gap_seconds"] = None if gap is None else round(gap, 1)
                # 3) Resume the same window under the existing supervisor.
                spawned_at = procutil.utcnow()
                child = _spawn_supervisor(window_id)
                record["started_supervisor_pid"] = child.pid
                record["spawned_at"] = spawned_at.isoformat()
                deadline = time.monotonic() + max(0.0, args.verify_seconds)
                verified = False
                while time.monotonic() < deadline:
                    time.sleep(2.0)
                    if procutil.pid_alive(child.pid) is not True:
                        continue
                    fresh = procutil.read_json(SUPERVISOR_HEARTBEAT)
                    if not fresh or fresh.get("window_id") != window_id:
                        continue
                    if fresh.get("terminal") is True:
                        record["outcome"] = "SUPERVISOR_TERMINAL"
                        record["reason"] = (
                            f"resumed supervisor terminated: {fresh.get('status')}"
                        )
                        exit_code = 1
                        break
                    checked = procutil.parse_ts(fresh.get("checked_at"))
                    age = procutil.age_seconds(fresh.get("checked_at"), procutil.utcnow())
                    if (
                        checked is not None
                        and checked >= spawned_at
                        and age is not None
                        and age <= SUPERVISOR_STALE_AFTER_SEC
                    ):
                        verified = True
                        record["outcome"] = "STARTED"
                        record["reason"] = (
                            f"supervisor resumed and healthy ({fresh.get('child_reason')})"
                        )
                        break
                if not verified and exit_code == 0:
                    record["outcome"] = "STARTED_UNVERIFIED"
                    record["reason"] = "supervisor started but wrote no fresh heartbeat"
                    exit_code = 1
                record["resumed"] = bool(verified)

    record["exit_code"] = exit_code
    record["finished_at"] = procutil.utcnow().isoformat()
    procutil.write_json(WATCHDOG_STATE, record)
    procutil.append_jsonl(WATCHDOG_LOG, record)
    return exit_code


def main(argv: list[str] | None = None) -> int:
    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
