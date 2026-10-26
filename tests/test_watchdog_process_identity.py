"""WP-08F F-5 B2: heartbeat started_at must match the real process identity.

Regression: a healthy serve-trading process must never be misclassified as
dead by the watchdog PID-reuse guard. The heartbeat's ``started_at`` must be
stable and equal to the process creation time, not "now" on every write.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from types import SimpleNamespace

import psutil

from sigforge.application.runtime_health import build_heartbeat_payload, write_heartbeat
from sigforge.application.watchdog import run_watchdog_once


def _app() -> SimpleNamespace:
    return SimpleNamespace(
        settings=SimpleNamespace(profile_role="trading"),
        repository=SimpleNamespace(
            load_safety_state=lambda: {"state": "normal"},
            load_execution_truth_state=lambda: {"truth_verified": True},
        ),
        mode="testnet",
        binance_environment=None,
        env=None,
    )


def _process_created_iso() -> str:
    created = datetime.fromtimestamp(
        psutil.Process(os.getpid()).create_time(), tz=timezone.utc
    )
    return created.isoformat()


# ---------------------------------------------------------------------------
# RED: started_at must equal the real process creation time
# ---------------------------------------------------------------------------


def test_heartbeat_started_at_matches_process_creation():
    payload = build_heartbeat_payload(_app())
    created = datetime.fromisoformat(_process_created_iso())
    hb_started = datetime.fromisoformat(payload.started_at)
    # Before B2 fix this is uptime (>> 30s) and the watchdog guard fails.
    assert abs((created - hb_started).total_seconds()) < 1.0


# ---------------------------------------------------------------------------
# RED: watchdog must not classify a healthy process as dead
# ---------------------------------------------------------------------------


def test_watchdog_does_not_misclassify_healthy_process_as_dead(tmp_path):
    hb_path = tmp_path / "heartbeat.json"
    state_path = tmp_path / "watchdog_state.json"
    payload = build_heartbeat_payload(_app())
    write_heartbeat(payload, hb_path)

    result = run_watchdog_once(
        heartbeat_path=hb_path,
        state_path=state_path,
        degraded_threshold_sec=45,
        stale_threshold_sec=120,
        cooldown_sec=3600,
        notifier=None,
        dry_run=True,
    )
    # A healthy fresh heartbeat from the current process must not be dead.
    assert result.observation.status != "dead", (
        f"healthy process misclassified as dead: {result.observation.reason}"
    )


# ---------------------------------------------------------------------------
# Regression: the PID-reuse guard still catches forged identities
# ---------------------------------------------------------------------------


def test_pid_reuse_guard_still_detects_mismatched_identity(tmp_path):
    from sigforge.application.runtime_health import HeartbeatPayload

    hb_path = tmp_path / "heartbeat.json"
    state_path = tmp_path / "watchdog_state.json"
    now = datetime.now(timezone.utc)
    # started_at far in the past: real process was created later -> mismatch.
    forged = HeartbeatPayload(
        service_instance_id="svc-forged",
        pid=os.getpid(),
        started_at=(now.replace(tzinfo=None) - __import__("datetime").timedelta(hours=1))
        .replace(tzinfo=timezone.utc)
        .isoformat(),
        last_heartbeat_at=now.isoformat(),
        uptime_sec=3600,
        profile_role="trading",
        runtime_mode="testnet",
        git_revision="x",
        process_status="running",
        safety_state="normal",
        truth_status=True,
        pending_approval_count=0,
    )
    write_heartbeat(forged, hb_path)
    result = run_watchdog_once(
        heartbeat_path=hb_path,
        state_path=state_path,
        degraded_threshold_sec=45,
        stale_threshold_sec=120,
        cooldown_sec=3600,
        notifier=None,
        dry_run=True,
    )
    # PID is alive but identity mismatches: watchdog must NOT treat it as healthy.
    assert result.observation.status in {"dead", "blocked", "degraded"}
