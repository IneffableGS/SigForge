"""End-to-end autonomous paper trading, pre-authorization lifecycle, and fault recovery tests."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest

from sigforge.application.autonomous_preauth import (
    STATE_ACTIVE,
    STATE_EXPIRED,
    STATE_REVOKED,
    STATE_SUSPENDED,
    AutonomousPaperCoordinator,
    PreAuthorizationError,
    PreAuthorizationMandate,
    PreAuthorizationStore,
    StrategyScopeBinding,
)
from sigforge.application.paper_portfolio_budget import PaperBudgetError, PaperPortfolioBudget
from sigforge.application.production_execution_attempt_ledger import STATE_SUBMITTING
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context
from tests.test_authorized_decision_to_intent import _authorize, _chain, _engine_content
from tests.test_execution_paper_flow_integration import _limits

ACCOUNT = "FUT-ACCT-VS01B"


def _make_intent_case(tmp_path, now, symbol, tag, notional=D("10")):
    content = replace(
        _engine_content(now=now),
        position_size=notional / D(200),
        notional_usdt=notional,
        stop_distance_pct=D("0.02"),
        take_profit_pct=D("0.06"),
        decision_reason=f"Autonomous paper E2E {symbol} {tag}",
    )
    chain = _chain(tmp_path, now=now, tag=tag, symbol=symbol, content=content)
    res = _authorize(chain, symbol=symbol)
    att = chain.ledger.reserve(
        authorization_id=res.authorization.authorization_id,
        strategy_decision_id=chain.decision.strategy_decision_id,
        trade_intent_id=res.intent.intent_id,
        attempt_cap=res.authorization.attempt_cap,
        now=now,
    )
    return dict(
        intent=res.intent,
        attempt_id=att.attempt_id,
        authorization_store=chain.auth_store,
        ledger=chain.ledger,
    )


def test_mandate_rejects_ai_approver_and_non_paper_plane():
    now = datetime.now(timezone.utc)
    sc = (StrategyScopeBinding("strat-a", "1.0", "BTC/USDT", D("10")),)
    with pytest.raises(PreAuthorizationError, match="OWNER_APPROVER_REQUIRED"):
        PreAuthorizationMandate(
            mandate_id="M-BAD-AI",
            account_scope=ACCOUNT,
            granted_by="AI",
            granted_at=now,
            valid_from=now,
            expires_at=now + timedelta(hours=1),
            scopes=sc,
            capital_budget_usdt=D("20"),
            max_loss_usdt=D("2"),
            max_entries=2,
        )
    with pytest.raises(PreAuthorizationError, match="ONLY_PAPER_PLANE"):
        PreAuthorizationMandate(
            mandate_id="M-BAD-LIVE",
            account_scope=ACCOUNT,
            granted_by="IneffableGS",
            granted_at=now,
            valid_from=now,
            expires_at=now + timedelta(hours=1),
            scopes=sc,
            capital_budget_usdt=D("20"),
            max_loss_usdt=D("2"),
            max_entries=2,
            execution_plane="mainnet",
        )


def test_autonomous_paper_e2e_multi_asset_kill_switch_revocation_and_recovery(tmp_path):
    now = datetime.now(timezone.utc)
    ex = FakeExchange(balance=D("200"), prices={"BTC/USDT": D("100"), "ETH/USDT": D("100"), "SOL/USDT": D("100")})
    repo = Repository(tmp_path / "paper.db")
    pipe = ExecutionPipeline(
        ex, repo, _limits(), audit_dir=tmp_path / "audit", risk_guard_v0=True, trading_context=make_paper_trading_context()
    )
    budget = PaperPortfolioBudget.create(
        tmp_path, ACCOUNT, capital=D("25"), loss_limit=D("2"), fee_bps=D("5"), gap_buffer_bps=D("10")
    )
    store = PreAuthorizationStore(tmp_path / "preauth.sqlite")

    btc_case = _make_intent_case(tmp_path, now, "BTC/USDT", "BTC1", notional=D("10"))
    eth_case = _make_intent_case(tmp_path, now, "ETH/USDT", "ETH1", notional=D("10"))
    p_btc = btc_case["intent"].decision_provenance
    p_eth = eth_case["intent"].decision_provenance

    mandate = PreAuthorizationMandate(
        mandate_id="M-PAPER-001",
        account_scope=ACCOUNT,
        granted_by="IneffableGS",
        granted_at=now,
        valid_from=now,
        expires_at=now + timedelta(hours=1),
        scopes=(
            StrategyScopeBinding(p_btc.strategy_identity, p_btc.strategy_version, "BTC/USDT", D("15")),
            StrategyScopeBinding(p_eth.strategy_identity, p_eth.strategy_version, "ETH/USDT", D("15")),
        ),
        capital_budget_usdt=D("25"),
        max_loss_usdt=D("2"),
        max_entries=4,
    )
    ks_state = {"ok": True}
    coord = AutonomousPaperCoordinator(
        mandate=mandate,
        store=store,
        budget=budget,
        exchange=ex,
        repository=repo,
        pipeline=pipe,
        kill_switch_ok=lambda: ks_state["ok"],
    )
    sha = coord.bind_and_activate(now=now)
    assert len(sha) == 64

    # 1. Autonomous BTC entry succeeds without per-trade HITL.
    entry_btc = coord.execute_autonomous_entry(now=now, **btc_case)
    assert entry_btc["symbol"] == "BTC/USDT"
    assert len(repo.list_open_positions()) == 1

    # 2. Out-of-scope SOL inventory injected -> ETH entry MUST be blocked!
    ex.set_position_size("SOL/USDT", D("1"))
    with pytest.raises(PaperBudgetError, match="UNTRACKED_INVENTORY:SOL/USDT"):
        coord.execute_autonomous_entry(now=now, **eth_case)
    ex.set_position_size("SOL/USDT", D("0"))

    # 3. Kill switch trip blocks new ETH entry (close-only degradation), while BTC close still succeeds!
    ks_state["ok"] = False
    with pytest.raises(PreAuthorizationError, match="KILL_SWITCH_DEGRADED_CLOSE_ONLY"):
        coord.execute_autonomous_entry(now=now, **eth_case)

    btc_pos = repo.get_open_position_for_symbol("BTC/USDT")
    assert btc_pos is not None
    settled = coord.close_and_settle_position(
        attempt_id=btc_case["attempt_id"],
        symbol="BTC/USDT",
        ledger=btc_case["ledger"],
        trigger_order_id=btc_pos.take_profit_order_ids[0],
        now=now + timedelta(minutes=1),
        allow_fees=True,
        funding_usdt=D("-0.01"),
        slippage_usdt=D("0.005"),
    )
    assert settled["source_plane"] == "PAPER_SIMULATION"
    assert D(settled["net_pnl_usdt"]) == D("0.59")

    # 4. Restore kill switch, open ETH, simulate crash/anomaly recovery -> auto-suspends mandate!
    ks_state["ok"] = True
    entry_eth = coord.execute_autonomous_entry(now=now + timedelta(minutes=2), **eth_case)
    assert entry_eth["symbol"] == "ETH/USDT"

    # Inject a simulated mid-submission crash on a third attempt -> restart recovery auto-suspends!
    btc_case2 = _make_intent_case(tmp_path, now + timedelta(minutes=3), "BTC/USDT", "BTC2", notional=D("10"))
    btc_case2["ledger"].mark(btc_case2["attempt_id"], STATE_SUBMITTING, now=now + timedelta(minutes=3))
    recov = coord.recover_after_restart(
        ledgers={btc_case2["attempt_id"]: btc_case2["ledger"]},
        now=now + timedelta(minutes=4),
    )
    assert recov["auto_suspended"] is True
    assert store.get("M-PAPER-001")["state"] == STATE_SUSPENDED

    # 5. Revocation is terminal and immediately closes budget window.
    coord.revoke(actor="IneffableGS", reason="drill complete", now=now + timedelta(minutes=5))
    snap = coord.snapshot(now=now + timedelta(minutes=5))
    assert snap["mandate"]["state"] == STATE_REVOKED
    assert snap["authorizes_live_orders"] is False
    assert len(snap["attributions"]) == 1

    # Revoked mandate cannot be reactivated.
    with pytest.raises(PreAuthorizationError, match="REVOKED_MANDATE_IS_TERMINAL"):
        store.transition("M-PAPER-001", STATE_ACTIVE, actor="IneffableGS", reason="retry", now=now + timedelta(minutes=6))


def test_mandate_auto_expires_on_window_end(tmp_path):
    now = datetime.now(timezone.utc)
    ex = FakeExchange(balance=D("200"), prices={"BTC/USDT": D("100")})
    repo = Repository(tmp_path / "paper.db")
    pipe = ExecutionPipeline(
        ex, repo, _limits(), audit_dir=tmp_path / "audit", risk_guard_v0=True, trading_context=make_paper_trading_context()
    )
    budget = PaperPortfolioBudget.create(tmp_path, ACCOUNT, capital=D("20"), loss_limit=D("1"))
    store = PreAuthorizationStore(tmp_path / "preauth.sqlite")
    c = _make_intent_case(tmp_path, now, "BTC/USDT", "EXP1", notional=D("10"))
    p = c["intent"].decision_provenance
    mandate = PreAuthorizationMandate(
        mandate_id="M-EXP-001",
        account_scope=ACCOUNT,
        granted_by="IneffableGS",
        granted_at=now,
        valid_from=now,
        expires_at=now + timedelta(minutes=1),
        scopes=(StrategyScopeBinding(p.strategy_identity, p.strategy_version, "BTC/USDT", D("15")),),
        capital_budget_usdt=D("20"),
        max_loss_usdt=D("1"),
        max_entries=1,
    )
    coord = AutonomousPaperCoordinator(
        mandate=mandate, store=store, budget=budget, exchange=ex, repository=repo, pipeline=pipe
    )
    coord.bind_and_activate(now=now)
    with pytest.raises(PreAuthorizationError, match="MANDATE_EXPIRED"):
        coord.execute_autonomous_entry(now=now + timedelta(minutes=2), **c)
    assert store.get("M-EXP-001")["state"] == STATE_EXPIRED
