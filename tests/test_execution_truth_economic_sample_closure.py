"""M09 closure: ExecutionTruth plane -> EconomicSample -> Evaluation boundary (characterization only)."""
from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.economic_evaluation_boundary import (
    BoundaryReason,
    EvaluationReferenceStatus,
    evaluate_economic_evaluation_boundary,
)
from sigforge.application.economic_lifecycle import (
    SampleBinding,
    build_sample_from_fills,
    parse_execution_fill,
)
from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.execution_model_registry import ExecutionModelRef
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.lifecycle_identity import LifecycleIdentity
from sigforge.layer5_execution.pipeline import ExecutionPipeline

H1 = "a" * 64
H2 = "b" * 64
H3 = "c" * 64
BINDING = SampleBinding(
    research_unit_ref="RG-M09-CLOSURE",
    lock_sha256=H1,
    dataset_identity_fingerprint=H2,
    hypothesis_identity_fingerprint=H3,
)
COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))


def _row(fill_id, *, side="buy", amount="2", price="100", ts="2026-01-01T00:00:00Z", fee="0.1", symbol="SOLUSDT", **extra):
    row = {"fill_id": fill_id, "symbol": symbol, "side": side, "amount": amount, "price": price, "filled_at": ts, "fee_usdt": fee}
    row.update(extra)
    return row


def _fill(fill_id, **kw):
    return parse_execution_fill(_row(fill_id, **kw))


def _complete_sample():
    entry = [_fill("m09-e1"), _fill("m09-e2", price="102")]
    exit_ = [_fill("m09-x1", side="sell", amount="4", price="110")]
    return build_sample_from_fills(entry_fills=entry, exit_fills=exit_, binding=BINDING, **COST)


def test_m09_a_ack_without_fill_never_becomes_sample():
    """A: ACK (no fill economics) stays acceptance-only; zero fills cannot build a sample."""
    ack = OrderResult(success=True, message="queued for freqtrade (adapter accept, not filled)")
    assert ack.fill_price is None and ack.amount is None
    assert ExecutionPipeline._is_adapter_acceptance_only(ack) is True
    with pytest.raises(ValueError):
        build_sample_from_fills(entry_fills=[], binding=BINDING, **COST)
    out = evaluate_economic_evaluation_boundary(ack)
    assert out.status is EvaluationReferenceStatus.DENIED
    assert out.reason is BoundaryReason.NOT_AN_ECONOMIC_SAMPLE


def test_m09_b_fill_lineage_preserved_to_sample():
    """B: trade_id passthrough + fill components/source_ref preserved into the sample."""
    stub = SimpleNamespace(fill_immutable_v0=True, oms_lifecycle_v0=True, _fill_seq_by_order={})
    via_trade = ExecutionPipeline._allocate_fill_id(stub, SimpleNamespace(intent_id="i-1"), OrderResult(success=True, trade_id="venue-trade-9"))
    assert via_trade == "venue-trade-9"
    fills = [
        parse_execution_fill(_row("m09-b1", venue_trade_id="vt-1", fee_source="EXECUTION_TRUTH")),
        parse_execution_fill(_row("m09-b2", price="102", venue_trade_id="vt-2", fee_source="EXECUTION_TRUTH")),
    ]
    assert [f.venue_trade_id for f in fills] == ["vt-1", "vt-2"]
    sample = build_sample_from_fills(entry_fills=fills, exit_fills=[_fill("m09-bx", side="sell", amount="4", price="110")], binding=BINDING, **COST)
    assert sample.entry_event.components == ("m09-b1", "m09-b2")
    assert sample.entry_event.source_ref["fill_id"] == "m09-b1"
    assert sample.state == "COMPLETE"


