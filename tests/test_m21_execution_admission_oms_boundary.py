"""M21: Execution Admission -> OMS boundary (closure, non-live, fake seam only)."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

FIXED_NOW = datetime(2026, 9, 26, 12, 0, tzinfo=timezone.utc)


def _intent(authorization_id="auth-m21"):
    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
    from sigforge.contracts.intent_source import IntentSource
    from sigforge.contracts.provenance import DecisionProvenance
    intent = TradeIntent(intent_id="pending", symbol="BTC/USDT", intent_type=IntentType.OPEN_LONG, intent_source=IntentSource.STRATEGY_DECISION, correlation_id="m21", confidence=0.8, entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02"), notional_usdt=Decimal("10")), exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")), valid_until=FIXED_NOW + timedelta(hours=1), agent_votes={}, dissent=[], thesis_summary="m21", authorization_id=authorization_id, decision_provenance=DecisionProvenance(version="2", strategy_decision_id="a"*64, strategy_decision_fingerprint="c"*64, authority_id="authority-m21", candidate_id="candidate-m21", certification_decision_ref="cert-m21", certification_decision_fingerprint="d"*64, strategy_identity="identity-m21", strategy_version="v1"))
    return intent.model_copy(update={"intent_id": intent.computed_intent_id})


def _seam(*, fail=None):
    calls = {"oms": []}
    class _Gate:
        def validate(self, intent):
            if fail == "gate":
                raise RuntimeError("m21 gate denied")
    class _Ledger:
        def reserve(self, **kw):
            if fail == "ledger":
                raise RuntimeError("m21 attempt exhausted")
            return SimpleNamespace(attempt_id="attempt-m21", attempt_ordinal=1)
        def mark(self, *a, **k):
            calls.setdefault("marks", []).append((a, k))
    class _Authority:
        def propose(self, intent):
            if fail == "propose":
                raise RuntimeError("m21 propose denied")
            return SimpleNamespace(approval=SimpleNamespace(approval_id="approval-m21"))
        def confirm_and_execute(self, approval_id):
            calls["oms"].append(approval_id)
            if fail == "expired":
                return SimpleNamespace(success=False, message="expired", exchange_order_id="")
            return SimpleNamespace(success=True, message="fake-accepted", exchange_order_id="fake-m21")
    return SimpleNamespace(gate=_Gate(), ledger=_Ledger(), authority=_Authority(), calls=calls)


def test_m21a_valid_admission_reaches_oms_boundary(tmp_path):
    from sigforge.application.canonical_submission import submit_canonical_intent
    seam = _seam()
    out = submit_canonical_intent(intent=_intent(), gate=seam.gate, authority=seam.authority, ledger=seam.ledger, attempt_cap=1, now=FIXED_NOW)
    assert out.order_ok is True
    assert seam.calls["oms"] == ["approval-m21"]


def test_m21b_missing_admission_rejected():
    from sigforge.application.canonical_submission import CanonicalSubmissionError, submit_canonical_intent
    import pytest
    seam = _seam()
    with pytest.raises(CanonicalSubmissionError, match="SUBMISSION_SEAM_INCOMPLETE"):
        submit_canonical_intent(intent=_intent(), gate=None, authority=seam.authority, ledger=seam.ledger, attempt_cap=1, now=FIXED_NOW)


def test_m21c_denied_admission_rejected():
    from sigforge.application.canonical_submission import CanonicalSubmissionError, submit_canonical_intent
    import pytest
    seam = _seam(fail="gate")
    with pytest.raises(CanonicalSubmissionError, match="SUBMISSION_GATE_REJECTED"):
        submit_canonical_intent(intent=_intent(), gate=seam.gate, authority=seam.authority, ledger=seam.ledger, attempt_cap=1, now=FIXED_NOW)
    assert seam.calls["oms"] == []


def test_m21d_stale_attempt_rejected():
    from sigforge.application.canonical_submission import CanonicalSubmissionError, submit_canonical_intent
    import pytest
    seam = _seam(fail="ledger")
    with pytest.raises(CanonicalSubmissionError, match="SUBMISSION_ATTEMPT_UNAVAILABLE"):
        submit_canonical_intent(intent=_intent(), gate=seam.gate, authority=seam.authority, ledger=seam.ledger, attempt_cap=1, now=FIXED_NOW)
    assert seam.calls["oms"] == []


def test_m21e_identity_mismatch_rejected():
    from sigforge.application.production_canonical_gate import ProductionCanonicalGateError, ProductionCanonicalTradeIntentGate
    import pytest
    bad = _intent().model_copy(update={"symbol": "ETH/USDT"})
    bad = bad.model_copy(update={"intent_id": bad.computed_intent_id})
    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(SimpleNamespace(resolve=lambda i: SimpleNamespace(ok=False))).validate(bad)
    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(SimpleNamespace(resolve=lambda i: SimpleNamespace(ok=True))).validate(_intent(authorization_id=""))


def test_m21f_no_direct_oms_bypass():
    import pathlib
    root = pathlib.Path("src/sigforge")
    allowed = {"src/sigforge/application/canonical_submission.py", "src/sigforge/application/strategy_engine/exit_controller.py", "src/sigforge/layer7_evolution/alpha/decision_approval.py", "src/sigforge/layer7_evolution/alpha/decision_gateway.py"}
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
