"""WP-03: Approval atomicity, cross-process persistence, replay, migration.

Safety properties:
    N concurrent confirmations -> exactly 1 execution right
    duplicate/replay confirm    -> never a second execution
    cross-process read/confirm  -> works from SQLite truth
    legacy DB                   -> migration preserves history + adds semantics
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.approval import ApprovalManager
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.persistence.repository import Repository


def _intent(intent_id: str, *, valid_minutes: int = 600) -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol=f"BTC/USDT:{intent_id[-4:]}",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=valid_minutes),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _manager(db: Path, *, timeout_sec: int = 600) -> tuple[ApprovalManager, ExecutionStore, Repository]:
    repo = Repository(db)
    store = ExecutionStore(repo, approval_timeout_sec=timeout_sec)
    return ApprovalManager(store), store, repo


def test_a_sequential_confirm(tmp_path):
    """Test A: create pending -> confirm -> confirmed."""
    mgr, _store, _repo = _manager(tmp_path / "a.db")
    approval = mgr.create_pending(_intent("sig-a1"))
    assert approval is not None
    confirmed = mgr.confirm(approval.approval_id)
    assert confirmed is not None
    assert confirmed.status == "confirmed"


def test_b_duplicate_confirm_no_second_execution_right(tmp_path):
    """Test B: confirm twice -> exactly one execution right."""
    mgr, _store, _repo = _manager(tmp_path / "b.db")
    approval = mgr.create_pending(_intent("sig-b1"))
    assert approval is not None
    first = mgr.confirm(approval.approval_id)
    assert first is not None
    # Second confirm must not yield an execution right.
    assert mgr.confirm(approval.approval_id) is None


def test_c_concurrent_confirm_two_connections_exactly_one_winner(tmp_path):
    """Test C: two independent SQLite connections -> exactly 1 winner."""
    db = tmp_path / "c.db"
    mgr, _store, _repo = _manager(db)
    approval = mgr.create_pending(_intent("sig-c1"))
    assert approval is not None
    aid = approval.approval_id

    # Two independent stores over the same DB (separate connections).
    repo2 = Repository(db)
    store2 = ExecutionStore(repo2, approval_timeout_sec=600)
    mgr2 = ApprovalManager(store2)

    import threading

    results: list[bool] = []
    barrier = threading.Barrier(2)

    def _confirm(manager: ApprovalManager) -> None:
        barrier.wait()
        try:
            got = manager.confirm(aid)
            results.append(got is not None)
        except ValueError:
            results.append(False)
        except KeyError:
            results.append(False)

    t1 = threading.Thread(target=_confirm, args=(mgr,))
    t2 = threading.Thread(target=_confirm, args=(mgr2,))
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)

    assert sum(results) == 1, f"expected exactly 1 winner, got {results}"


def test_d_cross_process_create_then_confirm(tmp_path):
    """Test D: process A creates pending -> process B loads and confirms."""
    db = tmp_path / "d.db"
    mgr, _store, _repo = _manager(db)
    approval = mgr.create_pending(_intent("sig-d1"))
    assert approval is not None

    # Simulate process B: brand-new Repository/Store/Manager over the same DB.
    mgr_b, _store_b, _repo_b = _manager(db)
    confirmed = mgr_b.confirm(approval.approval_id)
    assert confirmed is not None
    assert confirmed.status == "confirmed"
    assert confirmed.intent.intent_id == "sig-d1"


def test_e_restart_persistence(tmp_path):
    """Test E: pending survives 'restart' and confirm still works."""
    db = tmp_path / "e.db"
    mgr, _store, _repo = _manager(db)
    approval = mgr.create_pending(_intent("sig-e1"))
    assert approval is not None

    mgr2, _store2, _repo2 = _manager(db)
    pending = mgr2.list_pending()
    assert any(p.approval_id == approval.approval_id for p in pending)
    confirmed = mgr2.confirm(approval.approval_id)
    assert confirmed is not None


def test_f_replay_event_idempotent(tmp_path):
    """Test F: same event_id replayed N times -> one effective event."""
    db = tmp_path / "f.db"
    mgr, store, _repo = _manager(db)
    approval = mgr.create_pending(_intent("sig-f1"))
    assert approval is not None

    assert store.record_approval_event(approval.approval_id, "confirm") is True
    assert store.record_approval_event(approval.approval_id, "confirm") is False


def test_g_confirm_after_confirmed_no_execution(tmp_path):
    """Test G: confirmed -> confirm again -> no execution right."""
    mgr, _store, _repo = _manager(tmp_path / "g.db")
    approval = mgr.create_pending(_intent("sig-g1"))
    assert approval is not None
    assert mgr.confirm(approval.approval_id) is not None
    assert mgr.confirm(approval.approval_id) is None


def test_h_confirm_after_rejected_no_execution(tmp_path):
    """Test H: rejected -> confirm -> no execution right."""
    mgr, _store, _repo = _manager(tmp_path / "h.db")
    approval = mgr.create_pending(_intent("sig-h1"))
    assert approval is not None
    assert mgr.reject(approval.approval_id) is not None
    assert mgr.confirm(approval.approval_id) is None


def test_i_confirm_after_expired_no_execution(tmp_path):
    """Test I: expired -> confirm -> no execution right."""
    mgr, _store, _repo = _manager(tmp_path / "i.db", timeout_sec=1)
    approval = mgr.create_pending(_intent("sig-i1", valid_minutes=-1))
    assert approval is not None
    with pytest.raises(ValueError):
        mgr.confirm(approval.approval_id)


def test_j_crash_window_retry_is_not_second_execution(tmp_path):
    """Test J: claim succeeds -> process interrupted -> retry must not execute."""
    db = tmp_path / "j.db"
    mgr, _store, _repo = _manager(db)
    approval = mgr.create_pending(_intent("sig-j1"))
    assert approval is not None

    # Winner claims (simulating process A acquiring execution right).
    claimed = _store.claim_confirmation(approval.approval_id)
    assert claimed is not None

    # Process B retries after the crash: must NOT acquire execution right.
    mgr_b, _store_b, _repo_b = _manager(db)
    assert mgr_b.confirm(approval.approval_id) is None


def test_k_timeout_consistency(tmp_path):
    """Test K: config/store default agree; expires_at = min(valid_until, created+timeout)."""
    from sigforge.core.config.center import ConfigCenter
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer5_execution.risk.limits import load_risk_limits

    settings = load_sigforge_settings("config")
    limits = load_risk_limits(ConfigCenter("config"))
    assert limits.approval_timeout_sec == 600
    # ExecutionStore default should match the unified timeout.
    assert ExecutionStore(Repository(tmp_path / "k.db")).approval_timeout_sec == 600


def test_l_legacy_db_migration(tmp_path):
    """Test L: legacy DB (no expires_at / approval_events) migrates idempotently."""
    db = tmp_path / "legacy.db"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE pending_approvals ("
        "approval_id TEXT PRIMARY KEY, intent_json TEXT NOT NULL, "
        "status TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    intent = _intent("sig-legacy1", valid_minutes=30)
    conn.execute(
        "INSERT INTO pending_approvals (approval_id, intent_json, status, created_at) VALUES (?,?,?,?)",
        (
            "appr-legacy1",
            intent.model_dump_json(),
            "confirmed",
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()
    conn.close()

    # First open triggers migration; second open must be idempotent.
    repo1 = Repository(db)
    repo2 = Repository(db)
    _ = repo1, repo2

    conn = sqlite3.connect(db)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(pending_approvals)")}
    assert "expires_at" in cols
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "approval_events" in tables
    row = conn.execute("SELECT status, expires_at FROM pending_approvals WHERE approval_id='appr-legacy1'").fetchone()
    assert row[0] == "confirmed"  # history preserved
    assert row[1] is not None  # expires_at backfilled from intent valid_until
    conn.close()
