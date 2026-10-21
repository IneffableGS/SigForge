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
