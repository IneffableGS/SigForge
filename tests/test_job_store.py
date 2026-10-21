from datetime import datetime, timezone

from sigforge.application.jobs import JobStore

T0 = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)


def test_create_get_roundtrip(tmp_path):
    s = JobStore(tmp_path / "jobs.db")
    r = s.create("scan", {"a": "中"}, None, T0)
    got = s.get(r.job_id)
    assert got == r
    assert got.status == "queued" and got.params == {"a": "中"}
    assert s.get("nope") is None


def test_idempotency(tmp_path):
    s = JobStore(tmp_path / "jobs.db")
    a = s.create("scan", {}, "k", T0)
    assert s.create("scan", {}, "k", T0).job_id == a.job_id
    assert s.create("other", {}, "k", T0).job_id != a.job_id
    assert s.create("scan", {}, None, T0).job_id != s.create("scan", {}, None, T0).job_id


def test_events_offset(tmp_path):
    s = JobStore(tmp_path / "jobs.db")
    j = s.create("scan", {}, None, T0)
    assert [s.append_event(j.job_id, {"i": i}, T0) for i in range(4)] == [0, 1, 2, 3]
    assert [e.seq for e in s.events(j.job_id, 2)] == [2, 3]
    assert len(s.events(j.job_id, 0)) == 4


def test_restart_persistence_and_recovery(tmp_path):
    p = tmp_path / "jobs.db"
    s = JobStore(p)
    q = s.create("scan", {}, None, T0)
    r = s.create("scan", {}, None, T0)
    d = s.create("scan", {}, None, T0)
    s.mark_running(r.job_id, T0)
    s.complete(d.job_id, {"ok": 1}, T0)
    s2 = JobStore(p)
    assert s2.get(q.job_id) is not None
    assert s2.recover_interrupted(T0) == 2
    for jid in (q.job_id, r.job_id):
        rec = s2.get(jid)
        assert rec.status == "failed" and rec.error == "INTERRUPTED_BY_RESTART"
    assert s2.get(d.job_id).status == "completed"
    assert s2.get(d.job_id).result == {"ok": 1}
    assert len(s2.list_recent(2)) == 2


def test_complete_rejects_non_finite_result(tmp_path):
    import pytest

    s = JobStore(tmp_path / "jobs.db")
    j = s.create("scan", {}, None, T0)
    s.mark_running(j.job_id, T0)
    for bad in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            s.complete(j.job_id, {"x": bad}, T0)
    rec = s.get(j.job_id)
    assert rec.status == "running" and rec.result is None