def test_m09_c_duplicate_fill_idempotent(tmp_path):
    """C: same fill_id twice -> single truth row, original never rewritten."""
    from sigforge.layer5_execution.exchange.fake import FakeExchange
    from sigforge.layer5_execution.oms import OrderManagementSystem
    from sigforge.layer5_execution.risk.engine import RiskEngine
    from sigforge.layer5_execution.risk.limits import RiskLimits
    from sigforge.persistence.repository import Repository
    limits = RiskLimits(max_position_pct=0.08, max_risk_per_trade_pct=0.015, max_daily_loss_pct=0.03, max_open_positions=3, approval_timeout_sec=90, price_drift_pct=0.005, max_leverage=3, liquidation_buffer_pct=0.2)
    repo = Repository(tmp_path / "m09c.db")
    oms = OrderManagementSystem(FakeExchange(balance=Decimal("300"), prices={"SOLUSDT": Decimal("100")}), RiskEngine(limits), repository=repo, fill_immutable_v0=True)
    first = oms.record_fill(fill_id="m09-dup", symbol="SOLUSDT", side="buy", amount=Decimal("2"), price=Decimal("100"), intent_type="open_long", filled_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
    second = oms.record_fill(fill_id="m09-dup", symbol="SOLUSDT", side="sell", amount=Decimal("9"), price=Decimal("999"), intent_type="close")
    assert first is True and second is False
    rows = [r for r in repo.list_fills() if r["fill_id"] == "m09-dup"]
    assert len(rows) == 1
    assert rows[0]["side"] == "buy" and Decimal(str(rows[0]["amount"])) == Decimal("2")


def test_m09_d_partial_fill_aggregates_vwap_qty_fee():
    """D: multi-fill leg -> VWAP + summed qty + summed fee, components kept."""
    entry = [_fill("m09-d1", amount="1", price="100", fee="0.05"), _fill("m09-d2", amount="3", price="200", fee="0.15")]
    sample = build_sample_from_fills(entry_fills=entry, exit_fills=[_fill("m09-d3", side="sell", amount="4", price="220", fee="0.20")], binding=BINDING, **COST)
    assert sample.state == "COMPLETE"
    assert sample.entry_event.price_vwap == Decimal("175")
    assert sample.entry_event.qty == Decimal("4")
    assert sample.entry_event.components == ("m09-d1", "m09-d2")
    assert sample.fee == Decimal("0.40")


def test_m09_e_partial_close_fail_closed():
    """E: exit qty != entry qty -> EXCLUDE, never COMPLETE."""
    sample = build_sample_from_fills(entry_fills=[_fill("m09-e1")], exit_fills=[_fill("m09-e2", side="sell", amount="1", price="110")], binding=BINDING, **COST)
    assert sample.state == "EXCLUDE"
    assert "PARTIAL_CLOSE" in sample.reason_code


def test_m09_f_unclosed_lifecycle_fail_closed():
    """F: entry without exit -> EXCLUDE, never COMPLETE."""
    sample = build_sample_from_fills(entry_fills=[_fill("m09-f1")], binding=BINDING, **COST)
    assert sample.state == "EXCLUDE"
    assert sample.exit_event is None
    out = evaluate_economic_evaluation_boundary(sample)
    assert out.status is EvaluationReferenceStatus.DENIED


def test_m09_g_missing_fee_never_zero():
    """G: fee None stays None -> FAIL, never fee=0."""
    entry = [parse_execution_fill(_row("m09-g1", fee=None))]
    exit_ = [parse_execution_fill(_row("m09-g2", side="sell", amount="2", price="110", fee=None))]
    sample = build_sample_from_fills(entry_fills=entry, exit_fills=exit_, binding=BINDING, **COST)
    assert sample.state == "FAIL"
    assert "MISSING_FEE" in sample.reason_code
    assert sample.fee is None


def test_m09_h_missing_funding_no_policy_fallback():
    """H: funding missing -> FAIL; no 17/22/0 fallback; realized funding source ABSENT."""
    from sigforge.application import economic_lifecycle as lifecycle_mod
    assert not hasattr(lifecycle_mod.RealFill("x", "S", "buy", Decimal("1"), Decimal("1"), "2026-01-01T00:00:00.000000Z"), "funding")
    entry = [_fill("m09-h1")]
    exit_ = [_fill("m09-h2", side="sell", amount="2", price="110")]
    sample = build_sample_from_fills(entry_fills=entry, exit_fills=exit_, binding=BINDING, slippage=Decimal("0.10"), funding=None)
    assert sample.state == "FAIL"
    assert "MISSING_FUNDING" in sample.reason_code
    assert "17" not in sample.reason_code and "22" not in sample.reason_code
    assert sample.fee is None  # FAIL carries no settled economics (fail-closed, never partial fee=0.2 presentation)


def test_m09_i_missing_slippage_no_model_fallback():
    """I: slippage missing -> FAIL even with venue arrival-slippage column present (never auto-derived)."""
    entry = [parse_execution_fill(_row("m09-i1", arrival_slippage_bps="5"))]
    assert entry[0].arrival_slippage_bps == Decimal("5")
    exit_ = [_fill("m09-i2", side="sell", amount="2", price="110")]
    sample = build_sample_from_fills(entry_fills=entry, exit_fills=exit_, binding=BINDING, slippage=None, funding=Decimal("0.05"))
    assert sample.state == "FAIL"
    assert "MISSING_SLIPPAGE" in sample.reason_code


def _manual_sample(provenance, *, state="COMPLETE", reason_code="", model_ref=None, include_exit=True):
    def _event(role, comps):
        return EconomicExecutionEvent(event_role=role, provenance=provenance, event_ts="2026-01-01T00:00:00.000000Z", price_vwap=Decimal("100" if role == "ENTRY" else "105"), qty=Decimal("2"), components=comps, source_ref={"fill_id": comps[0]}, execution_model_ref=model_ref)
    entry = _event("ENTRY", ("m09-j1",))
    exit_event = _event("EXIT", ("m09-j2",)) if include_exit else None
    return EconomicSample(research_unit_ref="RG-M09-J", lock_sha256=H1, dataset_identity_fingerprint=H2, hypothesis_identity_fingerprint=H3, lifecycle_identity=LifecycleIdentity(lifecycle_grouping_rule_ref="position-lifecycle-v1", symbol="SOLUSDT", side="long", entry_components=("m09-j1",), exit_components=("m09-j2",) if include_exit else ("none",)), entry_event=entry, exit_event=exit_event, entry_notional=Decimal("200"), gross_pnl=Decimal("10"), fee=Decimal("0.2"), slippage=Decimal("0.1"), funding=Decimal("0.05"), net_pnl=Decimal("9.65"), net_bps=Decimal("482.5"), state=state, reason_code=reason_code, provenance=provenance)


def test_m09_j_evaluation_boundary_real_only():
    """J: REAL COMPLETE ALLOWED; PAPER/HISTORICAL/INCOMPLETE/non-sample DENIED."""
    allowed = evaluate_economic_evaluation_boundary(_complete_sample())
    assert allowed.status is EvaluationReferenceStatus.ALLOWED
    paper = evaluate_economic_evaluation_boundary(_manual_sample("PAPER_SIMULATION"))
    assert paper.status is EvaluationReferenceStatus.DENIED
    assert paper.reason is BoundaryReason.PAPER_IS_SIMULATION
    model_ref = ExecutionModelRef(model_id="recon-v1", version="1", parameter_fingerprint=H1, implementation_fingerprint=H2)
    historical = evaluate_economic_evaluation_boundary(_manual_sample("HISTORICAL_OOS_RECONSTRUCTED", model_ref=model_ref))
    assert historical.status is EvaluationReferenceStatus.DENIED
    assert historical.reason is BoundaryReason.HISTORICAL_IS_RECONSTRUCTION
    incomplete = evaluate_economic_evaluation_boundary(_manual_sample("REAL_EXCHANGE_FILL", state="FAIL", reason_code="MISSING_FEE"))
    assert incomplete.status is EvaluationReferenceStatus.DENIED
    for fake in (None, 482.5, {"net_bps": "482.5"}):
        denied = evaluate_economic_evaluation_boundary(fake)
        assert denied.status is EvaluationReferenceStatus.DENIED
        assert denied.reason is BoundaryReason.NOT_AN_ECONOMIC_SAMPLE


def test_m09_k_research_boundary_no_reverse_construction():
    """K: research numbers/objects are never economic facts; boundary module has no Research imports."""
    for fake in (482.5, "482.5"):
        out = evaluate_economic_evaluation_boundary(fake)
        assert out.reason is BoundaryReason.NOT_AN_ECONOMIC_SAMPLE
    src = (Path(__file__).resolve().parents[1] / "src/sigforge/application/economic_evaluation_boundary.py").read_text(encoding="utf-8")
    assert "ResearchQualified" not in src and "ResearchEvidence" not in src


def test_m09_l_policy_numbers_never_realized():
    """L: 17/22 bps never appear in fill/sample/boundary semantics."""
    for name in ("economic_lifecycle.py", "economic_sample.py", "economic_evaluation_boundary.py"):
        text = (Path(__file__).resolve().parents[1] / f"src/sigforge/application/{name}").read_text(encoding="utf-8") if name != "economic_sample.py" else (Path(__file__).resolve().parents[1] / "src/sigforge/contracts/economic_sample.py").read_text(encoding="utf-8")
        assert "17 bps" not in text and "22 bps" not in text
