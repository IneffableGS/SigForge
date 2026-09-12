"""Research-only watchdog that keeps the Phase 13 supervisor alive.

Invoked by Windows Task Scheduler every few minutes. It is the supervision
layer above the supervisor: if the host shut down, rebooted, slept or the
supervisor died, collection is resumed for the *same* window and the outage
is recorded as an interruption. It never creates a new window, never touches
raw evidence, and never imports production/execution code.
"""

from __future__ import annotations

import argparse
import re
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
SUPERVISOR_SCRIPT = ROOT / "scripts/research/microstructure/supervisor.py"

SUPERVISOR_STALE_AFTER_SEC = 60.0
START_VERIFY_SEC = 45.0
TASK_PREFIX = "SigForge-Micro13-Supervisor-"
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


def supervisor_task_name(window_id: str) -> str:
    return f"{TASK_PREFIX}{window_id}"


def supervisor_argv(
    window_id: str,
    *,
    python: str | None = None,
    script: Path | None = None,
    resume: bool = True,
    hours: int = 48,
) -> list[str]:
    argv = [python or sys.executable, str(script or SUPERVISOR_SCRIPT)]
    if resume:
        argv.append("--resume")
    argv += ["--window-id", window_id]
    if not resume:
        argv += ["--hours", str(hours)]
    return argv


def supervisor_task_command(
    window_id: str, *, python: str | None = None, resume: bool = True, hours: int = 48
) -> str:
    """Command line of the OS-owned supervisor task for this window."""
    return " ".join(
        f'"{part}"' if " " in part or part.endswith(".py") or part.endswith(".exe")
        else part
        for part in supervisor_argv(
            window_id, python=python, resume=resume, hours=hours
        )
    )


def current_user_sid() -> str | None:
    """Local SID of the current user (needed by the task XML principal)."""
    try:
        result = subprocess.run(
            ["whoami", "/user"], capture_output=True, text=True,
            timeout=30, check=False,
        )
    except OSError:
        return None
    for token in result.stdout.split():
        if token.startswith("S-1-5-"):
            return token
    return None


def supervisor_task_xml(
    window_id: str,
    *,
    sid: str,
    python: str | None = None,
    resume: bool = True,
    hours: int = 48,
    logon_type: str = "InteractiveToken",
) -> str:
    """Task definition for the supervisor.

    Deliberately: unlimited run time (a 48h window must not be cut at the
    Task Scheduler default of 72h... or at any configured limit), never
    stopped when the host switches to battery, no automatic restart (a
    restarted instance must not be able to re-create an existing window), and
    IgnoreNew so a second supervisor can never start beside the first.

    ``logon_type`` defaults to the historical InteractiveToken, but an
    existing task's LogonType (e.g. an operator-set S4U) must be preserved by
    ``ensure_supervisor_task`` — re-registering must never silently downgrade
    a task that was upgraded to "run whether the user is logged on or not".
    """
    argv = supervisor_argv(
        window_id, python=python, resume=resume, hours=hours
    )
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>SigForge Phase 13 microstructure research L1 collection supervisor (data-only; no trading, no orders).</Description>
    <URI>\\{supervisor_task_name(window_id)}</URI>
  </RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <StartBoundary>2030-01-01T00:00:00</StartBoundary>
      <Enabled>false</Enabled>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{sid}</UserId>
      <LogonType>{logon_type}</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>false</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{argv[0]}</Command>
      <Arguments>{" ".join(argv[1:])}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def detect_logon_type(task_xml: str | None) -> str | None:
    """LogonType of an exported task XML, or None when absent/unreadable."""
    if not task_xml:
        return None
    match = re.search(r"<LogonType>([^<]+)</LogonType>", task_xml)
    return match.group(1).strip() if match else None


