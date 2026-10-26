"""WP-02: Runtime heartbeat + /health status model (TDD)."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.application.runtime_health import (
    HeartbeatPayload,
    compute_health_status,
    heartbeat_age_sec,
    heartbeat_is_fresh,
    write_heartbeat,
)


def _payload(**overrides) -> HeartbeatPayload:
    base = HeartbeatPayload(
        service_instance_id="svc-test",
        pid=os.getpid(),
        started_at=datetime.now(timezone.utc).isoformat(),
        last_heartbeat_at=datetime.now(timezone.utc).isoformat(),
        uptime_sec=5,
        profile_role="analysis",
        runtime_mode="paper",
        git_revision="abc123",
        process_status="running",
        safety_state="NORMAL",
        truth_status=True,
        pending_approval_count=0,
        heartbeat_schema_version=1,
    )
    return base.model_copy(update=overrides)


def test_heartbeat_schema_fields_present(tmp_path):
    """Heartbeat JSON must contain every required field (read-only observability)."""
    path = tmp_path / "health" / "sigforge_heartbeat.json"
    write_heartbeat(_payload(), path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    for field in [
        "service_instance_id",
        "pid",
        "started_at",
        "last_heartbeat_at",
        "uptime_sec",
        "profile_role",
        "runtime_mode",
        "git_revision",
        "process_status",
        "safety_state",
        "truth_status",
        "pending_approval_count",
        "heartbeat_schema_version",
    ]:
        assert field in raw, f"missing heartbeat field: {field}"
    assert raw["heartbeat_schema_version"] == 1


def test_heartbeat_freshness():
    fresh = heartbeat_is_fresh(_payload(), max_age_sec=30)
    assert fresh is True

    stale = heartbeat_is_fresh(
        _payload(last_heartbeat_at=(datetime.now(timezone.utc) - timedelta(seconds=90)).isoformat()),
        max_age_sec=30,
    )
    assert stale is False

    assert heartbeat_age_sec(_payload()) >= 0


def test_health_status_healthy_for_analysis_profile():
    status = compute_health_status(
        payload=_payload(profile_role="analysis", truth_status=True, safety_state="NORMAL"),
        heartbeat_max_age_sec=30,
        now=time.time(),
    )
    assert status == "healthy"


def test_health_status_blocked_when_truth_inconsistent():
    status = compute_health_status(
        payload=_payload(profile_role="trading", truth_status=False, safety_state="NORMAL"),
        heartbeat_max_age_sec=30,
        now=time.time(),
    )
    assert status == "blocked"


def test_health_status_blocked_when_safety_halted():
    status = compute_health_status(
        payload=_payload(profile_role="trading", truth_status=True, safety_state="HALTED"),
        heartbeat_max_age_sec=30,
        now=time.time(),
    )
    assert status == "blocked"


def test_health_status_degraded_when_heartbeat_stale():
    status = compute_health_status(
        payload=_payload(
            profile_role="analysis",
            last_heartbeat_at=(datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat(),
        ),
        heartbeat_max_age_sec=30,
        now=time.time(),
    )
    assert status == "degraded"
