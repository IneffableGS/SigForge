"""M08 closure: Canonical TradeIntent -> canonical intent gate -> execution authority -> production authorization -> execution layer -> OMS (characterization only)."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.execution_handler import ExecutionIntentHandler
from sigforge.application.factory import _legacy_publish_allowed
from sigforge.application.production_canonical_gate import (
    ProductionCanonicalGateError,
    ProductionCanonicalTradeIntentGate,
)
from sigforge.application.production_execution_attempt_ledger import ProductionExecutionAttemptLedger
from sigforge.application.production_execution_authorization_store import ProductionExecutionAuthorizationStore
from sigforge.application.production_execution_authority import (
    ProductionExecutionAuthorityError,
    build_production_execution_authority,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.production_execution_authorization import ProductionExecutionAuthorization, RiskScope
from sigforge.contracts.provenance import DecisionProvenance
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context, seed_execution_truth_ok, seed_safety_normal
from tests.integration.spine_fixtures import make_intent, make_limits

FIXED_NOW = datetime(2026, 9, 26, 12, 0, tzinfo=timezone.utc)

def _risk_scope() -> RiskScope:
    return RiskScope(maximum_position=Decimal("1"), maximum_leverage=5, maximum_loss_usdt=Decimal("5"))

def _d7_record(**overrides) -> ProductionExecutionAuthorization:
    base = dict(approved_by="HUMAN_GOVERNANCE_DECISION", approved_at_utc=FIXED_NOW - timedelta(minutes=1), provenance="m08 closure", strategy_identity="identity-1", strategy_version="v1", strategy_definition_fingerprint="b" * 64, strategy_decision_id="a" * 64, authority_id="authority-1", certification_decision_ref="cert-1", candidate_id="candidate-1", symbol="BTC/USDT", account_scope="FUT-ACCT-SCOPE-1", maximum_notional=Decimal("50"), maximum_capital=Decimal("50"), risk_scope=_risk_scope(), valid_from=FIXED_NOW - timedelta(minutes=5), valid_until=FIXED_NOW + timedelta(minutes=5))
    base.update(overrides)
    return ProductionExecutionAuthorization(**base)

def _canonical_intent(*, authorization_id: str | None) -> TradeIntent:
    intent = TradeIntent(intent_id="pending", symbol="BTC/USDT", intent_type=IntentType.OPEN_LONG, intent_source=IntentSource.STRATEGY_DECISION, correlation_id="trace-m08", confidence=0.8, entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02"), notional_usdt=Decimal("10")), exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")), valid_until=datetime.now(timezone.utc) + timedelta(hours=1), agent_votes={}, dissent=[], thesis_summary="m08 closure", authorization_id=authorization_id, decision_provenance=DecisionProvenance(version="2", strategy_decision_id="a" * 64, strategy_decision_fingerprint="c" * 64, authority_id="authority-1", candidate_id="candidate-1", certification_decision_ref="cert-1", certification_decision_fingerprint="d" * 64, strategy_identity="identity-1", strategy_version="v1"))
    return intent.model_copy(update={"intent_id": intent.computed_intent_id})

def _paper_pipeline(tmp_path) -> tuple[ExecutionPipeline, FakeExchange, Repository]:
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "m08.db")
    pipe = ExecutionPipeline(ex, repo, make_limits(), audit_dir=tmp_path / "audit", mode="paper", trading_context=make_paper_trading_context())
    return pipe, ex, repo

def _testnet_pipeline(tmp_path, *, seeded: bool) -> tuple[ExecutionPipeline, FakeExchange, Repository]:
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "m08n.db")
    if seeded:
        seed_execution_truth_ok(repo)
        seed_safety_normal(repo)
    pipe = ExecutionPipeline(ex, repo, make_limits(), audit_dir=tmp_path / "audit", mode="testnet", trading_context=None)
    return pipe, ex, repo

def _oms_spy(pipe, monkeypatch) -> list[str]:
    calls: list[str] = []
    original = pipe.oms.execute_command
    def _wrapped(*args, **kwargs):
        calls.append("execute_command")
        return original(*args, **kwargs)
    monkeypatch.setattr(pipe.oms, "execute_command", _wrapped)
    return calls

def _entry_spy(ex, monkeypatch) -> list[str]:
    calls: list[str] = []
    original = ex.create_entry_order
    def _wrapped(*args, **kwargs):
        calls.append("create_entry_order")
        return original(*args, **kwargs)
    monkeypatch.setattr(ex, "create_entry_order", _wrapped)
    return calls

class _AcceptingGate:
    def validate(self, intent) -> None:
        return None

def test_m08_ad_hitl_required_then_confirm_allows_oms(tmp_path, monkeypatch) -> None:
    """A/D/E: OPEN -> PendingApproval with NO ORDER; confirm -> OMS order."""
    pipe, ex, _repo = _paper_pipeline(tmp_path)
    oms_calls = _oms_spy(pipe, monkeypatch)
    entry_calls = _entry_spy(ex, monkeypatch)
    intent = make_intent(correlation_id="m08-ad")
    proposal = pipe.propose(intent, trace_id="m08-ad")
    assert proposal.approval is not None
    assert proposal.auto_result is None
    assert oms_calls == []
    assert entry_calls == []
    assert ex._orders == {}
    result = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="m08-ad")
    assert result.success is True
    assert entry_calls != []
    assert ex._orders != {}

def test_m08_b_legacy_provenance_blocked_no_oms(tmp_path) -> None:
    """B: legacy intent fails canonical intent gate; execution authority ingress never reaches pipeline.propose."""
    from sigforge.application.strategy_engine.intent_adapter import strategy_decision_to_intent as legacy_build
    from sigforge.application.strategy_engine.contract import StrategyAction, StrategyDecision
    decision = StrategyDecision(action=StrategyAction.OPEN_LONG, direction="long", expected_gross_edge_bps=Decimal("30"), expected_cost_bps=Decimal("5"), expected_net_edge_bps=Decimal("25"), net_edge_ci_low_bps=Decimal("10"), confidence=Decimal("0.8"), horizon=6, stop_distance_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06"), risk_budget_pct=Decimal("0.01"), position_size=Decimal("0.05"), notional_usdt=Decimal("10"), leverage=1, candidate_id="cand-m08", decision_timestamp=datetime.now(timezone.utc), expiry=datetime.now(timezone.utc) + timedelta(minutes=5), decision_reason="m08 legacy")
    assert legacy_build(decision, symbol="BTC/USDT", intent_source=IntentSource.STRATEGY_DECISION) is None
    legacy_intent = legacy_build(decision, symbol="BTC/USDT")
    assert legacy_intent is not None
    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(SimpleNamespace(resolve=lambda i: SimpleNamespace(ok=True))).validate(legacy_intent)
    proposed: list = []
    class _Pipe:
        mode = "live"
        def propose(self, intent, *, trace_id=None):
            proposed.append(intent)
    gate = ProductionCanonicalTradeIntentGate(SimpleNamespace(resolve=lambda i: SimpleNamespace(ok=True)))
    authority = build_production_execution_authority(_Pipe(), mode="live", canonical_gate=gate)
    with pytest.raises(ProductionExecutionAuthorityError):
        authority.propose(legacy_intent, trace_id="m08-b")
    assert proposed == []

def test_m08_c_missing_consumed_d7_no_order(tmp_path) -> None:
    """C + persistence: missing/consumed production authorization -> handler verdict fail, pipeline.propose never runs."""
    import asyncio
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    record = store.append(_d7_record())
    ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    class _Pipe:
        mode = "live"
        proposed: list = []
        def propose(self, intent, *, trace_id=None):
            self.proposed.append(intent)
    async def _run(intent, trace):
        pipe = _Pipe()
        handler = ExecutionIntentHandler(pipe, authorization_store=store, attempt_ledger=ledger)
        await handler.handle(Event(event_type=EventType.TRADE_INTENT, trace_id=trace, source="test", payload=intent.model_dump(mode="json")))
        return pipe, handler
    missing = _canonical_intent(authorization_id=None)
    pipe, handler = asyncio.get_event_loop().run_until_complete(_run(missing, "m08-c-missing")) if False else (None, None)
    import asyncio as _aio
    pipe, handler = _aio.run(_run(missing, "m08-c-missing"))
    assert pipe.proposed == []
    assert handler.last_authorization_verdict.ok is False
    attempt = ledger.reserve(authorization_id=record.authorization_id, strategy_decision_id="a" * 64, attempt_cap=1)
    ledger.mark(attempt.attempt_id, "ABORTED", reason="consumed")
    valid = _canonical_intent(authorization_id=record.authorization_id)
    pipe2, handler2 = _aio.run(_run(valid, "m08-c-consumed"))
    assert pipe2.proposed == []
    assert handler2.last_authorization_verdict.ok is False

def test_m08_f_pending_identity_mutation_blocked(tmp_path, monkeypatch) -> None:
    """F: tampered pending identity -> execution authority confirm BLOCK, no OMS."""
    pipe, ex, _repo = _testnet_pipeline(tmp_path, seeded=True)
    entry_calls = _entry_spy(ex, monkeypatch)
    intent = make_intent(correlation_id="m08-f")
    proposal = pipe.propose(intent, trace_id="m08-f")
    assert proposal.approval is not None
    tampered = proposal.approval.intent.model_copy(update={"symbol": "ETH/USDT"})
    pipe.store.update_pending(proposal.approval.model_copy(update={"intent": tampered}))
    authority = build_production_execution_authority(pipe, mode="testnet", canonical_gate=_AcceptingGate())
    authority = build_production_execution_authority(pipe, mode="testnet", canonical_gate=_AcceptingGate())
    try:
        result = authority.confirm_and_execute(proposal.approval.approval_id, trace_id="m08-f")
    except Exception:
        result = None
    # F invariant is NO ORDER: tampered pending must never reach exchange submission.
    assert entry_calls == []
    assert ex._orders == {}
    assert result is None or getattr(result, "success", False) is False
    assert entry_calls == []
    assert ex._orders == {}

def test_m08_g_risk_failure_no_oms(tmp_path, monkeypatch) -> None:
    """G: risk spine fail -> BLOCK, OMS.execute_command never called."""
    from sigforge.contracts.execution import RiskCheckResult
    pipe, ex, _repo = _paper_pipeline(tmp_path)
    oms_calls = _oms_spy(pipe, monkeypatch)
    monkeypatch.setattr(pipe, "_spine_pre_size_post", lambda intent, context, confirm_price=None: (__import__("sigforge.contracts.policy", fromlist=["x"]).RiskVerdict(stage="PRE", passed=False, reason_codes=("forced-risk-deny",)), None, None, ["forced-risk-deny"]))
    proposal = pipe.propose(make_intent(correlation_id="m08-g"), trace_id="m08-g")
    assert proposal.risk_passed is False
    assert proposal.approval is None
    assert oms_calls == []
    assert ex._orders == {}

def test_m08_h_safety_denial_no_exchange_order(tmp_path, monkeypatch) -> None:
    """H: unseeded testnet safety gate deny -> confirm fails, no exchange submission."""
    pipe, ex, _repo = _testnet_pipeline(tmp_path, seeded=False)
    entry_calls = _entry_spy(ex, monkeypatch)
    intent = make_intent(correlation_id="m08-h")
    proposal = pipe.propose(intent, trace_id="m08-h")
    assert proposal.approval is not None
    result = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id="m08-h")
    assert result.success is False
    assert entry_calls == []
    assert ex._orders == {}

def test_m08_ij_simulation_isolated_legacy_live_blocked() -> None:
    """I/J: simulation surfaces stay non-production; legacy never enters live/testnet."""
    assert _legacy_publish_allowed("paper", False) is True
    assert _legacy_publish_allowed("dry_run", False) is True
    assert _legacy_publish_allowed("live", False) is False
    assert _legacy_publish_allowed("testnet", False) is False
    sim_intent = make_intent(correlation_id="m08-i")
    assert sim_intent.authorization_id is None
    assert sim_intent.intent_source is not IntentSource.STRATEGY_DECISION
    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(SimpleNamespace(resolve=lambda i: SimpleNamespace(ok=True))).validate(sim_intent)
