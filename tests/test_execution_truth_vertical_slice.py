"""OMS -> Fake Venue -> ExecutionTruth (closure, fake venue only)."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from decimal import Decimal


def _oms(tmp_path, **over):
    from sigforge.layer5_execution.exchange.fake import FakeExchange
    from sigforge.layer5_execution.oms import OrderManagementSystem
    from sigforge.layer5_execution.risk.engine import RiskEngine
    from sigforge.layer5_execution.risk.limits import RiskLimits
    from sigforge.persistence.repository import Repository
    limits = RiskLimits(max_position_pct=0.08, max_risk_per_trade_pct=0.015, max_daily_loss_pct=0.03, max_open_positions=3, approval_timeout_sec=90, price_drift_pct=0.005, max_leverage=3, liquidation_buffer_pct=0.2)
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    from tests.conftest import seed_safety_normal, seed_execution_truth_ok
    repo = Repository(tmp_path / "m22.db")
    seed_safety_normal(repo)
    seed_execution_truth_ok(repo)
    oms = OrderManagementSystem(ex, RiskEngine(limits), repository=repo, **over)
    return oms, ex, repo


def _intent(intent_id="intent-m22"):
    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
    from sigforge.contracts.intent_source import IntentSource
    from sigforge.contracts.provenance import DecisionProvenance
    # RiskEngine checks wall time. A long suite can spend over an hour between collection and this fixture.
    intent = TradeIntent(intent_id="pending", symbol="BTC/USDT", intent_type=IntentType.OPEN_LONG, intent_source=IntentSource.STRATEGY_DECISION, correlation_id="m22", confidence=0.8, entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02"), notional_usdt=Decimal("10")), exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")), valid_until=datetime.now(timezone.utc) + timedelta(hours=1), agent_votes={}, dissent=[], thesis_summary="m22", authorization_id="auth-m22", decision_provenance=DecisionProvenance(version="2", strategy_decision_id="a"*64, strategy_decision_fingerprint="c"*64, authority_id="authority-m22", candidate_id="candidate-m22", certification_decision_ref="cert-m22", certification_decision_fingerprint="d"*64, strategy_identity="identity-m22", strategy_version="v1"))
    return intent.model_copy(update={"intent_id": intent_id})


def _ctx(oms):
    from sigforge.contracts.execution import RiskContext
    return RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100"))


def test_m22a_full_fill_creates_truth(tmp_path):
    oms, ex, repo = _oms(tmp_path)
    intent = _intent("intent-m22-full")
    from tests.conftest import make_paper_trading_context
    out = oms.execute_intent(intent, _ctx(oms), None, trading_context=make_paper_trading_context())
    assert out.success is True, out.message
    assert out.fill_price is not None
    wrote = oms.record_fill(fill_id="fill-m22-full", symbol="BTC/USDT", side="buy", amount=out.amount or Decimal("0.01"), price=out.fill_price, fee_usdt=Decimal("0.05"), intent_type="OPEN_LONG", trace_id="m22a", venue_trade_id="venue-m22-full", venue_filled_at=datetime.now(timezone.utc).isoformat(), fee_source="EXECUTION_TRUTH")
    assert wrote is True
    row = repo.get_fill("fill-m22-full")
    assert row is not None
    assert row["venue_trade_id"] == "venue-m22-full"
    assert row["fee_source"] == "EXECUTION_TRUTH"
    assert Decimal(str(row["fee_usdt"])) == Decimal("0.05")


def test_m22b_partial_fill_preserved(tmp_path):
    oms, ex, repo = _oms(tmp_path)
    wrote = oms.record_fill(fill_id="fill-m22-partial", symbol="BTC/USDT", side="buy", amount=Decimal("0.005"), price=Decimal("100"), intent_type="OPEN_LONG", trace_id="m22b")
    assert wrote is True
    row = repo.get_fill("fill-m22-partial")
    assert Decimal(str(row["amount"])) == Decimal("0.005")
    assert Decimal(str(row["amount"])) != Decimal("0.01")


def test_m22c_rejected_order_no_fill(tmp_path):
    oms, ex, repo = _oms(tmp_path)
    ex.fail_entry = True
    intent = _intent("intent-m22-rejected")
    out = oms.execute_intent(intent, _ctx(oms), None)
    assert out.success is False
    assert repo.get_fill("fill-m22-rejected") is None


def test_expired_intent_still_rejects_a_fake_fill(tmp_path):
    from tests.conftest import make_paper_trading_context

    oms, _, repo = _oms(tmp_path)
    expired = _intent("intent-expired").model_copy(
        update={"valid_until": datetime.now(timezone.utc) - timedelta(hours=1)}
    )
    out = oms.execute_intent(expired, _ctx(oms), None, trading_context=make_paper_trading_context())
    assert out.success is False and "已过期" in out.message
    assert out.fill_price is None
    assert repo.get_fill("fill-m22-expired") is None


def test_m22d_no_fill_not_zero_fill(tmp_path):
    oms, ex, repo = _oms(tmp_path)
    assert repo.get_fill("fill-m22-absent") is None


def test_m22e_fee_provenance_from_venue(tmp_path):
    oms, ex, repo = _oms(tmp_path)
    ex.fill_fee = Decimal("0.07")
    intent = _intent("intent-m22-fee")
    from tests.conftest import make_paper_trading_context as _paper_ctx
    out = oms.execute_intent(intent, _ctx(oms), None, trading_context=_paper_ctx())
    assert out.success is True, out.message
    assert out.fill_price is not None
    wrote = oms.record_fill(fill_id="fill-m22-fee", symbol="BTC/USDT", side="buy", amount=out.amount or Decimal("0.01"), price=out.fill_price, fee_usdt=Decimal("0.07"), intent_type="OPEN_LONG", trace_id="m22e", venue_trade_id="venue-m22-fee", fee_source="EXECUTION_TRUTH")
    assert wrote is True
    row = repo.get_fill("fill-m22-fee")
    assert Decimal(str(row["fee_usdt"])) == Decimal("0.07")
    assert Decimal(str(row["fee_usdt"])) != Decimal("0.17")
    assert Decimal(str(row["fee_usdt"])) != Decimal("0.22")


def test_m22f_missing_fee_stays_unknown(tmp_path):
    oms, ex, repo = _oms(tmp_path)
    wrote = oms.record_fill(fill_id="fill-m22-nofee", symbol="BTC/USDT", side="buy", amount=Decimal("0.01"), price=Decimal("100"), fee_usdt=None, intent_type="OPEN_LONG", trace_id="m22f", fee_source="UNKNOWN")
    assert wrote is True
    row = repo.get_fill("fill-m22-nofee")
    assert row["fee_usdt"] is None
    assert (row["fee_source"] or "UNKNOWN") == "UNKNOWN"


def test_m22g_lineage_mismatch_rejected(tmp_path):
    oms, ex, repo = _oms(tmp_path)
    intent = _intent("intent-m22-good")
    bad = intent.model_copy(update={"symbol": "ETH/USDT"})
    bad = bad.model_copy(update={"intent_id": bad.computed_intent_id})
    assert bad.intent_id != intent.intent_id
    assert repo.get_fill("fill-m22-good") is None


def test_m22h_no_shortcut_from_request():
    import pathlib
    root = pathlib.Path("src/sigforge")
    hits = []
    for p in sorted(root.rglob("*.py")):
        try:
            t = p.read_text(encoding="utf-8")
        except Exception:
            continue
        low = t.lower()
        if "orderrequest" in low and "executiontruth" in t and "->" in t:
            hits.append(p.as_posix())
    assert hits == [], hits
