"""WP-05: Runtime watchdog / health / alerting (TDD).

Watchdog contract: OBSERVE -> DETECT -> ALERT only. It must never execute
trades, modify Truth, modify Safety, or touch the execution pipeline.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sigforge.application.runtime_health import HeartbeatPayload, build_heartbeat_payload, write_heartbeat
from sigforge.application.watchdog import (
    WatchdogAlertManager,
    WatchdogStateStore,
    observe_service,
    run_watchdog_once,
)


def _hb(
    *,
    instance: str = "svc-a",
    pid: int | None = None,
    age_sec: float = 5.0,
    profile: str = "analysis",
    safety: str = "normal",
    truth: bool | None = True,
    started_ago_sec: float = 600.0,
) -> HeartbeatPayload:
    now = datetime.now(timezone.utc)
    return HeartbeatPayload(
        service_instance_id=instance,
        pid=pid if pid is not None else os.getpid(),
        started_at=(now - timedelta(seconds=started_ago_sec)).isoformat(),
        last_heartbeat_at=(now - timedelta(seconds=age_sec)).isoformat(),
        uptime_sec=started_ago_sec,
        profile_role=profile,
        runtime_mode="paper",
        git_revision="abc123",
        process_status="running",
        safety_state=safety,
        truth_status=truth,
        pending_approval_count=0,
    )


def _hb_current_process(*, age_sec: float = 5.0) -> HeartbeatPayload:
    """Heartbeat whose started_at matches the CURRENT (pytest) process, so the
    real psutil probe in a subprocess sees a valid process identity."""
    import psutil

    created = datetime.fromtimestamp(
        psutil.Process(os.getpid()).create_time(), tz=timezone.utc
    )
    return _hb(
        instance="svc-cli",
        age_sec=age_sec,
        started_ago_sec=0,
    ).model_copy(update={"started_at": created.isoformat()})


def _paths(tmp_path):
    hb = tmp_path / "heartbeat.json"
    state = tmp_path / "watchdog_state.json"
    return hb, state


def _alive_probe(pid, started_at=None):
    """Default probe: same process => alive + identity ok."""
    return (pid == os.getpid(), True)


# ---------------------------------------------------------------- A - D


def test_healthy_heartbeat_no_alert(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(), hb)
    result = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        probe=_alive_probe,
    )
    assert result.observation.status == "healthy"
    assert result.alerts == []


def test_aging_heartbeat_is_degraded(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=60), hb)
    result = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        degraded_threshold_sec=45,
        stale_threshold_sec=120,
        probe=_alive_probe,
    )
    assert result.observation.status == "degraded"
    assert [a.alert_type for a in result.alerts] == ["service_degraded"]
    assert result.alerts[0].severity == "SEV2"


def test_stale_heartbeat_alerts(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    result = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        stale_threshold_sec=120,
        probe=_alive_probe,
    )
    assert result.observation.status == "stale"
    assert [a.alert_type for a in result.alerts] == ["heartbeat_stale"]
    assert result.alerts[0].severity == "SEV1"


def test_missing_heartbeat_alerts(tmp_path):
    hb, state = _paths(tmp_path)
    result = run_watchdog_once(heartbeat_path=hb, state_path=state, probe=_alive_probe)
    assert result.observation.status == "missing"
    assert [a.alert_type for a in result.alerts] == ["heartbeat_missing"]


def test_malformed_heartbeat_alerts(tmp_path):
    hb, state = _paths(tmp_path)
    hb.write_text("{not-json", encoding="utf-8")
    result = run_watchdog_once(heartbeat_path=hb, state_path=state, probe=_alive_probe)
    assert result.observation.status == "malformed"
    assert [a.alert_type for a in result.alerts] == ["heartbeat_malformed"]


# ---------------------------------------------------------------- F - G


def test_process_dead_alerts(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(pid=999_999, age_sec=5), hb)
    result = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        probe=lambda pid, sa: (False, False),
    )
    assert result.observation.status == "dead"
    assert [a.alert_type for a in result.alerts] == ["process_dead"]


def test_pid_reuse_identity_mismatch_not_trusted(tmp_path):
    """Heartbeat from an old instance whose PID was reused must not be trusted."""
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(pid=os.getpid(), age_sec=5), hb)
    result = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        probe=lambda pid, sa: (True, False),  # pid alive but identity mismatch
    )
    assert result.observation.status == "dead"
    assert result.observation.identity_mismatch is True
    assert [a.alert_type for a in result.alerts] == ["process_dead"]


# ---------------------------------------------------------------- H - L


def test_alert_dedup_n_checks_one_alert(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    total = 0
    for _ in range(5):
        result = run_watchdog_once(
            heartbeat_path=hb,
            state_path=state,
            stale_threshold_sec=120,
            cooldown_sec=3600,
            probe=_alive_probe,
        )
        total += len(result.alerts)
    assert total == 1


def test_dedup_survives_watchdog_restart(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    first = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    assert len(first.alerts) == 1
    # New manager / store over the same state file => dedup preserved.
    second = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    assert second.alerts == []


def test_recovery_emits_single_recovery_alert(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    raised = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    assert [a.alert_type for a in raised.alerts] == ["heartbeat_stale"]

    write_heartbeat(_hb(age_sec=5), hb)
    recovered = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    assert [a.alert_type for a in recovered.alerts] == ["service_recovered"]
    assert recovered.alerts[0].status == "recovered"
    assert recovered.alerts[0].fingerprint == raised.alerts[0].fingerprint


def test_no_duplicate_recovery_alerts(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    run_watchdog_once(heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe)
    write_heartbeat(_hb(age_sec=5), hb)
    run_watchdog_once(heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe)
    again = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    assert again.alerts == []


def test_cooldown_controls_repeat_alerts(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    total = 0
    for _ in range(3):
        result = run_watchdog_once(
            heartbeat_path=hb,
            state_path=state,
            stale_threshold_sec=120,
            cooldown_sec=0,
            probe=_alive_probe,
        )
        total += len(result.alerts)
    assert total == 3


# ---------------------------------------------------------------- M - X


def test_different_failure_types_different_fingerprints(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    stale = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    stale_fp = stale.alerts[0].fingerprint
    write_heartbeat(_hb(age_sec=5), hb)
    run_watchdog_once(heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe)
    missing = run_watchdog_once(
        heartbeat_path=hb.parent / "nope.json",
        state_path=state,
        stale_threshold_sec=120,
        probe=_alive_probe,
    )
    missing_fp = missing.alerts[0].fingerprint
    assert stale_fp != missing_fp


def test_notification_failure_still_logged(tmp_path, caplog):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)

    def _broken(text: str) -> dict:
        raise RuntimeError("feishu boom")

    with caplog.at_level(logging.ERROR):
        result = run_watchdog_once(
            heartbeat_path=hb,
            state_path=state,
            stale_threshold_sec=120,
            probe=_alive_probe,
            notifier=_broken,
        )
    assert len(result.alerts) == 1
    assert any("heartbeat_stale" in r.message for r in caplog.records)


def test_notification_failure_does_not_touch_trading_db(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)

    def _broken(text: str) -> dict:
        return {"ok": False, "error": "boom"}

    run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        stale_threshold_sec=120,
        probe=_alive_probe,
        notifier=_broken,
    )
    # The watchdog must never create or write the trading database.
    assert not (tmp_path / "sigforge.db").exists()
    assert not list(tmp_path.glob("*.db"))


def test_watchdog_has_no_execution_surface():
    """Static guarantee: the watchdog module must not expose OMS/execution hooks."""
    import sigforge.application.watchdog as wd

    for attr in ("oms", "exchange", "pipeline", "execute", "flatten", "submit_order"):
        assert not hasattr(wd, attr), f"watchdog must not expose {attr}"


def test_watchdog_does_not_modify_truth_or_safety(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(), hb)
    run_watchdog_once(heartbeat_path=hb, state_path=state, probe=_alive_probe)
    # No repository / truth / safety files may be created by the watchdog.
    assert not (tmp_path / "sigforge.db").exists()


def test_no_secrets_in_alert_output(tmp_path, monkeypatch):
    monkeypatch.setenv("FEISHU_ENCRYPT_KEY", "super-secret-encrypt-key-123")
    monkeypatch.setenv("FEISHU_VERIFICATION_TOKEN", "super-secret-token-456")
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    result = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    rendered = "\n".join(a.to_text() for a in result.alerts)
    assert "super-secret-encrypt-key-123" not in rendered
    assert "super-secret-token-456" not in rendered


def test_analysis_profile_healthy_without_truth(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(profile="analysis", truth=None), hb)
    result = run_watchdog_once(heartbeat_path=hb, state_path=state, probe=_alive_probe)
    assert result.observation.status == "healthy"


def test_trading_profile_unverified_truth_blocked(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(profile="trading", truth=False), hb)
    result = run_watchdog_once(heartbeat_path=hb, state_path=state, probe=_alive_probe)
    assert result.observation.status == "blocked"
    assert [a.alert_type for a in result.alerts] == ["service_blocked"]
    assert result.alerts[0].severity == "SEV1"


def test_blocked_safety_halted_lowercase(tmp_path):
    """Heartbeat carries lowercase safety values ('halted'); must map to blocked."""
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(safety="halted", profile="trading", truth=True), hb)
    result = run_watchdog_once(heartbeat_path=hb, state_path=state, probe=_alive_probe)
    assert result.observation.status == "blocked"


def test_service_instance_restart_recovery(tmp_path):
    """Old instance alert is resolved once the new instance reports healthy."""
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(instance="svc-old", pid=999_999, age_sec=240), hb)
    raised = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    assert raised.alerts[0].alert_type == "process_dead"
    assert "svc-old" in raised.alerts[0].fingerprint

    write_heartbeat(_hb(instance="svc-new", age_sec=5), hb)
    recovered = run_watchdog_once(
        heartbeat_path=hb, state_path=state, stale_threshold_sec=120, probe=_alive_probe
    )
    assert [a.alert_type for a in recovered.alerts] == ["service_recovered"]
    assert recovered.observation.service_instance_id == "svc-new"


def test_state_persists_across_manager_instances(tmp_path):
    """Cross-process semantics: a fresh manager over the same state file
    continues suppressing the active alert."""
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    obs1 = observe_service(hb, stale_threshold_sec=120, probe=_alive_probe)
    mgr1 = WatchdogAlertManager(WatchdogStateStore(state), cooldown_sec=3600)
    assert len(mgr1.transition(obs1)) == 1

    obs2 = observe_service(hb, stale_threshold_sec=120, probe=_alive_probe)
    mgr2 = WatchdogAlertManager(WatchdogStateStore(state), cooldown_sec=3600)
    assert mgr2.transition(obs2) == []


def test_heartbeat_instance_id_stable_per_process(monkeypatch):
    """WP-05: instance id must be stable for one process run and change on restart."""
    import sigforge.application.runtime_health as rh

    def _app():
        return SimpleNamespace(
            settings=SimpleNamespace(profile_role="analysis"),
            repository=None,
            pipeline=None,
            mode="paper",
            state=SimpleNamespace(started_at=datetime.now(timezone.utc).isoformat()),
        )

    first = build_heartbeat_payload(_app())
    second = build_heartbeat_payload(_app())
    assert first.service_instance_id == second.service_instance_id

    monkeypatch.setattr(rh, "_service_instance_id", None)  # simulated restart
    third = build_heartbeat_payload(_app())
    assert third.service_instance_id != first.service_instance_id


def test_health_status_blocked_lowercase_safety():
    from sigforge.application.runtime_health import compute_health_status

    payload = _hb(safety="halted", profile="trading", truth=True)
    assert compute_health_status(payload, heartbeat_max_age_sec=30) == "blocked"


def test_watchdog_config_default_off():
    """Watchdog must be fail-closed by default in shipped configs."""
    from sigforge.core.config.settings import WatchdogSettings, load_sigforge_settings

    assert WatchdogSettings().enabled is False
    for config_dir in ("config", "config/soak_testnet"):
        settings = load_sigforge_settings(config_dir)
        assert settings.observability.watchdog.enabled is False


def test_dry_run_does_not_send_notification(tmp_path):
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb(age_sec=240), hb)
    sent: list[str] = []

    def _notifier(text: str) -> dict:
        sent.append(text)
        return {"ok": True}

    result = run_watchdog_once(
        heartbeat_path=hb,
        state_path=state,
        stale_threshold_sec=120,
        probe=_alive_probe,
        notifier=_notifier,
        dry_run=True,
    )
    assert len(result.alerts) == 1
    assert sent == []
    assert result.notifier_results[0].get("dry_run") is True


def test_watchdog_script_dry_run_once(tmp_path):
    """CLI: --once --dry-run emits a structured summary without sending."""
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "watchdog.py"
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb_current_process(age_sec=240), hb)
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--once",
            "--dry-run",
            "--heartbeat",
            str(hb),
            "--state",
            str(state),
            "--stale",
            "120",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 2, proc.stderr
    out = json.loads(proc.stdout)
    assert out["status"] == "stale"
    assert [a["alert_type"] for a in out["alerts"]] == ["heartbeat_stale"]
    assert out["notifier_results"][0].get("dry_run") is True


def test_watchdog_script_healthy_exit_zero(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "ops" / "watchdog.py"
    hb, state = _paths(tmp_path)
    write_heartbeat(_hb_current_process(), hb)
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--once",
            "--dry-run",
            "--heartbeat",
            str(hb),
            "--state",
            str(state),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["status"] == "healthy"
