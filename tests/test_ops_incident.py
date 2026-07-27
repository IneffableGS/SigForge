from __future__ import annotations

import json

import pytest

from sigforge.layer5_execution.ops.incident import IncidentLog


class FakeRepo:
    def __init__(self):
        self._s = {}
    def get_state(self, key, default="0"):
        return self._s.get(key, default)
    def set_state(self, key, value):
        self._s[key] = value


def test_open_and_list():
    log = IncidentLog(FakeRepo())
    inc = log.open_incident(severity="SEV1", source="ops", reason="heartbeat stale")
    assert inc.status == "OPEN"
    assert len(log.list_open()) == 1
    assert len(log.list_all()) == 1


def test_unknown_severity_raises():
    with pytest.raises(ValueError):
        IncidentLog(FakeRepo()).open_incident(severity="SEV9", source="ops", reason="x")


def test_close_incident():
    log = IncidentLog(FakeRepo())
    inc = log.open_incident(severity="SEV2", source="ops", reason="api")
    assert log.close_incident(inc.incident_id, reason="recovered") is True
    assert log.list_open() == []
    row = log.list_all()[0]
    assert row.status == "CLOSED" and row.close_reason == "recovered"


def test_close_missing_returns_false():
    log = IncidentLog(FakeRepo())
    assert log.close_incident("nope", reason="x") is False


def test_close_already_closed_returns_false():
    log = IncidentLog(FakeRepo())
    inc = log.open_incident(severity="SEV3", source="ops", reason="x")
    log.close_incident(inc.incident_id, reason="a")
    assert log.close_incident(inc.incident_id, reason="b") is False


def test_durable_reload():
    repo = FakeRepo()
    IncidentLog(repo).open_incident(severity="SEV1", source="ops", reason="x")
    assert len(IncidentLog(repo).list_open()) == 1


def test_cap_keeps_newest():
    repo = FakeRepo()
    log = IncidentLog(repo, cap=3)
    for i in range(5):
        log.open_incident(severity="SEV3", source="ops", reason=f"r{i}", incident_id=f"id{i}")
    rows = log.list_all()
    assert len(rows) == 3
    assert [r.incident_id for r in rows] == ["id2", "id3", "id4"]


def test_corrupt_blob_recovers():
    repo = FakeRepo()
    repo.set_state("ops_incidents", "not-json")
    log = IncidentLog(repo)
    assert log.list_all() == []
    log.open_incident(severity="SEV1", source="ops", reason="x")
    assert len(log.list_all()) == 1


def test_open_with_check_sets_source():
    from sigforge.layer5_execution.ops.incident import IncidentLog
    class R:
        def __init__(s): s._={}
        def get_state(s,k,d="0"): return s._.get(k,d)
        def set_state(s,k,v): s._[k]=v
    log = IncidentLog(R())
    inc = log.open_incident(severity="SEV1", source="ops", reason="hb", check="heartbeat")
    assert inc.check == "heartbeat" and inc.source == "ops:heartbeat"
    assert log.find_open_by_check("heartbeat") is not None
    assert log.close_by_check("heartbeat", reason="auto:recovered") is True
    assert log.find_open_by_check("heartbeat") is None


def test_close_by_check_missing_false():
    from sigforge.layer5_execution.ops.incident import IncidentLog
    class R:
        def __init__(s): s._={}
        def get_state(s,k,d="0"): return s._.get(k,d)
        def set_state(s,k,v): s._[k]=v
    assert IncidentLog(R()).close_by_check("nope", reason="x") is False
