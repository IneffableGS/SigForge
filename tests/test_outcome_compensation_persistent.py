"""F4: SQLite outcome compensation queue tests (persistent, fail-safe)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.application.outcome_compensation import (
    CompensationKey,
    SQLiteOutcomeCompensationQueue,
)
from sigforge.contracts.outcome_lifecycle import OutcomeLifecycleState


def _key(corr: str = "c1", order: str = "o1") -> CompensationKey:
    return CompensationKey(correlation_id=corr, order_id=order)


def test_enqueue_idempotent_and_pending(tmp_path) -> None:
    q = SQLiteOutcomeCompensationQueue(tmp_path / "comp.db")
    assert q.enqueue(_key(), payload={"a": 1}) is True
    assert q.enqueue(_key(), payload={"a": 2}) is False  # idempotent
    assert q.contains(_key()) is True
    assert q.pending_count() == 1


@pytest.mark.asyncio
async def test_retry_success_persists_done(tmp_path) -> None:
    q = SQLiteOutcomeCompensationQueue(tmp_path / "comp.db")
    q.enqueue(_key(), payload={"a": 1})

    async def _ensure():
        return SimpleNamespace(lifecycle=OutcomeLifecycleState.RECORDED)

    state = await q.retry(_key(), ensure=_ensure)
    assert state == OutcomeLifecycleState.COMPENSATED
    assert q.pending_count() == 0

    # reopen -> persisted
    q2 = SQLiteOutcomeCompensationQueue(tmp_path / "comp.db")
    assert q2.contains(_key()) is True
    assert q2.pending_count() == 0


@pytest.mark.asyncio
async def test_retry_failed_audit_stays_pending(tmp_path) -> None:
    q = SQLiteOutcomeCompensationQueue(tmp_path / "comp.db")
    q.enqueue(_key(), payload={"a": 1})

    async def _ensure():
        return SimpleNamespace(lifecycle=OutcomeLifecycleState.FAILED_AUDIT)

    state = await q.retry(_key(), ensure=_ensure)
    assert state == OutcomeLifecycleState.FAILED_AUDIT
    assert q.pending_count() == 1


@pytest.mark.asyncio
async def test_retry_legacy_no_lifecycle_compensated(tmp_path) -> None:
    q = SQLiteOutcomeCompensationQueue(tmp_path / "comp.db")
    q.enqueue(_key(), payload={"a": 1})

    async def _ensure():
        return SimpleNamespace(lifecycle=None)

    assert await q.retry(_key(), ensure=_ensure) == OutcomeLifecycleState.COMPENSATED
    assert q.pending_count() == 0


def test_fail_safe_db_error_returns_defaults(tmp_path) -> None:
    bad = tmp_path / "not_a_db_dir"
    bad.mkdir()  # path is a directory -> sqlite connect fails -> fail-safe
    q = SQLiteOutcomeCompensationQueue(bad)
    assert q.enqueue(_key(), payload={}) is False
    assert q.contains(_key()) is False
    assert q.pending_count() == 0


@pytest.mark.asyncio
async def test_retry_fail_safe_on_db_error(tmp_path) -> None:
    q = SQLiteOutcomeCompensationQueue(tmp_path / "comp.db")
    q.enqueue(_key(), payload={"a": 1})
    # corrupt the db so _mark fails -> retry must not raise
    (tmp_path / "comp.db").write_bytes(b"garbage-not-sqlite")

    async def _ensure():
        return SimpleNamespace(lifecycle=OutcomeLifecycleState.RECORDED)

    state = await q.retry(_key(), ensure=_ensure)
    assert state == OutcomeLifecycleState.COMPENSATED  # fail-safe, no raise
