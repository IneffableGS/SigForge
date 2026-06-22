from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.approval import ApprovalManager
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.persistence.repository import Repository


def _intent(intent_type=IntentType.OPEN_LONG, valid_minutes=60):
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=valid_minutes),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


@pytest.fixture()
def manager(tmp_path):
    store = ExecutionStore(Repository(tmp_path / "qf.db"), approval_timeout_sec=90)
    return ApprovalManager(store)


def test_create_pending_for_approval_intent(manager):
    approval = manager.create_pending(_intent())
    assert approval is not None
    assert approval.status == "pending"


def test_auto_intent_returns_none(manager):
    assert manager.create_pending(_intent(intent_type=IntentType.STOP_LOSS)) is None


def test_duplicate_symbol_rejected(manager):
    manager.create_pending(_intent())
    with pytest.raises(ValueError):
        manager.create_pending(_intent())


def test_confirm_sets_confirmed(manager):
    approval = manager.create_pending(_intent())
    confirmed = manager.confirm(approval.approval_id)
    assert confirmed.status == "confirmed"


def test_reject_sets_rejected(manager):
    approval = manager.create_pending(_intent())
    rejected = manager.reject(approval.approval_id)
    assert rejected.status == "rejected"


def test_confirm_unknown_raises(manager):
    with pytest.raises(KeyError):
        manager.confirm("nope")


def test_confirm_expired_intent_raises(manager):
    approval = manager.create_pending(_intent(valid_minutes=-1))
    with pytest.raises(ValueError):
        manager.confirm(approval.approval_id)
