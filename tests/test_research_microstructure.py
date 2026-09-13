"""Research-only tests for L1 BBO/trades forward collector."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "scripts/research/microstructure/collector.py"


def _mod():
    spec = importlib.util.spec_from_file_location("micro_collector", MOD)
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


def _bbo() -> dict:
    return {
        "e": "bookTicker",
        "u": 123,
        "s": "BTCUSDT",
        "b": "100.0",
        "B": "1.0",
        "a": "100.1",
        "A": "2.0",
        "T": 1700000000000,
        "E": 1700000000000,
    }


def _trade() -> dict:
    return {
        "e": "trade",
        "t": 55,
        "s": "BTCUSDT",
        "p": "100.05",
        "q": "0.5",
        "T": 1700000000000,
        "m": False,
    }


def test_parse_bbo_valid() -> None:
    m = _mod()
    rec = m.parse_event(_bbo(), local_ms=1)
    assert rec["event_type"] == "bbo"
    assert rec["bid_price"] == 100.0
    assert rec["ask_price"] == 100.1
    assert rec["market"] == "usdt-m-futures"


def test_invalid_bbo_bid_above_ask_rejected() -> None:
    m = _mod()
    msg = _bbo()
    msg["b"] = "100.5"
    assert m.parse_event(msg, local_ms=1) is None


def test_missing_trade_id_rejected() -> None:
    m = _mod()
    msg = _trade()
    del msg["t"]
    assert m.parse_event(msg, local_ms=1) is None


def test_dedupe_same_event_identity(tmp_path) -> None:
    m = _mod()
    store = m.DailyJsonlStore(tmp_path)
    rec = m.parse_event(_bbo(), local_ms=1)
    assert rec is not None
    store.write(rec)
    store.write(rec)
    assert store.duplicate_count == 1


def test_restart_dedupes_from_partition(tmp_path) -> None:
    m = _mod()
    rec = m.parse_event(_bbo(), local_ms=1)
    assert rec is not None
    m.DailyJsonlStore(tmp_path).write(rec)
    store2 = m.DailyJsonlStore(tmp_path)
    store2.write(rec)
    assert store2.duplicate_count == 1
    files = list(tmp_path.rglob("*.jsonl"))
    assert len(files) == 1
    assert len(files[0].read_text(encoding="utf-8").splitlines()) == 1


def test_malformed_json_rejected(tmp_path) -> None:
    m = _mod()
    assert m.parse_event("not json", local_ms=1) is None


def _health_mod():
    spec = importlib.util.spec_from_file_location(
        "micro_health", MOD.parent / "health.py"
    )
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


def test_phase13_stale_collector_is_not_reported_healthy() -> None:
    h = _health_mod()
    health = h.CollectorHealth()
    health.observe_event(now=100.0, exchange_ms=1000)
    snap = health.snapshot(now=130.0, connected=True)
    assert snap["exchange_event_advancing"] is True
    assert snap["stale"] is False
    stale = health.snapshot(now=100.0 + h.STALE_AFTER_SEC + 1, connected=True)
    assert stale["stale"] is True
    assert stale["exchange_event_advancing"] is False
    assert stale["healthy"] is False


def test_stale_becomes_fatal_and_fail_closed() -> None:
    h = _health_mod()
    health = h.CollectorHealth()
    health.observe_event(now=100.0, exchange_ms=1000)
    snap = health.snapshot(now=100.0 + h.FATAL_AFTER_SEC + 1, connected=True)
    assert snap["fatal"] is True
    assert "stale" in snap["fatal_reason"]


def test_writer_stall_detected_when_events_received_not_persisted() -> None:
    h = _health_mod()
    health = h.CollectorHealth()
    health.observe_event(now=100.0, exchange_ms=1000)
    health.observe_writer(now=100.0, received=10, persisted=10)
    health.observe_writer(
        now=100.0 + h.WRITER_STALL_AFTER_SEC + 1, received=50, persisted=10
    )
    snap = health.snapshot(now=100.0 + h.WRITER_STALL_AFTER_SEC + 1, connected=True)
    assert snap["fatal"] is True
    assert "writer" in snap["fatal_reason"]


def test_heartbeat_written_without_new_events(tmp_path, monkeypatch) -> None:
    import asyncio

    m = _mod()
    payload = json.dumps(_bbo())

    class _FakeWS:
        def __init__(self) -> None:
            self.calls = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def recv(self):
            self.calls += 1
            if self.calls == 1:
                return payload
            raise asyncio.TimeoutError()

    monkeypatch.setattr(m.websockets, "connect", lambda *a, **k: _FakeWS())
    hb = tmp_path / "heartbeat.json"
    stats = asyncio.run(
        m.run_collector(seconds=1, output_root=tmp_path / "raw", heartbeat_path=hb)
    )
    assert stats["persisted"] == 1
    data = json.loads(hb.read_text(encoding="utf-8"))
    assert "websocket_connected" in data
    assert "exchange_event_advancing" in data
    assert "healthy" in data


def _supervisor_mod():
    spec = importlib.util.spec_from_file_location(
        "micro_supervisor", MOD.parent / "supervisor.py"
    )
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = m
    sys.path.insert(0, str(MOD.parent))
    spec.loader.exec_module(m)
    return m


def test_supervisor_window_is_48h() -> None:
    from datetime import datetime, timezone

    s = _supervisor_mod()
    start = datetime(2026, 9, 11, tzinfo=timezone.utc)
    assert s.window_end(start) == datetime(2026, 9, 13, tzinfo=timezone.utc)
    assert s.WINDOW_HOURS == 48


def _watchdog_mod():
    spec = importlib.util.spec_from_file_location(
        "micro_watchdog", MOD.parent / "watchdog.py"
    )
    m = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = m
    sys.path.insert(0, str(MOD.parent))
    spec.loader.exec_module(m)
    return m


def test_procutil_lock_excludes_second_holder(tmp_path) -> None:
    s = _supervisor_mod()
    procutil = s.procutil
    lock = tmp_path / "supervisor.lock"
    with procutil.single_instance_lock(lock) as first:
        assert first is True
        with procutil.single_instance_lock(lock) as second:
            assert second is False
    with procutil.single_instance_lock(lock) as again:
        assert again is True


def test_procutil_pid_alive_detects_self_and_missing(tmp_path) -> None:
    import os

    s = _supervisor_mod()
    assert s.procutil.pid_alive(os.getpid()) is True
    assert s.procutil.pid_alive(999_999_999) is False
    assert s.procutil.pid_alive(None) is False


def test_supervisor_marks_stale_child_unhealthy() -> None:
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 11, 12, 0, tzinfo=timezone.utc)
    stale = {
        "pid": 4242,
        "websocket_connected": True,
        "exchange_event_advancing": False,
        "fatal": False,
        "last_heartbeat_time": (now - timedelta(seconds=300)).isoformat(),
    }
    ok, reason = s.evaluate_child(stale, now=now, expected_pid=4242)
    assert ok is False
    assert "stale" in reason


def test_supervisor_allows_startup_warmup_grace() -> None:
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 11, 12, 0, tzinfo=timezone.utc)
    warm = {
        "pid": 4242,
        "websocket_connected": True,
        "exchange_event_advancing": False,
        "fatal": False,
        "last_heartbeat_time": now.isoformat(),
    }
    ok, reason = s.evaluate_child(
        warm, now=now, expected_pid=4242, grace_until=now + timedelta(seconds=120)
    )
    assert ok is True
    assert "warming" in reason


def test_supervisor_ignores_heartbeat_of_previous_child() -> None:
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 11, 12, 0, tzinfo=timezone.utc)
    previous = {
        "pid": 1111,
        "websocket_connected": True,
        "exchange_event_advancing": True,
        "fatal": False,
        "last_heartbeat_time": now.isoformat(),
    }
    ok, reason = s.evaluate_child(
        previous,
        now=now,
        expected_pid=2222,
        grace_until=now + timedelta(seconds=120),
    )
    assert ok is True
    assert "warming" in reason
    bad, reason2 = s.evaluate_child(previous, now=now, expected_pid=2222)
    assert bad is False
    assert "current child process" in reason2


def test_supervisor_accepts_heartbeat_through_launcher_shim() -> None:
    """A virtualenv trampoline reports a different OS pid than the collector."""
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 12, 2, 0, tzinfo=timezone.utc)
    heartbeat = {
        "pid": 37568,  # interpreter pid
        "websocket_connected": True,
        "exchange_event_advancing": True,
        "fatal": False,
        "last_heartbeat_time": now.isoformat(),
    }
    ok, reason = s.evaluate_child(
        heartbeat,
        now=now,
        expected_pid=27448,  # shim pid returned by Popen
        child_started_at=now - timedelta(seconds=5),
    )
    assert ok is True
    assert reason == "ok"


def test_supervisor_tolerates_transient_disconnect_within_limit() -> None:
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 11, 12, 0, tzinfo=timezone.utc)
    hb = {
        "pid": 4242,
        "websocket_connected": False,
        "exchange_event_advancing": True,
        "fatal": False,
        "last_heartbeat_time": now.isoformat(),
    }
    ok, reason = s.evaluate_child(
        hb, now=now, expected_pid=4242, disconnected_since=now - timedelta(seconds=60)
    )
    assert ok is True
    assert "reconnecting" in reason
    bad, reason2 = s.evaluate_child(
        hb,
        now=now,
        expected_pid=4242,
        disconnected_since=now - timedelta(seconds=301),
    )
    assert bad is False
    assert "disconnected for" in reason2


def test_supervisor_continuity_flags_recorded_gaps() -> None:
    s = _supervisor_mod()
    intact, known, unknown = s.continuity([], [])
    assert (intact, known, unknown) == (True, 0.0, 0)
    intact, known, unknown = s.continuity(
        [{"gap_seconds": 90.0}], [{"gap_seconds": None}]
    )
    assert intact is False
    assert known == 90.0
    assert unknown == 1


def test_supervisor_records_interruption_and_never_claims_continuity() -> None:
    from datetime import datetime, timezone

    s = _supervisor_mod()
    manifest = {
        "window_id": "phase13-test",
        "status": "RUNNING",
        "continuous": True,
        "interruptions": [],
        "restart_events": [],
    }
    updated = s.record_interruption(
        manifest,
        detected_at=datetime(2026, 9, 12, tzinfo=timezone.utc),
        last_known_alive="2026-09-11T23:00:00+00:00",
        reason="supervisor heartbeat stale for 3600s",
        gap_seconds=3600.0,
    )
    assert updated["continuous"] is False
    assert updated["gap_seconds_total"] == 3600.0
    assert updated["interruptions"][0]["reason"].startswith("supervisor heartbeat")
    assert manifest["continuous"] is True  # input must not be mutated in place


def test_supervisor_resume_selection_uses_manifest_truth(tmp_path) -> None:
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 12, tzinfo=timezone.utc)
    root = tmp_path / "windows"
    for window_id, status, hours in (
        ("phase13-failed", "FAILED", 48),
        ("phase13-running", "RUNNING", 48),
        ("phase13-old", "COMPLETE_CLEAN", 48),
    ):
        target = root / window_id
        target.mkdir(parents=True)
        procutil = s.procutil
        procutil.write_json(
            target / "manifest.json",
            {
                "window_id": window_id,
                "status": status,
                "start_utc": (now - timedelta(hours=2)).isoformat(),
                "planned_end_utc": (now + timedelta(hours=hours)).isoformat(),
            },
        )
    picked = s.newest_resumable_window(now, root)
    assert picked is not None
    assert picked["window_id"] == "phase13-running"
    assert [w["window_id"] for w in s.resumable_windows(now, root)] == [
        "phase13-running"
    ]


def test_watchdog_never_starts_without_a_running_window() -> None:
    from datetime import datetime, timezone

    w = _watchdog_mod()
    action, reason = w.decide(
        now=datetime(2026, 9, 12, tzinfo=timezone.utc),
        supervisor_heartbeat=None,
        window=None,
    )
    assert action == w.NOOP
    assert "human authorization" in reason


def test_watchdog_starts_when_supervisor_heartbeat_is_stale() -> None:
    from datetime import datetime, timedelta, timezone

    w = _watchdog_mod()
    now = datetime(2026, 9, 12, 12, 0, tzinfo=timezone.utc)
    window = {
        "window_id": "phase13-running",
        "status": "RUNNING",
        "planned_end_utc": (now + timedelta(hours=10)).isoformat(),
    }
    alive, why = w.decide(
        now=now,
        supervisor_heartbeat={
            "window_id": "phase13-running",
            "terminal": False,
            "checked_at": (now - timedelta(seconds=10)).isoformat(),
        },
        window=window,
    )
    assert (alive, why) == (w.NOOP, "supervisor alive")
    action, reason = w.decide(
        now=now,
        supervisor_heartbeat={
            "window_id": "phase13-running",
            "terminal": False,
            "checked_at": (now - timedelta(seconds=600)).isoformat(),
        },
        window=window,
    )
    assert action == w.START
    assert "stale" in reason


def test_watchdog_does_not_resume_terminal_or_ended_windows() -> None:
    from datetime import datetime, timedelta, timezone

    w = _watchdog_mod()
    now = datetime(2026, 9, 12, 12, 0, tzinfo=timezone.utc)
    ended = {
        "window_id": "phase13-ended",
        "status": "RUNNING",
        "planned_end_utc": (now - timedelta(minutes=1)).isoformat(),
    }
    action, reason = w.decide(
        now=now, supervisor_heartbeat=None, window=ended
    )
    assert action == w.NOOP
    assert "planned end" in reason

    running = dict(ended, planned_end_utc=(now + timedelta(hours=1)).isoformat())
    action, reason = w.decide(
        now=now,
        supervisor_heartbeat={
            "window_id": "phase13-ended",
            "terminal": True,
            "status": "FAILED",
            "checked_at": (now - timedelta(seconds=600)).isoformat(),
        },
        window=running,
    )
    assert action == w.NOOP
    assert "terminal" in reason


def test_watchdog_supervisor_task_is_window_scoped() -> None:
    w = _watchdog_mod()
    assert w.supervisor_task_name("phase13-abc") == (
        "SigForge-Micro13-Supervisor-phase13-abc"
    )


def test_watchdog_supervisor_task_command_resume_vs_new_window() -> None:
    w = _watchdog_mod()
    resume = w.supervisor_task_command("phase13-abc", python="py.exe", resume=True)
    assert "--resume" in resume
    assert "--window-id phase13-abc" in resume
    assert "--hours" not in resume

    fresh = w.supervisor_task_command(
        "phase13-abc", python="py.exe", resume=False, hours=48
    )
    assert "--resume" not in fresh
    assert "--window-id phase13-abc" in fresh
    assert "--hours 48" in fresh


def test_supervisor_task_xml_is_long_running_and_battery_safe() -> None:
    w = _watchdog_mod()
    xml = w.supervisor_task_xml(
        "phase13-abc", sid="S-1-5-21-1-2-3-1001", python="py.exe", resume=True
    )
    assert "<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>" in xml
    assert "<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>" in xml
    assert "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>" in xml
    assert "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>" in xml
    assert "RestartOnFailure" not in xml  # must never resurrect a window
    assert "S-1-5-21-1-2-3-1001" in xml
    assert "--resume" in xml


def test_supervisor_task_xml_keeps_requested_logon_type() -> None:
    w = _watchdog_mod()
    s4u = w.supervisor_task_xml(
        "phase13-abc", sid="S-1-5-21-1-2-3-1001", python="py.exe",
        logon_type="S4U",
    )
    assert "<LogonType>S4U</LogonType>" in s4u
    assert "<LogonType>InteractiveToken</LogonType>" not in s4u
    default = w.supervisor_task_xml(
        "phase13-abc", sid="S-1-5-21-1-2-3-1001", python="py.exe"
    )
    assert "<LogonType>InteractiveToken</LogonType>" in default


def test_detect_logon_type_reads_existing_task_xml() -> None:
    w = _watchdog_mod()
    xml = (
        "<Task><Principals><Principal id='Author'>"
        "<LogonType>S4U</LogonType></Principal></Principals></Task>"
    )
    assert w.detect_logon_type(xml) == "S4U"
    assert w.detect_logon_type("<Task></Task>") is None
    assert w.detect_logon_type("") is None


def test_ensure_supervisor_task_reuses_an_existing_task(monkeypatch) -> None:
    """An existing (e.g. operator-registered S4U) task must only be started.

    Re-registering it would require elevation for S4U and would also risk
    downgrading it; the mechanism must simply run what is already there.
    Off-Windows the same call is a documented refusal ("Windows-only"), so the
    test asserts the real per-platform contract instead of assuming scheduler
    support everywhere.
    """
    w = _watchdog_mod()
    calls: list[list[str]] = []

    class _Done:
        def __init__(self, rc: int, out: str = "") -> None:
            self.returncode = rc
            self.stdout = out
            self.stderr = ""

    def _fake_run(argv, **kwargs):
        calls.append(list(argv))
        if argv[:3] == ["schtasks", "/query", "/tn"]:
            return _Done(
                0,
                "<Task><Principals><Principal id='Author'>"
                "<LogonType>S4U</LogonType></Principal></Principals></Task>",
            )
        return _Done(0)

    monkeypatch.setattr(w.subprocess, "run", _fake_run)
    ok, detail = w.ensure_supervisor_task("phase13-x", resume=True)
    if sys.platform != "win32":
        # Scheduler-owned launch is a Windows-only capability. Off-Windows the
        # contract is an explicit refusal (no schtasks invocation at all), not
        # an exception and not a fabricated success.
        assert ok is False
        assert "Windows-only" in detail
        assert calls == [], calls
        return
    assert ok is True
    assert "reused" in detail or "started" in detail
    assert not any("/create" in call for call in calls), calls
    assert any(call[:2] == ["schtasks", "/run"] for call in calls), calls


# --- Phase13 incident 2026-09-12: recovery + gap-accounting regressions -----


def test_start_decision_adopts_a_running_window() -> None:
    """A per-window task registered without --resume must still recover.

    Incident 2026-09-12: the S4U task action was
    ``--window-id X --hours 48`` (no --resume), so every watchdog recovery hit
    the "window already exists" guard and exited 4; the collector never came
    back. Starting by window id must adopt an existing RUNNING window.
    """
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    now = datetime(2026, 9, 13, 3, 0, tzinfo=timezone.utc)
    running = {
        "window_id": "phase13-x",
        "status": "RUNNING",
        "start_utc": (now - timedelta(hours=5)).isoformat(),
        "planned_end_utc": (now + timedelta(hours=43)).isoformat(),
    }
    assert s.start_decision(running, now=now)[0] == "adopt"
    assert s.start_decision(None, now=now)[0] == "new"

    expired = dict(running, planned_end_utc=(now - timedelta(minutes=1)).isoformat())
    assert s.start_decision(expired, now=now)[0] == "refuse"
    for status in ("FAILED", "INVALID_DISCARDED", "COMPLETE_CLEAN", "STOPPED_FOR_TEST"):
        terminal = dict(running, status=status)
        action, why = s.start_decision(terminal, now=now)
        assert action == "refuse", (status, action, why)


def test_record_interruption_does_not_double_count_repeated_gaps() -> None:
    """Repeated watchdog attempts must not re-count from the same origin."""
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    t0 = datetime(2026, 9, 12, tzinfo=timezone.utc)
    manifest = {
        "window_id": "phase13-x",
        "status": "RUNNING",
        "continuous": True,
        "start_utc": t0.isoformat(),
        "interruptions": [],
        "restart_events": [],
    }
    first = s.record_interruption(
        manifest,
        detected_at=t0 + timedelta(seconds=100),
        last_known_alive=t0.isoformat(),
        reason="stale",
        gap_seconds=100.0,
    )
    assert first["gap_seconds_total"] == 100.0

    second = s.record_interruption(
        first,
        detected_at=t0 + timedelta(seconds=200),
        last_known_alive=t0.isoformat(),  # same frozen origin as before
        reason="stale",
        gap_seconds=200.0,  # the caller's cumulative value must not be trusted
    )
    assert second["interruptions"][-1]["gap_seconds"] == 100.0
    assert second["gap_seconds_total"] == 200.0


def test_record_interruption_total_is_capped_by_window_elapsed() -> None:
    """A recalled gap can never exceed the time the window has existed."""
    from datetime import datetime, timedelta, timezone

    s = _supervisor_mod()
    t0 = datetime(2026, 9, 12, tzinfo=timezone.utc)
    manifest = {
        "window_id": "phase13-x",
        "status": "RUNNING",
        "continuous": True,
        "start_utc": t0.isoformat(),
        "interruptions": [],
        "restart_events": [],
    }
    updated = s.record_interruption(
        manifest,
        detected_at=t0 + timedelta(seconds=50),
        last_known_alive=(t0 - timedelta(days=1)).isoformat(),
        reason="stale",
        gap_seconds=86400.0,
    )
    assert updated["gap_seconds_total"] == 50.0


# --- Phase13 incident 2026-09-13: status-file sharing violation -------------


def _winerror5() -> PermissionError:
    exc = PermissionError(13, "Access is denied")
    exc.winerror = 5
    return exc


def test_write_json_retries_transient_sharing_violation(tmp_path, monkeypatch) -> None:
    """A concurrent reader must not make a status write raise (WinError 5)."""
    s = _supervisor_mod()
    procutil = s.procutil
    real_replace = procutil.os.replace
    calls = {"n": 0}

    def flaky_replace(src, dst):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise _winerror5()
        return real_replace(src, dst)

    monkeypatch.setattr(procutil.os, "replace", flaky_replace)
    monkeypatch.setattr(procutil.time, "sleep", lambda *_: None)
    target = tmp_path / "status.json"
    procutil.write_json(target, {"a": 1})
    assert calls["n"] == 3
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 1}
    assert not (tmp_path / "status.json.tmp").exists()


def test_write_json_falls_back_when_replace_keeps_failing(tmp_path, monkeypatch) -> None:
    """Persistent replace failure still updates the status file (no raise)."""
    s = _supervisor_mod()
    procutil = s.procutil

    def always_fail(src, dst):
        raise _winerror5()

    monkeypatch.setattr(procutil.os, "replace", always_fail)
    monkeypatch.setattr(procutil.time, "sleep", lambda *_: None)
    target = tmp_path / "status.json"
    target.write_text('{"old": true}', encoding="utf-8")
    procutil.write_json(target, {"b": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"b": 2}


def test_read_json_retries_transient_sharing_violation(tmp_path, monkeypatch) -> None:
    """A racing reader must not mistake a transient failure for 'file missing'."""
    s = _supervisor_mod()
    procutil = s.procutil
    from pathlib import Path as _Path

    target = tmp_path / "status.json"
    target.write_text('{"ok": true}', encoding="utf-8")
    real_read = _Path.read_text
    calls = {"n": 0}

    def flaky_read(self, *args, **kwargs):
        if self == target:
            calls["n"] += 1
            if calls["n"] <= 2:
                raise _winerror5()
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(_Path, "read_text", flaky_read)
    monkeypatch.setattr(procutil.time, "sleep", lambda *_: None)
    assert procutil.read_json(target) == {"ok": True}
    assert calls["n"] == 3


def test_status_write_tolerance_is_bounded_and_fails_closed() -> None:
    """Transient status-write failures are tolerated; persistent ones are not."""
    s = _supervisor_mod()
    failures = 0

    def flaky() -> None:
        raise _winerror5()

    limit = s.STATUS_WRITE_MAX_CONSECUTIVE_FAILURES
    for _ in range(limit - 1):
        failures = s.status_write_with_tolerance(flaky, failures=failures)
        assert failures >= 1
    with pytest.raises(OSError):
        s.status_write_with_tolerance(flaky, failures=limit - 1)

    # A success resets the counter.
    assert s.status_write_with_tolerance(lambda: None, failures=5) == 0


def test_supervisor_refuses_to_clobber_existing_window(tmp_path, monkeypatch) -> None:
    s = _supervisor_mod()
    manifest_dir = tmp_path / "phase13-dup"
    manifest_dir.mkdir(parents=True)
    (manifest_dir / "manifest.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(s, "WINDOW_ROOT", tmp_path)
    assert s.manifest_path("phase13-dup").exists()
    assert s.main(["--window-id", "phase13-dup", "--hours", "48"]) == 4
