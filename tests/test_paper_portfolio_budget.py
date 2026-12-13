"""Offline drills. All approvals, observations and fills are synthetic."""
import multiprocessing
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from sigforge.application.paper_portfolio_budget import PaperBudgetError, PaperPortfolioBudget
from sigforge.application.production_execution_attempt_ledger import (
    STATE_COMPLETE,
    STATE_SUBMITTED,
    STATE_SUBMITTING,
    ProductionExecutionAttemptLedger,
)
from sigforge.application.production_execution_authorization_producer import (
    revoke_production_execution_authorization,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context
from tests.test_authorized_decision_to_intent import SYMBOL, _authorize, _chain
from tests.test_execution_paper_flow_integration import _limits

ACCOUNT = "FUT-ACCT-VS01B"


def _venue():
    return FakeExchange(balance=D("200"), prices={SYMBOL: D("100")})


def _case(path, now, tag):
    chain = _chain(path, now=now, tag=tag)
    result = _authorize(chain)
    attempt = chain.ledger.reserve(
        authorization_id=result.authorization.authorization_id,
        strategy_decision_id=chain.decision.strategy_decision_id,
        trade_intent_id=result.intent.intent_id,
        attempt_cap=result.authorization.attempt_cap,
        now=now,
    )
    return dict(intent=result.intent, attempt_id=attempt.attempt_id, authorization_store=chain.auth_store,
                ledger=chain.ledger, now=now)


def _worker(path, case, barrier, output):
    guard = PaperPortfolioBudget(path, ACCOUNT)
    barrier.wait(timeout=30)
    try:
        guard.reserve(exchange=_venue(), **case)
        output.put("held")
    except PaperBudgetError as exc:
        output.put(str(exc))


def test_workers_compete_for_one_budget(tmp_path):
    now = datetime.now(timezone.utc)
    guard = PaperPortfolioBudget.create(tmp_path, ACCOUNT, capital=D(15), loss_limit=D(1))
    ctx = multiprocessing.get_context("spawn")
    barrier, output = ctx.Barrier(2), ctx.Queue()
    workers = [
        ctx.Process(target=_worker, args=(guard.path, _case(tmp_path, now, tag), barrier, output))
        for tag in ("A", "B")
    ]
    try:
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=45)
            assert worker.exitcode == 0
        assert sorted(output.get(timeout=2) for _ in workers) == ["CAPITAL_LIMIT", "held"]
    finally:
        for worker in workers:
            if worker.is_alive():
                worker.terminate()
                worker.join()
        output.close()


