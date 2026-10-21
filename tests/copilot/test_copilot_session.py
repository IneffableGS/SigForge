from datetime import datetime, timedelta, timezone

from sigforge.application.copilot.session import (
    CopilotSession,
    PendingConfirmation,
    SessionStore,
    Turn,
)

T0 = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)


def _s(i: int, created=T0) -> CopilotSession:
    return CopilotSession(
        session_id=f"{i:032x}", created_at=created, skill=None, status="running",
        turns=[Turn(role="user", content="你好", at=created)],
    )


def test_round_trip(tmp_path):
    store = SessionStore(tmp_path / "sessions")
    s = _s(1)
    s.status = "awaiting_confirmation"
    s.pending = PendingConfirmation(
        confirmation_id="c1", tool="draft_hypotheses", args={"budget": 2},
        description="d", expires_at=T0 + timedelta(seconds=300))
    store.save(s)
    assert store.load(s.session_id) == s
    assert not list((tmp_path / "sessions").glob("*.tmp"))


def test_load_rejects_bad_ids_and_missing(tmp_path):
    store = SessionStore(tmp_path)
    assert store.load("../etc") is None
    assert store.load("A" * 32) is None
    assert store.load("0" * 32) is None


def test_list_recent_newest_first_and_skips_corrupt(tmp_path):
    store = SessionStore(tmp_path / "s")
    for i in range(3):
        store.save(_s(i, T0 + timedelta(minutes=i)))
    (tmp_path / "s" / ("f" * 32 + ".json")).write_text("{broken", encoding="utf-8")
    got = store.list_recent()
    assert [x.session_id for x in got] == [f"{i:032x}" for i in (2, 1, 0)]
    assert len(store.list_recent(limit=2)) == 2


def test_trailing_newline_id_rejected(tmp_path):
    import pytest

    store = SessionStore(tmp_path)
    assert store.load("a" * 32 + "\n") is None
    s = _s(1)
    s.session_id = "a" * 32 + "\n"
    with pytest.raises(ValueError):
        store.save(s)


def test_list_recent_missing_root(tmp_path):
    assert SessionStore(tmp_path / "none").list_recent() == []


def test_recover_interrupted_fails_running_only(tmp_path):
    store = SessionStore(tmp_path / "s")
    running = _s(1)
    awaiting = _s(2)
    awaiting.status = "awaiting_confirmation"
    awaiting.pending = PendingConfirmation(
        confirmation_id="c2", tool="draft_hypotheses", args={}, description="d",
        expires_at=T0 + timedelta(seconds=300))
    completed = _s(3)
    completed.status = "completed"
    for s in (running, awaiting, completed):
        store.save(s)
    later = T0 + timedelta(hours=1)
    assert store.recover_interrupted(later) == 1
    recovered = store.load(running.session_id)
    assert recovered.status == "failed"
    assert recovered.failure == "INTERRUPTED_BY_RESTART"
    assert recovered.turns[-1].role == "note"
    assert recovered.turns[-1].at == later
    assert store.load(awaiting.session_id) == awaiting
    assert store.load(completed.session_id) == completed
    assert store.recover_interrupted(later) == 0


def test_recover_interrupted_missing_root_creates_nothing(tmp_path):
    store = SessionStore(tmp_path / "none")
    assert store.recover_interrupted(T0) == 0
    assert not (tmp_path / "none").exists()
