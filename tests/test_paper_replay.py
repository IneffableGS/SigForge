"""Synthetic D7 fixture, optional real historical aggregate prints, simulated orders only."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
import hashlib
import json
import os
from pathlib import Path

import pytest

from sigforge.application.paper_portfolio_budget import PaperBudgetError, PaperPortfolioBudget, target_deltas
from sigforge.application.production_execution_attempt_ledger import STATE_COMPLETE, STATE_SUBMITTED
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context
from tests.test_authorized_decision_to_intent import _chain, _authorize, _engine_content
from tests.test_execution_paper_flow_integration import _limits
from tests.test_paper_portfolio_budget import ACCOUNT, _case

SYMBOLS = ("BTC/USDT", "ETH/USDT")


def _scope(intent, cap=D("10")):
    p = intent.decision_provenance
    return p.strategy_identity, p.strategy_version, cap


def _ticks(symbol, folder):
    if not folder:
        return [(0, D(100)), (1000, D(101)), (1100, D(100)), (2000, D(101))], None
    raw = (Path(folder) / (symbol.replace("/", "") + ".jsonl")).read_bytes()
    events = [json.loads(row) for row in raw.splitlines()]
    assert all(e["s"] == symbol.replace("/", "") for e in events)
    prints = [e for e in events if e["e"] == "aggTrade"]
    assert all(b["E"] >= a["E"] and b["a"] == a["a"] + 1 for a, b in zip(prints, prints[1:]))
    return [(row["E"], D(row["p"])) for row in prints], hashlib.sha256(raw).hexdigest()


def test_paper_cycle(tmp_path):
    folder = os.environ.get("SIGFORGE_PAPER_REPLAY")
    now = datetime.now(timezone.utc)
    repo = Repository(tmp_path / "paper.db")
    ex = FakeExchange(balance=D("200"))
    guard = PaperPortfolioBudget.create(tmp_path, ACCOUNT, capital=D(20), loss_limit=D(1))
    pipe = ExecutionPipeline(ex, repo, _limits(), audit_dir=tmp_path / "audit",
                             risk_guard_v0=True, trading_context=make_paper_trading_context())
    tapes, hashes, orders, events = {}, {}, {}, {}
    for s in SYMBOLS:
        tapes[s], hashes[s] = _ticks(s, folder)
    decision_ms = max(rows[0][0] for rows in tapes.values()) + 1000
    flows = {s: abs(next(p for t, p in ticks if t >= decision_ms) / ticks[0][1] - 1)
             for s, ticks in tapes.items()}
    # A toy fixed 90% deployment; assign more to the less variable first interval.
    stable = min(flows, key=flows.get)
    weights = {s: D(".50") if s == stable else D(".40") for s in SYMBOLS}
    deltas = target_deltas(D(20), weights, dict.fromkeys(SYMBOLS, D(0)),
                           dict.fromkeys(SYMBOLS, (D(0), D(0))))
    decision_ms = max(next(t for t, _ in rows if t >= decision_ms) for rows in tapes.values())
    for s in SYMBOLS:
        t, price = next((t, p) for t, p in tapes[s] if t > decision_ms)
        ex.set_price(s, price)
        qty = (deltas[s] // (price * D(".0001"))) * D(".0001")
        target = price * qty
        content = replace(_engine_content(now=now), position_size=target / D(200), notional_usdt=target,
                          stop_distance_pct=D(".0005"), take_profit_pct=D(".0005"),
                          decision_reason=f"Paper replay {decision_ms} {s} target {deltas[s]}")
        chain = _chain(tmp_path, now=now, tag=s[:3], symbol=s, content=content)
        result = _authorize(chain, symbol=s)
        attempt = chain.ledger.reserve(authorization_id=result.authorization.authorization_id,
                                       strategy_decision_id=chain.decision.strategy_decision_id,
                                       trade_intent_id=result.intent.intent_id, attempt_cap=result.authorization.attempt_cap,
                                       now=now)
        orders[s] = dict(intent=result.intent, attempt_id=attempt.attempt_id, authorization_store=chain.auth_store,
                         ledger=chain.ledger, exchange=ex)
        events[s] = dict(entry_ms=t, target=str(target), price=str(price), id=result.intent.intent_id)
    guard.bind_window(valid_from=now, expires=now+timedelta(minutes=1), max_entries=2,
                      scopes={s: _scope(c["intent"]) for s, c in orders.items()})
    for s in sorted(SYMBOLS, key=lambda sym: events[sym]["entry_ms"]):
        case = orders[s]
        # Mark every existing position at the latest event available before the new entry.
        for pos in repo.list_open_positions():
            mark = next(px for t, px in reversed(tapes[pos.symbol]) if t <= events[s]["entry_ms"])
            ex.set_price(pos.symbol, mark)
        proposal = pipe.propose(case["intent"])
        assert proposal.approval, proposal
        guard.reserve(now=now, **case)
        for pos in repo.list_open_positions():
            if not folder:
                mark = ex.fetch_ticker_price(pos.symbol)
                ex.set_price(pos.symbol, D(200))
                with pytest.raises(PaperBudgetError, match="SYMBOL_LIMIT"):
                    guard.begin_submission(now=now, repository=repo, **case)
                ex.set_price(pos.symbol, mark)
        guard.begin_submission(now=now, repository=repo, **case)
        with pytest.raises(PaperBudgetError, match="ATTEMPT_MISMATCH"):
            guard.begin_submission(now=now, repository=repo, **case)
        order = pipe.confirm_and_execute(proposal.approval.approval_id)
        assert order.success, order
        assert order.amount * order.fill_price == D(events[s]["target"])
        ex.set_position_size(s, order.amount)
        observed = ex.query_order(s, client_order_id=order.client_order_id)
        case["ledger"].mark(case["attempt_id"], STATE_SUBMITTED, exchange_order_id=observed["id"])
        case["ledger"].mark(case["attempt_id"], STATE_COMPLETE)
    assert len(repo.list_open_positions()) == 2
    feedback = D(0)
    for t, s, p in sorted((t, s, p) for s in SYMBOLS for t, p in tapes[s] if t > events[s]["entry_ms"]):
        if "exit_ms" in events[s]:
            continue
        ex.set_price(s, p)
        pos = repo.get_open_position_for_symbol(s)
        for rule in ex.fetch_open_conditional_orders(s):
            stop = rule["orderType"] == "STOP_MARKET"
            trigger = D(rule["triggerPrice"])
            if (p <= trigger if stop else p >= trigger):
                ex.fill_order(rule["algoId"])
                assert pipe.run_protector()["closed_positions"] == [pos.position_id]
                for sibling in ex.fetch_open_conditional_orders(s):
                    ex.cancel_conditional_order(s, sibling["algoId"])
                case = orders[s]
                cash = guard.settle_flat(case["attempt_id"], ledger=case["ledger"], exchange=ex, repository=repo)
                events[s].update(exit_ms=t, observed=str(p), trigger=str(trigger), gross_simulated=str(cash))
                feedback += cash
                break
    print(json.dumps(dict(source=hashes, simulation=True, authorizes_orders=False,
                          gross_simulated=str(feedback), observations=events)))
    assert not repo.list_open_positions()
    assert not ex.fetch_open_conditional_orders()


def test_targets_refuse_pending_and_leverage():
    weights = {"BTC": D(".5"), "ETH": D("-.25")}
    current = {"BTC": D("60"), "ETH": D("-15")}
    pending = dict.fromkeys(weights, (D(0), D(0)))
    assert target_deltas(D(100), weights, current, pending) == {"BTC": D("-10"), "ETH": D("-10")}
    with pytest.raises(PaperBudgetError, match="INVALID_WEIGHTS"):
        target_deltas(D(100), dict(weights, ETH=D("-.6")), current, pending)
    with pytest.raises(PaperBudgetError, match="WAIT_FOR_RECONCILIATION"):
        target_deltas(D(100), weights, current, dict(pending, BTC=(D(1), D(1))))


def test_submission_refuses_revocation_expiry_rounding_and_unmanaged_inventory(tmp_path):
    now = datetime.now(timezone.utc)
    guard = PaperPortfolioBudget.create(tmp_path, ACCOUNT, capital=D(20), loss_limit=D(1))
    ex = FakeExchange(balance=D(200), prices={SYMBOLS[0]: D("100")})
    case = _case(tmp_path, now, "P")
    del case["now"]
    expires = now + timedelta(seconds=15)
    guard.bind_window(valid_from=now, expires=expires, max_entries=1,
                      scopes={s: _scope(case["intent"]) for s in SYMBOLS})
    guard.reserve(now=now, exchange=ex, **case)
    repo = Repository(tmp_path / "repo.db")
    reopened = PaperPortfolioBudget(guard.path, ACCOUNT)
    with pytest.raises(PaperBudgetError, match="WINDOW_CLOSED"):
        reopened.begin_submission(now=expires, exchange=ex, repository=repo, **case)
    ex.set_position_size(SYMBOLS[1], D(".00001"))
    with pytest.raises(PaperBudgetError, match="UNTRACKED_INVENTORY"):
        reopened.begin_submission(now=now, exchange=ex, repository=repo, **case)
    ex.set_position_size(SYMBOLS[1], D(0))
    ex.set_price(SYMBOLS[0], D("47909.8"))
    with pytest.raises(PaperBudgetError, match="ROUNDED_EXPOSURE"):
        reopened.begin_submission(now=now, exchange=ex, repository=repo, **case)
    ex.set_price(SYMBOLS[0], D(100))
    guard.revoke_window()
    with pytest.raises(PaperBudgetError, match="WINDOW_CLOSED"):
        reopened.begin_submission(now=now, exchange=ex, repository=repo, **case)
