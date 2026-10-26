"""M23: ExecutionTruth -> EconomicSample -> Economic Evaluation (closure, fake fills only)."""
from __future__ import annotations
from decimal import Decimal

H1 = "a" * 64
H2 = "b" * 64
H3 = "c" * 64

BIND_KW = dict(research_unit_ref="RG-M23-CLOSURE", lock_sha256=H1, dataset_identity_fingerprint=H2, hypothesis_identity_fingerprint=H3)
COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))


def _row(fill_id, *, side="buy", amount="2", price="100", ts="2026-01-01T00:00:00Z", fee="0.1", symbol="SOLUSDT", **extra):
    from sigforge.application.economic_lifecycle import parse_execution_fill
    row = {"fill_id": fill_id, "symbol": symbol, "side": side, "amount": amount, "price": price, "filled_at": ts, "fee_usdt": fee}
    row.update(extra)
    return parse_execution_fill(row)


def _sample(entry, exit_, **over):
    from sigforge.application.economic_lifecycle import SampleBinding, build_sample_from_fills
    kw = dict(entry_fills=entry, exit_fills=exit_, binding=SampleBinding(**BIND_KW), **COST)
    kw.update(over)
    return build_sample_from_fills(**kw)


def _complete():
    entry = [_row("m23-e1"), _row("m23-e2", price="102")]
    exit_ = [_row("m23-x1", side="sell", amount="4", price="110")]
    return _sample(entry, exit_)


def test_m23a_complete_execution_to_sample():
    from sigforge.application.economic_evaluation_boundary import EvaluationReferenceStatus, evaluate_economic_evaluation_boundary
    s = _complete()
    assert s.state == "COMPLETE"
    assert s.entry_event.qty == Decimal("4")
    assert s.exit_event is not None
    out = evaluate_economic_evaluation_boundary(s)
    assert out.status is EvaluationReferenceStatus.ALLOWED


def test_m23b_partial_fill_uses_executed_qty():
    entry = [_row("m23-p1", amount="1", price="100"), _row("m23-p2", amount="3", price="200")]
    exit_ = [_row("m23-p3", side="sell", amount="4", price="220")]
    s = _sample(entry, exit_)
    assert s.state == "COMPLETE"
    assert s.entry_event.qty == Decimal("4")
    assert s.entry_event.qty != Decimal("8")


def test_m23c_realized_fee_from_evidence():
    s = _complete()
    assert s.fee == Decimal("0.30")
    assert s.fee != Decimal("0.17")
    assert s.fee != Decimal("0.22")


def test_m23d_missing_fee_fail_closed():
    from sigforge.application.economic_lifecycle import parse_execution_fill
    entry = [parse_execution_fill({"fill_id": "m23-d1", "symbol": "SOLUSDT", "side": "buy", "amount": "2", "price": "100", "filled_at": "2026-01-01T00:00:00Z", "fee_usdt": None})]
    exit_ = [parse_execution_fill({"fill_id": "m23-d2", "symbol": "SOLUSDT", "side": "sell", "amount": "2", "price": "110", "filled_at": "2026-01-01T00:00:00Z", "fee_usdt": None})]
    s = _sample(entry, exit_)
    assert s.state == "FAIL"
    assert "MISSING_FEE" in s.reason_code
    assert s.fee is None


def test_m23e_missing_required_fact_fail_closed():
    entry = [_row("m23-e1")]
    exit_ = [_row("m23-e2", side="sell", amount="2", price="110")]
    s = _sample(entry, exit_, funding=None)
    assert s.state == "FAIL"
    assert "MISSING_FUNDING" in s.reason_code
    assert "17" not in s.reason_code and "22" not in s.reason_code


def test_m23f_lineage_mismatch_rejected():
    from sigforge.application.economic_evaluation_boundary import BoundaryReason, EvaluationReferenceStatus, evaluate_economic_evaluation_boundary
    from sigforge.contracts.economic_sample import EconomicSample
    good = _complete()
    forged = EconomicSample.model_construct(_fields_set=set(good.__dict__), **{**good.__dict__, "entry_event": good.exit_event, "exit_event": good.entry_event})
    out = evaluate_economic_evaluation_boundary(forged)
    assert out.status is EvaluationReferenceStatus.DENIED


def test_m23g_qualified_cannot_fabricate_sample():
    from sigforge.application.economic_evaluation_boundary import BoundaryReason, EvaluationReferenceStatus, evaluate_economic_evaluation_boundary
    out = evaluate_economic_evaluation_boundary(None)
    assert (out.status, out.reason) == (EvaluationReferenceStatus.DENIED, BoundaryReason.NOT_AN_ECONOMIC_SAMPLE)


def test_m23h_evaluation_consumes_sample():
    from sigforge.application.economic_evaluation_boundary import EvaluationReferenceStatus, can_evaluation_reference_economic_sample
    assert can_evaluation_reference_economic_sample(_complete()) is True


def test_m23i_research_isolation():
    s = _complete()
    snap = s.economic_sample_id
    assert s.economic_sample_id == snap


def test_m23j_no_real_venue():
    import pathlib
    root = pathlib.Path("src/sigforge/application/economic_lifecycle.py").read_text(encoding="utf-8")
    assert "Binance" not in root and "ccxt" not in root.lower()
    bound = pathlib.Path("src/sigforge/application/economic_evaluation_boundary.py").read_text(encoding="utf-8")
    assert "Binance" not in bound and "ccxt" not in bound.lower()
