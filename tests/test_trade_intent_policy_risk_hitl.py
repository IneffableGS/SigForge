"""M20: TradeIntent -> Policy -> Risk -> HITL -> Execution Admission (closure, non-live)."""
from __future__ import annotations
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace


def _m20_intent(correlation_id="m20-t1"):
    from tests.integration.spine_fixtures import make_intent
    return make_intent(correlation_id=correlation_id)


def _m20_pipeline(tmp_path):
    from sigforge.layer5_execution.exchange.fake import FakeExchange
    from sigforge.layer5_execution.pipeline import ExecutionPipeline
    from sigforge.persistence.repository import Repository
    from tests.conftest import make_paper_trading_context
    from tests.integration.spine_fixtures import make_limits
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "m20.db")
    pipe = ExecutionPipeline(ex, repo, make_limits(), audit_dir=tmp_path / "audit", mode="paper", trading_context=make_paper_trading_context())
    return pipe, ex, repo


def test_m20a_valid_intent_reaches_admission(tmp_path):
    pipe, ex, _ = _m20_pipeline(tmp_path)
    proposal = pipe.propose(_m20_intent("m20-a"), trace_id="m20-a")
    assert proposal.approval is not None
    assert proposal.auto_result is None
    assert ex._orders == {}


def test_m20b_invalid_intent_rejected_before_policy(tmp_path):
    from sigforge.application.production_canonical_gate import ProductionCanonicalGateError, ProductionCanonicalTradeIntentGate
    from sigforge.application.strategy_engine.intent_adapter import strategy_decision_to_intent as legacy_build
    from sigforge.application.strategy_engine.contract import StrategyAction, StrategyDecision
    from datetime import datetime, timezone
    decision = StrategyDecision(action=StrategyAction.OPEN_LONG, direction="long", expected_gross_edge_bps=Decimal("30"), expected_cost_bps=Decimal("5"), expected_net_edge_bps=Decimal("25"), net_edge_ci_low_bps=Decimal("10"), confidence=Decimal("0.8"), horizon=6, stop_distance_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06"), risk_budget_pct=Decimal("0.01"), position_size=Decimal("0.05"), notional_usdt=Decimal("10"), leverage=1, candidate_id="cand-m20", decision_timestamp=datetime.now(timezone.utc), expiry=datetime.now(timezone.utc) + timedelta(minutes=5), decision_reason="m20 invalid lineage")
    assert legacy_build(decision, symbol="BTC/USDT", intent_source=__import__("sigforge.contracts.intent_source", fromlist=["x"]).IntentSource.STRATEGY_DECISION) is None
    legacy_intent = legacy_build(decision, symbol="BTC/USDT")
    with __import__("pytest").raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(SimpleNamespace(resolve=lambda i: SimpleNamespace(ok=True))).validate(legacy_intent)


def test_m20c_policy_reject_blocks_oms(tmp_path, monkeypatch):
    pipe, ex, _ = _m20_pipeline(tmp_path)
    calls = []
    original = pipe.oms.execute_command
    def _wrapped(*a, **k):
        calls.append("execute_command")
        return original(*a, **k)
    monkeypatch.setattr(pipe.oms, "execute_command", _wrapped)
    monkeypatch.setattr(pipe, "_spine_pre_size_post", lambda intent, context, confirm_price=None: (__import__("sigforge.contracts.policy", fromlist=["x"]).RiskVerdict(stage="PRE", passed=False, reason_codes=("m20-policy-deny",)), None, None, ["m20-policy-deny"]))
    proposal = pipe.propose(_m20_intent("m20-c"), trace_id="m20-c")
    assert proposal.risk_passed is False
    assert proposal.approval is None
    assert calls == []
    assert ex._orders == {}


def test_m20d_risk_reject_blocks_oms(tmp_path, monkeypatch):
    pipe, ex, _ = _m20_pipeline(tmp_path)
    calls = []
    original = pipe.oms.execute_command
    def _wrapped(*a, **k):
        calls.append("execute_command")
        return original(*a, **k)
    monkeypatch.setattr(pipe.oms, "execute_command", _wrapped)
    monkeypatch.setattr(pipe, "_spine_pre_size_post", lambda intent, context, confirm_price=None: (__import__("sigforge.contracts.policy", fromlist=["x"]).RiskVerdict(stage="PRE", passed=True, reason_codes=()), None, __import__("sigforge.contracts.policy", fromlist=["x"]).RiskVerdict(stage="POST", passed=False, reason_codes=("m20-risk-deny",)), ["m20-risk-deny"]))
    proposal = pipe.propose(_m20_intent("m20-d"), trace_id="m20-d")
    assert proposal.risk_passed is False
    assert proposal.approval is None
    assert calls == []
    assert ex._orders == {}


def test_m20e_hitl_reject_denies_admission(tmp_path):
    pipe, ex, _ = _m20_pipeline(tmp_path)
    proposal = pipe.propose(_m20_intent("m20-e"), trace_id="m20-e")
    assert proposal.approval is not None
    pipe.reject(proposal.approval.approval_id, reason="m20 hitl deny", trace_id="m20-e")
    assert ex._orders == {}
    assert pipe.list_pending() == []


def test_m20f_no_direct_oms_bypass():
    import pathlib
    root = pathlib.Path("src/sigforge")
    allowed = {
        "src/sigforge/application/canonical_submission.py",
        "src/sigforge/application/strategy_engine/exit_controller.py",
        "src/sigforge/layer7_evolution/alpha/decision_approval.py",
        "src/sigforge/layer7_evolution/alpha/decision_gateway.py",
    }
    hits = []
    for p in sorted(root.rglob("*.py")):
        try:
            t = p.read_text(encoding="utf-8")
        except Exception:
            continue
        s = p.as_posix()
        if "layer5_execution" in s or "live_preflight" in s:
            continue
        if "TradeIntent" in t and ("oms.execute" in t.lower() or "OrderManagementSystem" in t):
            hits.append(s)
    assert set(hits) <= allowed, hits
    sub = pathlib.Path("src/sigforge/application/canonical_submission.py").read_text(encoding="utf-8")
    assert "gate.validate" in sub
    assert "ledger.reserve" in sub
    assert "authority.propose" in sub
    assert "authority.confirm_and_execute" in sub
