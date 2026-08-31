"""WP-03: pipeline-level confirm semantics (duplicate / cross-process)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context
from tests.integration.spine_fixtures import make_limits


def _intent(intent_id: str) -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _pipeline(tmp_path, db_name: str = "p.db"):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / db_name)
    pipe = ExecutionPipeline(
        ex,
        repo,
        make_limits(),
        audit_dir=tmp_path / "audit",
        data_dir=tmp_path,
        mode="paper",
        risk_guard_v0=True,
        policy_spine_v1=True,
        trading_context=make_paper_trading_context(),
        submission_ledger_v0=True,
    )
    return pipe, ex


def _entry_calls(ex: FakeExchange) -> list[dict]:
    return [o for o in ex._orders.values() if o.get("side") == "buy"]


def test_duplicate_confirm_does_not_execute_twice(tmp_path):
    """Same approval confirmed twice -> exactly one execution submission."""
    pipe, ex = _pipeline(tmp_path)
    intent = _intent("sig-pc1")
    proposal = pipe.propose(intent, trace_id="pc1")
    assert proposal.approval is not None

    first = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="pc1")
    assert first.success is True
    assert len(_entry_calls(ex)) == 1

    second = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="pc1")
    assert second.success is False
    assert "[APPROVAL]" in second.message
    assert len(_entry_calls(ex)) == 1


def test_cross_process_confirm_via_new_pipeline(tmp_path):
    """Pipeline A creates pending; pipeline B (same DB) confirms and executes."""
    pipe_a, _ex_a = _pipeline(tmp_path, "x.db")
    intent = _intent("sig-pcx")
    proposal = pipe_a.propose(intent, trace_id="pcx")
    assert proposal.approval is not None

    pipe_b, ex_b = _pipeline(tmp_path, "x.db")
    order = pipe_b.confirm_and_execute(proposal.approval.approval_id, trace_id="pcx")
    assert order.success is True
    assert len(_entry_calls(ex_b)) == 1


def test_confirm_after_reject_does_not_execute(tmp_path):
    """Rejected approval must never execute."""
    pipe, ex = _pipeline(tmp_path)
    intent = _intent("sig-pcr")
    proposal = pipe.propose(intent, trace_id="pcr")
    assert proposal.approval is not None

    pipe.reject(proposal.approval.approval_id, reason="user rejected")
    order = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="pcr")
    assert order.success is False
    assert "[APPROVAL]" in order.message
    assert len(_entry_calls(ex)) == 0
