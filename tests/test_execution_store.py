from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.execution import PendingApproval
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.persistence.repository import Repository


def _intent(valid_minutes=60):
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=valid_minutes),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


@pytest.fixture()
def store(tmp_path):
    return ExecutionStore(Repository(tmp_path / "qf.db"), approval_timeout_sec=90)


def _pending(intent):
    return PendingApproval(
        approval_id="appr-1", intent=intent, created_at=datetime.now(timezone.utc)
    )


def test_add_and_get_pending(store):
    store.add_pending(_pending(_intent()))
    assert store.get_pending("appr-1") is not None
    assert store.pending_symbols() == {"BTC/USDT"}


def test_daily_pnl_and_open_count_via_repo(store):
    assert store.daily_pnl_pct == Decimal("0")
    store.daily_pnl_pct = Decimal("-0.02")
    assert store.daily_pnl_pct == Decimal("-0.02")
    assert store.open_position_count == 0


def test_expire_stale_marks_expired(store):
    store.add_pending(_pending(_intent(valid_minutes=-1)))
    expired = store.expire_stale()
    assert "appr-1" in expired
    assert store.pending_symbols() == set()


def test_pending_reloads_from_repo(tmp_path):
    repo = Repository(tmp_path / "qf.db")
    store1 = ExecutionStore(repo, approval_timeout_sec=90)
    store1.add_pending(_pending(_intent()))
    store2 = ExecutionStore(repo, approval_timeout_sec=90)
    assert store2.get_pending("appr-1") is not None
