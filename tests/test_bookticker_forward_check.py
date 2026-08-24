"""Forward self-collection daily check helpers (liveness + sealed-day)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.layer1_data.sources.bookticker.forward_check import (
    disk_headroom,
    liveness_state,
    monitor_verdict,
    new_sealed_days,
    restart_safety,
)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def test_liveness_fresh_running() -> None:
    base = datetime(2026, 8, 22, 12, 0, 0, tzinfo=timezone.utc)
    hb = {"running": True, "ts": base.isoformat()}
    assert liveness_state(hb, now_ms=_ms(base + timedelta(seconds=5))) == "RUNNING"


def test_liveness_stale_running() -> None:
    base = datetime(2026, 8, 22, 12, 0, 0, tzinfo=timezone.utc)
    hb = {"running": True, "ts": base.isoformat()}
    assert liveness_state(
        hb, now_ms=_ms(base + timedelta(seconds=60))
    ) == "STALE"


def test_liveness_stopped_and_missing() -> None:
    base = datetime(2026, 8, 22, 12, 0, 0, tzinfo=timezone.utc)
    hb = {"running": False, "ts": base.isoformat()}
    assert liveness_state(hb, now_ms=_ms(base)) == "STOPPED"
    assert liveness_state(None, now_ms=_ms(base)) == "NOT_RUNNING"


def test_new_sealed_days_detection() -> None:
    current = {
        "2026-08-21": {"sealed": True},
        "2026-08-22": {"sealed": True},
    }
    assert new_sealed_days(current, previous_sealed={"2026-08-21"}) == [
        "2026-08-22"
    ]
    assert new_sealed_days(current, previous_sealed={"2026-08-21", "2026-08-22"}) == []


def test_restart_safety_healthy_no_action() -> None:
    d = restart_safety(
        heartbeat_state="RUNNING",
        process_alive=True,
        current_day_files_exist=True,
        current_day_sealed=False,
    )
    assert d["verdict"] == "HEALTHY"


def test_restart_safety_stale_with_alive_process_is_alert() -> None:
    d = restart_safety(
        heartbeat_state="STALE",
        process_alive=True,
        current_day_files_exist=True,
        current_day_sealed=False,
    )
    assert d["verdict"] == "ALERT"
    assert "investigate" in d["reason"]


def test_restart_safety_dead_process_with_partial_day_blocked() -> None:
    d = restart_safety(
        heartbeat_state="STALE",
        process_alive=False,
        current_day_files_exist=True,
        current_day_sealed=False,
    )
    assert d["verdict"] == "RESTART_BLOCKED"
    assert "WORM" in d["reason"]


def test_restart_safety_dead_process_no_files_safe() -> None:
    d = restart_safety(
        heartbeat_state="NOT_RUNNING",
        process_alive=False,
        current_day_files_exist=False,
        current_day_sealed=False,
    )
    assert d["verdict"] == "RESTART_SAFE"


def test_restart_safety_dead_process_sealed_day_safe() -> None:
    d = restart_safety(
        heartbeat_state="STALE",
        process_alive=False,
        current_day_files_exist=False,
        current_day_sealed=True,
    )
    assert d["verdict"] == "RESTART_SAFE"


def test_disk_headroom_thresholds() -> None:
    assert disk_headroom(free_gb=30.0, forward_root_gb=1.0)["verdict"] == "OK"
    assert disk_headroom(free_gb=8.0, forward_root_gb=1.0)["verdict"] == "WARN"
    assert disk_headroom(free_gb=3.0, forward_root_gb=1.0)["verdict"] == "CRIT"
    assert disk_headroom(free_gb=30.0, forward_root_gb=35.0)["verdict"] == "OVER"


def test_monitor_verdict_healthy() -> None:
    v = monitor_verdict(
        restart={"verdict": "HEALTHY", "reason": "ok"},
        disk={"verdict": "OK", "reason": "ok"},
    )
    assert v["verdict"] == "HEALTHY"
    assert v["exit_code"] == 0


def test_monitor_verdict_alert_and_blocked() -> None:
    v = monitor_verdict(
        restart={"verdict": "RESTART_BLOCKED", "reason": "WORM partial day"},
        disk={"verdict": "CRIT", "reason": "low"},
    )
    assert v["verdict"] == "ALERT"
    assert v["exit_code"] != 0