def _existing_task_logon_type(name: str) -> str | None:
    try:
        out = subprocess.run(
            ["schtasks", "/query", "/tn", name, "/xml"],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except OSError:
        return None
    return detect_logon_type(out.stdout) if out.returncode == 0 else None


def _task_exists(name: str) -> bool:
    try:
        out = subprocess.run(
            ["schtasks", "/query", "/tn", name],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except OSError:
        return False
    return out.returncode == 0


def ensure_supervisor_task(
    window_id: str,
    *,
    resume: bool = True,
    hours: int = 48,
    allow_registration: bool = True,
    run: bool = True,
) -> tuple[bool, str]:
    """Register (once) and start the supervisor as a Task Scheduler task.

    Running the supervisor under the scheduler removes the failure mode we
    observed on 2026-09-12: a supervisor launched from an agent shell or from
    another task's job object is killed when that ancestor is torn down, which
    costs a data gap. A scheduler-owned process has no such ancestor.
    """
    if sys.platform != "win32":
        return False, "scheduler-owned launch is Windows-only"
    name = supervisor_task_name(window_id)
    exists = _task_exists(name)
    created = False
    if allow_registration and not exists:
        sid = current_user_sid()
        if sid is None:
            return False, "could not resolve the current user SID"
        # Never downgrade an operator-upgraded task (S4U) back to an
        # interactive logon on re-registration.
        preserved = _existing_task_logon_type(name) or "InteractiveToken"
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        xml_path = LOG_DIR / f"{name}.xml"
        xml_path.write_text(
            supervisor_task_xml(
                window_id,
                sid=sid,
                resume=resume,
                hours=hours,
                logon_type=preserved,
            ),
            encoding="utf-16",
        )
        create = subprocess.run(
            ["schtasks", "/create", "/tn", name, "/xml", str(xml_path), "/f"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if create.returncode != 0:
            return False, f"schtasks create failed: {create.stderr.strip()}"
        created = True
    if not run:
        if created:
            return True, f"scheduler task {name} registered (not started)"
        return True, f"scheduler task {name} reused (not started)"
    # A previous instance (hung supervisor) must not block the new one.
    subprocess.run(
        ["schtasks", "/end", "/tn", name],
        capture_output=True, text=True, timeout=60, check=False,
    )
    start = subprocess.run(
        ["schtasks", "/run", "/tn", name],
        capture_output=True, text=True, timeout=60, check=False,
    )
    if start.returncode != 0:
        return False, f"schtasks run failed: {start.stderr.strip()}"
    return True, (
        f"scheduler task {name} started"
        if created
        else f"scheduler task {name} started (reused existing definition)"
    )


def _spawn_supervisor(window_id: str, *, resume: bool = True, hours: int = 48):
    """Start the supervisor; prefer the scheduler-owned path on Windows."""
    if sys.platform == "win32":
        ok, detail = ensure_supervisor_task(
            window_id, resume=resume, hours=hours
        )
        if ok:
            return None, detail
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    out = (LOG_DIR / "supervisor.out.log").open("a", encoding="utf-8")
    err = (LOG_DIR / "supervisor.err.log").open("a", encoding="utf-8")
    flags = DETACHED if sys.platform == "win32" else 0
    argv = [
            sys.executable,
            "-m",
            "scripts.research.microstructure.supervisor",
        ]
    if resume:
        argv.append("--resume")
    argv += ["--window-id", window_id]
    if not resume:
        argv += ["--hours", str(hours)]
    child = subprocess.Popen(
        argv,
        cwd=str(ROOT),
        stdout=out,
        stderr=err,
        creationflags=flags,
    )
    return child, "detached process (fallback)"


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
    parser.add_argument(
        "--launch-window",
        default="",
        help=(
            "explicitly launch a NEW window under the scheduler-owned "
            "supervisor task (human-authorized action; never automatic)"
        ),
    )
    parser.add_argument("--hours", type=int, default=48)
    args = parser.parse_args(argv)

    if args.launch_window:
        existing = procutil.read_json(
            supervisor.manifest_path(args.launch_window)
        )
        if existing is not None:
            print(
                f"refused: window {args.launch_window} already exists "
                f"(status={existing.get('status')})"
            )
            return 4
        ok, detail = ensure_supervisor_task(
            args.launch_window, resume=False, hours=args.hours
        )
        print(f"{'ok' if ok else 'FAILED'}: {detail}")
        if not ok:
            return 1
        deadline = time.monotonic() + max(0.0, args.verify_seconds)
        while time.monotonic() < deadline:
            time.sleep(2.0)
            fresh = procutil.read_json(SUPERVISOR_HEARTBEAT)
            if not fresh or fresh.get("window_id") != args.launch_window:
                continue
            age = procutil.age_seconds(fresh.get("checked_at"), procutil.utcnow())
            if age is not None and age <= SUPERVISOR_STALE_AFTER_SEC:
                print(f"verified: {fresh.get('child_reason')}")
                return 0
        print("FAILED: supervisor task started but wrote no fresh heartbeat")
        return 1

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
                handle, detail = _spawn_supervisor(window_id)
                record["started_supervisor_pid"] = getattr(handle, "pid", None)
                record["spawn_detail"] = detail
                record["spawned_at"] = spawned_at.isoformat()
                deadline = time.monotonic() + max(0.0, args.verify_seconds)
                verified = False
                while time.monotonic() < deadline:
                    time.sleep(2.0)
                    if (
                        handle is not None
                        and procutil.pid_alive(handle.pid) is not True
                    ):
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
