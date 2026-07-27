from __future__ import annotations

import json

from sigforge.layer5_execution.ops.incident import IncidentLog
from sigforge.layer5_execution.ops.notifier import FileNotifier
from sigforge.layer5_execution.ops.service import OpsReliabilityService


class FakeRepo:
    def __init__(self):
        self._s = {}
    def get_state(self, key, default="0"):
        return self._s.get(key, default)
    def set_state(self, key, value):
        self._s[key] = value


class FakeAudit:
    def __init__(self):
        self.alerts = []
    def log_alert(self, alert_type, payload, trace_id=None):
        self.alerts.append((alert_type, payload, trace_id))


class FakeKill:
    def __init__(self):
        self.calls = []
    def trigger(self, *, reason, source):
        self.calls.append((reason, source))


class Settings:
    def __init__(self, **kw):
        self.ops_alerts_v0 = kw.get("ops_alerts_v0", False)
        self.ops_stops_v0 = kw.get("ops_stops_v0", False)
        self.ops_block_open_v0 = kw.get("ops_block_open_v0", False)
        self.heartbeat_warn_sec = 45.0
        self.heartbeat_critical_sec = 120.0
        self.api_failure_critical = 5


def _svc(**kw):
    repo = FakeRepo()
    audit = FakeAudit()
    svc = OpsReliabilityService(repo, audit, **kw)
    return svc, repo, audit


def test_healthy_round_no_alerts():
    svc, repo, audit = _svc(settings=Settings())
    r = svc.evaluate(truth_verified=True, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert r.ok and audit.alerts == []
    assert json.loads(repo.get_state("ops_health"))["score"] == "healthy"


def test_critical_alerts_audit_always():
    svc, repo, audit = _svc(settings=Settings())
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    types = [a[0] for a in audit.alerts]
    assert "ops_truth" in types


def test_flag_off_no_escalation():
    k = FakeKill()
    svc, repo, audit = _svc(settings=Settings(ops_stops_v0=False), kill_switch=k)
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert k.calls == []
    assert json.loads(repo.get_state("ops_health"))["escalations"] == []


def test_flag_on_escalates_halt():
    k = FakeKill()
    svc, repo, audit = _svc(settings=Settings(ops_stops_v0=True), kill_switch=k)
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert k.calls and k.calls[0][1] == "auto:ops"
    assert json.loads(repo.get_state("ops_health"))["escalations"]


def test_incident_opened_on_critical():
    repo = FakeRepo(); audit = FakeAudit()
    log = IncidentLog(repo)
    svc = OpsReliabilityService(repo, audit, settings=Settings(), incident_log=log)
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert len(log.list_open()) >= 1


def test_notifier_only_when_flag_on(tmp_path):
    repo = FakeRepo(); audit = FakeAudit()
    fn = FileNotifier(tmp_path / "a.jsonl")
    svc = OpsReliabilityService(repo, audit, settings=Settings(ops_alerts_v0=False), notifier=fn)
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert not (tmp_path / "a.jsonl").exists()
    svc2 = OpsReliabilityService(repo, audit, settings=Settings(ops_alerts_v0=True), notifier=fn)
    svc2.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert (tmp_path / "a.jsonl").exists()


def test_latest_health_rehydrates():
    svc, repo, audit = _svc(settings=Settings())
    svc.evaluate(truth_verified=True, safety_state="halted", heartbeat_age_sec=5, api_failure_count=0)
    latest = svc.latest_health()
    assert latest is not None and latest["block_open"] is True


def test_latest_health_none_when_absent():
    svc, repo, audit = _svc(settings=Settings())
    assert svc.latest_health() is None


def test_dedup_open_and_auto_close():
    from sigforge.layer5_execution.ops.incident import IncidentLog
    repo = FakeRepo(); audit = FakeAudit(); log = IncidentLog(repo)
    svc = OpsReliabilityService(repo, audit, settings=Settings(), incident_log=log)
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    svc.evaluate(truth_verified=False, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert len(log.list_open()) == 1
    svc.evaluate(truth_verified=True, safety_state="normal", heartbeat_age_sec=5, api_failure_count=0)
    assert log.list_open() == []
    assert log.list_all()[0].close_reason == "auto:recovered"
