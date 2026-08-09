"""P1-2: watchdog truth-drift detection tests."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psutil

from sigforge.application.watchdog import (
    load_truth_state,
    run_watchdog_once,
    truth_drift_conditions,
)


def _truth(**overrides) -> dict:
    base = {
        "truth_verified": True,
        "opens_blocked": False,
        "recovery_state": "synced",
        "reconciliation_pass": True,
        "sev1_count": 0,
    }
    base.update(overrides)
    return base


def _write_heartbeat(path: Path, *, truth_status: bool = True) -> None:
    now = datetime.now(timezone.utc)
    # Deterministic identity: started_at must match the real pytest process
    # create_time so probe_process_alive's ±30s identity window holds in any
    # run mode (fresh / full suite / CI), not only in short-lived processes.
    created = datetime.fromtimestamp(
        psutil.Process(os.getpid()).create_time(), tz=timezone.utc
    )
    payload = {
        "service_instance_id": "svc-truth",
        "pid": os.getpid(),
        "started_at": created.isoformat(),
        "last_heartbeat_at": (now - timedelta(seconds=5)).isoformat(),
        "uptime_sec": max(0.0, (now - created).total_seconds()),
        "profile_role": "trading",
        "runtime_mode": "testnet",
        "git_revision": "abc",
        "process_status": "running",
        "safety_state": "normal",
        "truth_status": truth_status,
        "pending_approval_count": 0,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _write_truth(db: Path, truth: dict) -> None:
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE IF NOT EXISTS app_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    con.execute(
        "INSERT OR REPLACE INTO app_state (key, value) VALUES ('execution_truth_state', ?)",
        (json.dumps(truth),),
    )
    con.commit()
    con.close()


def test_truth_drift_conditions() -> None:
    assert truth_drift_conditions(_truth()) == []
    assert truth_drift_conditions(_truth(truth_verified=False)) == [
        ("truth_unverified", "truth_verified != true")
    ]
    assert truth_drift_conditions(_truth(recovery_state="mismatch")) == [
        ("truth_state_drift", "recovery_state=mismatch")
    ]
    assert truth_drift_conditions(_truth(opens_blocked=True)) == [
        ("opens_blocked", "opens_blocked=true")
    ]
    assert truth_drift_conditions(_truth(sev1_count=2)) == [
        ("truth_sev1", "sev1_count=2")
    ]
    assert truth_drift_conditions(None) == []


def test_load_truth_state_readonly(tmp_path) -> None:
    db = tmp_path / "sigforge.db"
    _write_truth(db, _truth(truth_verified=False, recovery_state="mismatch"))
    loaded = load_truth_state(tmp_path)
    assert loaded is not None and loaded["truth_verified"] is False


def test_run_watchdog_once_truth_drift(tmp_path) -> None:
    hb = tmp_path / "heartbeat.json"
    state = tmp_path / "watchdog_state.json"
    _write_heartbeat(hb)
    _write_truth(
        tmp_path / "sigforge.db",
        _truth(truth_verified=False, opens_blocked=True, recovery_state="mismatch"),
    )

    first = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        data_dir=tmp_path,
        dry_run=True,
    )
    types = {a.alert_type for a in first.alerts}
    assert {"truth_unverified", "opens_blocked", "truth_state_drift"} <= types

    second = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        data_dir=tmp_path,
        dry_run=True,
    )
    assert not [a for a in second.alerts if a.status == "raised"]

    _write_truth(tmp_path / "sigforge.db", _truth())
    third = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        data_dir=tmp_path,
        dry_run=True,
    )
    recovered = [a for a in third.alerts if a.status == "recovered"]
    assert len(recovered) >= 3


def test_watchdog_cli_has_data_dir() -> None:
    from pathlib import Path

    text = Path("scripts/ops/watchdog.py").read_text(encoding="utf-8")
    assert "--data-dir" in text
    assert "data_dir=args.data_dir" in text
