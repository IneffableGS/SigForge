"""WP-08D: startup heartbeat (F1) + simulated reboot/state drills.

F1: serve-trading must write a heartbeat (process_status=recovering) BEFORE
startup recovery so the watchdog never misclassifies the service as missing
during the recovery window. Simulated reboot drills verify instance_id change,
recovery-once and dedup survival across process restarts (state layer only;
NOT a real Windows reboot).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from sigforge.application.runtime_health import (
    HeartbeatPayload,
    build_heartbeat_payload,
    write_heartbeat,
)

ROOT = Path(__file__).resolve().parents[1]


def _hb(
    *,
    instance: str = "svc-d",
    pid: int | None = None,
    age_sec: float = 5.0,
    truth: bool | None = None,
    profile: str = "trading",
    status: str = "running",
) -> HeartbeatPayload:
    import psutil

    now = datetime.now(timezone.utc)
    try:
        created = datetime.fromtimestamp(
            psutil.Process(pid or os.getpid()).create_time(), tz=timezone.utc
        )
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        created = now - timedelta(seconds=600)
    return HeartbeatPayload(
        service_instance_id=instance,
        pid=pid or os.getpid(),
        started_at=created.isoformat(),
        last_heartbeat_at=(now - timedelta(seconds=age_sec)).isoformat(),
        uptime_sec=600,
        profile_role=profile,
        runtime_mode="testnet",
        git_revision="abc",
        process_status=status,
        safety_state="normal",
        truth_status=truth,
        pending_approval_count=0,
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


def _wd_args(hb: Path, state: Path) -> list[str]:
    return [
        "--once",
        "--no-feishu",
        "--heartbeat",
        str(hb),
        "--state",
        str(state),
    ]


# ---------------------------------------------------------------- F1 (RED)


def test_build_heartbeat_payload_supports_recovering_status() -> None:
    """F1: heartbeat schema must express the recovering status."""
    app = SimpleNamespace(
        settings=SimpleNamespace(profile_role="trading"),
        repository=None,
        pipeline=None,
        mode="testnet",
        state=SimpleNamespace(started_at=datetime.now(timezone.utc).isoformat()),
    )
    payload = build_heartbeat_payload(app, process_status="recovering")
    assert payload.process_status == "recovering"
    assert build_heartbeat_payload(app).process_status == "running"


def test_write_startup_heartbeat_creates_recovering_file(tmp_path) -> None:
    from sigforge.application.trading_runtime import write_startup_heartbeat

    sf = SimpleNamespace(
        data_dir=tmp_path,
        settings=SimpleNamespace(profile_role="trading"),
        repository=None,
        pipeline=None,
        mode="testnet",
    )
    path = write_startup_heartbeat(sf)
    assert path is not None and path.exists()
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["process_status"] == "recovering"
    assert raw["heartbeat_schema_version"] == 1
    assert raw["service_instance_id"]


def test_cmd_serve_trading_heartbeat_before_recovery(monkeypatch, tmp_path) -> None:
    import uvicorn

    import sigforge.cli.analysis as ca

    calls: list[str] = []
    fake_sf = SimpleNamespace(
        data_dir=tmp_path,
        mode="testnet",
        settings=SimpleNamespace(profile_role="trading"),
    )
    monkeypatch.setattr(ca, "_serve_trading_validate", lambda cfg, mode: None)
    monkeypatch.setattr(
        "sigforge.application.factory.build_app",
        lambda *a, **k: fake_sf,
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.write_startup_heartbeat",
        lambda sf: calls.append("heartbeat"),
    )
    monkeypatch.setattr(
        "sigforge.application.trading_runtime.run_trading_startup_recovery",
        lambda sf: calls.append("recovery") or {"phase": "ready", "reason": "x"},
    )
    monkeypatch.setattr(
        uvicorn,
        "run",
        lambda app, **kwargs: calls.append("uvicorn"),
    )

    args = SimpleNamespace(
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path),
        env="demo",
        mode=None,
        host="127.0.0.1",
        port=8123,
        watch=False,
        confirm_live=False,
    )
    assert ca.cmd_serve_trading(args) == 0
    assert calls == ["heartbeat", "recovery", "uvicorn"]


def test_watchdog_not_missing_during_recovery(tmp_path) -> None:
    """F1: a fresh recovering heartbeat must NOT be classified as missing."""
    hb = tmp_path / "heartbeat.json"
    state = tmp_path / "watchdog_state.json"
    write_heartbeat(_hb(status="recovering", truth=False), hb)

    proc = _wd(_wd_args(hb, state))
    assert proc.returncode in (0, 2), proc.stdout + proc.stderr
    body = json.loads(proc.stdout)
    assert body["status"] != "missing"
    alert_types = [a["alert_type"] for a in body["alerts"]]
    assert "heartbeat_missing" not in alert_types


# ---------------------------------------------------------------- simulated reboot


def test_simulated_reboot_instance_change_recovery_once(tmp_path) -> None:
    """Reboot state-layer: old instance alert -> new instance -> recovery once."""
    hb = tmp_path / "heartbeat.json"
    state = tmp_path / "watchdog_state.json"

    # Pre-reboot: old instance dead/stale -> alert persisted in state file.
    write_heartbeat(_hb(instance="svc-old", pid=999_999, age_sec=5), hb)
    first = _wd(_wd_args(hb, state))
    assert first.returncode == 2, first.stdout + first.stderr
    assert json.loads(first.stdout)["alerts"][0]["alert_type"] == "process_dead"

    # Post-reboot: new instance healthy -> recovery alert exactly once.
    write_heartbeat(_hb(instance="svc-new", age_sec=5, truth=True), hb)
    second = _wd(_wd_args(hb, state))
    assert second.returncode == 2, second.stdout + second.stderr
    body = json.loads(second.stdout)
    assert [a["alert_type"] for a in body["alerts"]] == ["service_recovered"]

    third = _wd(_wd_args(hb, state))
    assert third.returncode == 0, third.stdout + third.stderr
    assert json.loads(third.stdout)["alerts"] == []


def test_simulated_reboot_dedup_survives_restart(tmp_path) -> None:
    """Reboot state-layer: alert dedup state persists across CLI restarts."""
    hb = tmp_path / "heartbeat.json"
    state = tmp_path / "watchdog_state.json"
    write_heartbeat(_hb(instance="svc-s", age_sec=240, truth=True), hb)

    first = _wd(_wd_args(hb, state) + ["--stale", "120"])
    assert first.returncode == 2, first.stdout + first.stderr
    assert [a["alert_type"] for a in json.loads(first.stdout)["alerts"]] == [
        "heartbeat_stale"
    ]

    # Simulated restart: new process, same state file -> suppressed.
    second = _wd(_wd_args(hb, state) + ["--stale", "120"])
    assert second.returncode == 0, second.stdout + second.stderr
    assert json.loads(second.stdout)["alerts"] == []
