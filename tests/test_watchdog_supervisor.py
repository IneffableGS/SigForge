"""WP-08E: watchdog supervisor (Task Scheduler) + supervised CLI semantics.

The supervisor must:
  * register a 1-minute task with StartWhenAvailable + failure restart;
  * keep the watchdog OBSERVE -> DETECT -> ALERT only (no execution surface);
  * survive watchdog restarts (dedup state is persistent);
  * emit recovery alert exactly once.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.application.runtime_health import HeartbeatPayload, write_heartbeat

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ops" / "register_runtime_watchdog_task.ps1"


def _ps(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SCRIPT),
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(ROOT),
    )


def _hb(pid: int, *, age_sec: float = 5.0, started_at: str | None = None) -> HeartbeatPayload:
    now = datetime.now(timezone.utc)
    return HeartbeatPayload(
        service_instance_id="svc-wp08e",
        pid=pid,
        started_at=started_at or (now - timedelta(seconds=600)).isoformat(),
        last_heartbeat_at=(now - timedelta(seconds=age_sec)).isoformat(),
        uptime_sec=600,
        profile_role="trading",
        runtime_mode="testnet",
        git_revision="abc",
        process_status="running",
        safety_state="normal",
        truth_status=True,
        pending_approval_count=0,
    )


def _current_process_hb(*, age_sec: float = 5.0) -> HeartbeatPayload:
    import psutil

    created = datetime.fromtimestamp(
        psutil.Process(__import__("os").getpid()).create_time(), tz=timezone.utc
    )
    return _hb(
        __import__("os").getpid(),
        age_sec=age_sec,
        started_at=created.isoformat(),
    )


def _wd(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "ops" / "watchdog.py"),
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(ROOT),
    )


@pytest.mark.windows_only
def test_supervisor_script_exists_and_dry_run(tmp_path) -> None:
    assert SCRIPT.is_file()
    proc = _ps("-WhatIf", "-DataDir", "data/soak_testnet_v2")
    joined = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, joined
    assert "[DRY-RUN]" in joined
    assert "watchdog.py --once" in joined
    assert "StartWhenAvailable" in joined


@pytest.mark.windows_only
def test_supervisor_verify_reports_not_registered() -> None:
    # Read-only: use a unique task name so it cannot collide with a real one.
    proc = _ps("-Verify", "-TaskName", "SigForge-WP08E-Test-Nonexistent")
    joined = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 1, joined
    assert "NOT REGISTERED" in joined


@pytest.mark.windows_only
def test_supervisor_unregister_dry_run() -> None:
    proc = _ps(
        "-Unregister",
        "-WhatIf",
        "-TaskName",
        "SigForge-WP08E-Test-Nonexistent",
    )
    joined = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, joined
    assert "DRY-RUN" in joined or "NOT REGISTERED" in joined


def test_watchdog_detects_dead_service_then_dedup(tmp_path) -> None:
    """Supervised CLI: dead service -> alert once; restart -> dedup suppresses."""
    hb = tmp_path / "heartbeat.json"
    state = tmp_path / "watchdog_state.json"

    first = _wd(
        [
            "--once",
            "--no-feishu",
            "--heartbeat",
            str(hb),
            "--state",
            str(state),
        ]
    )
    assert first.returncode == 2, first.stdout + first.stderr
    body = json.loads(first.stdout)
    assert body["status"] == "missing"
    assert [a["alert_type"] for a in body["alerts"]] == ["heartbeat_missing"]

    second = _wd(
        [
            "--once",
            "--no-feishu",
            "--heartbeat",
            str(hb),
            "--state",
            str(state),
        ]
    )
    assert second.returncode == 0, second.stdout + second.stderr
    assert json.loads(second.stdout)["alerts"] == []


def test_watchdog_recovery_alert_exactly_once(tmp_path) -> None:
    hb = tmp_path / "heartbeat.json"
    state = tmp_path / "watchdog_state.json"

    _wd(["--once", "--no-feishu", "--heartbeat", str(hb), "--state", str(state)])

    write_heartbeat(_current_process_hb(), hb)
    recovered = _wd(
        [
            "--once",
            "--no-feishu",
            "--heartbeat",
            str(hb),
            "--state",
            str(state),
        ]
    )
    assert recovered.returncode == 2, recovered.stdout + recovered.stderr
    body = json.loads(recovered.stdout)
    assert [a["alert_type"] for a in body["alerts"]] == ["service_recovered"]

    again = _wd(
        [
            "--once",
            "--no-feishu",
            "--heartbeat",
            str(hb),
            "--state",
            str(state),
        ]
    )
    assert again.returncode == 0, again.stdout + again.stderr
    assert json.loads(again.stdout)["alerts"] == []


def test_watchdog_detects_stale_service(tmp_path) -> None:
    hb = tmp_path / "heartbeat.json"
    state = tmp_path / "watchdog_state.json"
    write_heartbeat(_current_process_hb(age_sec=240), hb)

    proc = _wd(
        [
            "--once",
            "--no-feishu",
            "--heartbeat",
            str(hb),
            "--state",
            str(state),
            "--stale",
            "120",
        ]
    )
    assert proc.returncode == 2, proc.stdout + proc.stderr
    body = json.loads(proc.stdout)
    assert body["status"] == "stale"
    assert [a["alert_type"] for a in body["alerts"]] == ["heartbeat_stale"]


def test_watchdog_has_no_execution_flags() -> None:
    from scripts.ops.watchdog import _parse_args

    ns = _parse_args([])
    banned = {"execute", "flatten", "cancel", "kill", "recover", "submit", "order", "trade"}
    hits = banned & set(vars(ns))
    assert not hits, f"watchdog must not expose execution flags: {hits}"