@pytest.mark.parametrize(("protect", "pnl"), [("stop", D("-0.20")), ("take", D("0.60"))])
def test_decision_through_protection_reconciliation_and_loss_carry(tmp_path, protect, pnl):
    now = datetime.now(timezone.utc)
    guard = PaperPortfolioBudget.create(tmp_path, ACCOUNT, capital=D(10), loss_limit=D("0.30"))
    case = _case(tmp_path, now, "A")
    other = _case(tmp_path, now, "B")
    attempt = case["attempt_id"]
    ledger = case["ledger"]
    ex = _venue()
    repo = Repository(tmp_path / "paper.db")
    pipe = ExecutionPipeline(ex, repo, _limits(), audit_dir=tmp_path / "audit",
                             risk_guard_v0=True, trading_context=make_paper_trading_context())
    proposal = pipe.propose(case["intent"])
    assert proposal.approval
    guard.reserve(exchange=ex, **case)
    with pytest.raises(PaperBudgetError, match="DUPLICATE_DECISION"):
        guard.reserve(exchange=ex, **case)
    ledger.mark(attempt, STATE_SUBMITTING)
    order = pipe.confirm_and_execute(proposal.approval.approval_id)
    assert order.success and order.amount * order.fill_price == case["intent"].entry.notional_usdt

    # Drop the acknowledgement. A new worker cannot infer failure or recycle risk.
    guard = PaperPortfolioBudget(guard.path, ACCOUNT)
    ledger = ProductionExecutionAttemptLedger(ledger.path)
    with pytest.raises(PaperBudgetError, match="ATTEMPT_MISMATCH"):
        guard.reserve(exchange=ex, **case)
    with pytest.raises(PaperBudgetError, match="CAPITAL_LIMIT"):
        guard.reserve(exchange=ex, **other)
    with pytest.raises(PaperBudgetError, match="UNRESOLVED_ATTEMPT"):
        guard.settle_flat(attempt, ledger=ledger, exchange=ex, repository=repo)

    observed = ex.query_order(SYMBOL, client_order_id=order.client_order_id)
    assert observed["id"] == order.order_id and D(str(observed["filled"])) == order.amount
    ledger.mark(attempt, STATE_SUBMITTED, exchange_order_id=observed["id"])
    pos, = repo.list_open_positions()
    assert pos.stop_loss_order_id and pos.take_profit_order_ids
    # FakeExchange does not populate position sizes on entry. Replay a partial
    # inventory observation first, then the final quantity from the filled order.
    ex.set_position_size(SYMBOL, pos.size / 2)
    with pytest.raises(PaperBudgetError, match="CAPITAL_LIMIT"):
        guard.reserve(exchange=ex, **other)
    ex.set_position_size(SYMBOL, pos.size)
    ledger.mark(attempt, STATE_COMPLETE)
    stop, take = pos.stop_loss_order_id, pos.take_profit_order_ids[0]
    trigger, sibling = (stop, take) if protect == "stop" else (take, stop)
    ex.fill_order(trigger)
    assert pipe.run_protector()["closed_positions"] == [pos.position_id]
    assert ex.fetch_position_size(SYMBOL) == 0 and not repo.list_open_positions()
    fills = repo.list_fills_for_symbol(SYMBOL)
    assert len(fills) == 2
    assert all(fill["fee_usdt"] is None for fill in fills)
    gross = sum((1 if fill["side"] == "sell" else -1) * D(fill["amount"]) * D(fill["price"])
                for fill in fills)
    assert gross == pnl  # gross paper cash only, no real economic binding
    settlement = dict(ledger=ledger, exchange=ex, repository=repo)
    if ex.fetch_open_conditional_orders(SYMBOL):
        with pytest.raises(PaperBudgetError, match="NOT_FLAT"):
            guard.settle_flat(attempt, **settlement)
        ex.cancel_conditional_order(SYMBOL, sibling)
    with pytest.raises(PaperBudgetError, match="INCOMPLETE_FILLS"):
        guard.settle_flat(attempt, **dict(settlement, repository=Repository(tmp_path / "empty.db")))
    assert guard.settle_flat(attempt, **settlement) == gross
    assert guard.settle_flat(attempt, **settlement) == gross
    if pnl < 0:
        with pytest.raises(PaperBudgetError, match="LOSS_LIMIT"):
            guard.reserve(exchange=ex, **other)
    else:
        guard.reserve(exchange=ex, **other)


def test_revocation_expiry_missing_account_and_unknown_inventory(tmp_path):
    now = datetime.now(timezone.utc)
    guard = PaperPortfolioBudget.create(tmp_path, ACCOUNT, capital=D(10), loss_limit=D(1))
    case = _case(tmp_path, now, "A")
    ex = _venue()
    with pytest.raises(PaperBudgetError, match="AUTHORIZATION_EXPIRED"):
        guard.reserve(exchange=ex, **dict(case, now=now + timedelta(minutes=6)))
    ex.fail_fetch_position = True
    with pytest.raises(RuntimeError, match="unavailable"):
        guard.reserve(exchange=ex, **case)
    ex.fail_fetch_position = False
    revoke_production_execution_authorization(
        authorization_id=case["intent"].authorization_id, revoked_by="HUMAN_GOVERNANCE_DECISION",
        reason="paper revocation", store=case["authorization_store"], now=now,
    )
    with pytest.raises(PaperBudgetError, match="AUTHORIZATION_REVOKED"):
        guard.reserve(exchange=ex, **case)
    missing = PaperPortfolioBudget(tmp_path / "missing.sqlite", ACCOUNT)
    with pytest.raises(sqlite3.OperationalError):
        missing.reserve(exchange=ex, **case)
    assert not missing.path.exists()
