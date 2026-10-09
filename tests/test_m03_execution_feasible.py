"""M03 ExecutionFeasible - U1 canonical contract (RED first)."""
from __future__ import annotations


def _base(**over):
    from sigforge.contracts.execution_feasible import ExecutionFeasible
    kw = dict(
        execution_feasibility_id="binance-btcusdt-long-base",
        execution_feasibility_version="feasibility-v1",
        venue="BINANCE",
        symbol="BTC/USDT",
        market_type="futures",
        side="long",
        order_type="market",
        size_ref="size-ref-1",
        price_context="mid",
        liquidity_state="PASS",
        venue_state="PASS",
        latency_state="PASS",
        market_condition_state="PASS",
        cost_readiness_ref="",
        scenario_id="base",
        validation_scope="window",
        provenance="MEASURED",
        policy_ref="",
        policy_version="",
        hurdle_refs=(),
        evidence_refs=("rq-fp", "eq-fp"),
    )
    kw.update(over)
    return ExecutionFeasible.derive(**kw)


def test_execution_feasible_construct_and_pass() -> None:
    feas = _base()
    assert feas.verdict == "PASS"
    assert len(feas.execution_feasibility_fingerprint) == 64


def test_execution_feasible_fingerprint_deterministic() -> None:
    assert _base().execution_feasibility_fingerprint == _base().execution_feasibility_fingerprint


def test_execution_feasible_fingerprint_moves_with_covered_field() -> None:
    assert _base().execution_feasibility_fingerprint != _base(venue_state="FAIL").execution_feasibility_fingerprint


def test_execution_feasible_verdict_not_in_fingerprint() -> None:
    payload = _base().canonical_payload()
    assert "verdict" not in payload


def test_execution_feasible_unknown_stays_unknown() -> None:
    feas = _base(liquidity_state="UNKNOWN")
    assert feas.verdict == "UNKNOWN"


def test_execution_feasible_unknown_never_coerced_to_fail() -> None:
    feas = _base(liquidity_state="UNKNOWN")
    assert feas.verdict != "FAIL"
    assert "FAIL" not in feas.reason_codes


def test_execution_feasible_missing_evidence_is_insufficient() -> None:
    feas = _base(evidence_refs=())
    assert feas.verdict == "INSUFFICIENT"


def test_execution_feasible_fail_requires_actual_fail() -> None:
    feas = _base(venue_state="FAIL")
    assert feas.verdict == "FAIL"


def test_execution_feasible_pass_requires_all_pass() -> None:
    feas = _base(latency_state="UNKNOWN")
    assert feas.verdict != "PASS"


def test_execution_feasible_realized_never_pretrade_truth() -> None:
    import pytest
    with pytest.raises(Exception, match="REALIZED"):
        _base(provenance="REALIZED")


def test_execution_feasible_no_forbidden_imports() -> None:
    import pathlib
    text = pathlib.Path("src/sigforge/contracts/execution_feasible.py").read_text(encoding="utf-8")
    for banned in ("layer5_execution", "Binance", "binance", "TradeIntent", "CertificationDecision"):
        assert banned not in text



def test_m03u2_feasibility_projects_to_candidate_flags() -> None:
    """U2 RED: ExecutionFeasible projects to liquidity/venue flags (compat only)."""
    from sigforge.application.execution_feasibility_adapter import feasibility_to_candidate_flags
    flags = feasibility_to_candidate_flags(_base())
    assert flags == {"liquidity_available": True, "venue_feasible": True}
    blocked = feasibility_to_candidate_flags(_base(liquidity_state="UNKNOWN"))
    assert blocked == {"liquidity_available": False, "venue_feasible": True}


def test_m03u3_projection_preserves_four_states_and_direction() -> None:
    """U3: canonical layer keeps 4 states; only boolean projection blocks."""
    from sigforge.application.execution_feasibility_adapter import feasibility_to_candidate_flags
    cases = [("PASS", True), ("FAIL", False), ("UNKNOWN", False), ("INSUFFICIENT", False)]
    for verdict, _ in cases:
        feas = _base() if verdict == "PASS" else (_base(evidence_refs=()) if verdict == "INSUFFICIENT" else _base(liquidity_state=verdict))
        assert feas.verdict == verdict
    import pathlib as _pl
    adapter = _pl.Path("src/sigforge/application/execution_feasibility_adapter.py").read_text(encoding="utf-8")
    assert "FirstOrderCandidate" not in adapter
    assert "risk_approved" not in adapter and "safety_approved" not in adapter and "hitl_ready" not in adapter

def _m16_ef(**over):
    from sigforge.application.execution_feasibility_adapter import produce_execution_feasible
    kw = dict(venue="BINANCE", symbol="BTC/USDT", side="long", order_type="market", size_ref="size-1", price_context="mid", liquidity_state="PASS", venue_state="PASS", latency_state="PASS", market_condition_state="PASS", scenario_id="base", validation_scope="window", provenance="CONSERVATIVE", evidence_refs=("rq-fp", "eq-fp"))
    kw.update(over)
    return produce_execution_feasible(**kw)


def test_m16a_valid_ef_pass():
    ef = _m16_ef()
    assert ef.verdict == "PASS"
    assert ef.provenance == "CONSERVATIVE"


def test_m16b_missing_input_unknown():
    ef = _m16_ef(liquidity_state=None)
    assert ef.verdict == "UNKNOWN"
    assert ef.verdict != "PASS"


def test_m16c_invalid_input_fail_closed():
    import pytest
    ef = _m16_ef(liquidity_state="BOGUS")
    assert ef.verdict == "UNKNOWN"
    with pytest.raises(Exception):
        _m16_ef(provenance="REALIZED")


def test_m16d_realized_source_rejected():
    import pytest
    with pytest.raises(ValueError, match="EF_FORBIDDEN_SOURCE"):
        _m16_ef(source_kind="EXECUTION_TRUTH")
    with pytest.raises(ValueError, match="EF_FORBIDDEN_SOURCE"):
        _m16_ef(source_kind="ECONOMIC_SAMPLE")


def test_m16e_provenance_preserved():
    for prov in ("MEASURED", "MODELED", "CONSERVATIVE", "UNKNOWN"):
        assert _m16_ef(provenance=prov).provenance == prov


def test_m16f_eligibility_integration():
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    from sigforge.contracts.qualification_result import QualificationResult
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    from sigforge.contracts.economic_model import EconomicModel
    from decimal import Decimal
    q = QualificationResult(research_unit_ref="u", research_unit_identity_sha256="1"*64, research_unit_lock_sha256="2"*64, hypothesis_ref="h", evaluation_contract_ref="c", claim_verdict_fingerprint="3"*64, claim_status="CLAIMED", criterion_results={"oos": "PASS", "robustness": "PASS", "replication": "PASS", "multiplicity": "PASS"}, qualification_status="QUALIFIED", evidence_refs={}, producer_identity="t")
    m = EconomicModel(economic_model_id="tca-conservative-v1", economic_model_version="v1", venue="BINANCE", symbol="BTC/USDT", fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    eq = derive_economic_qualified(model=m, gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    good = evaluate_candidate_eligibility(research_qualified=adapt_qualification_result(q), economic_qualified=eq, execution_feasible=_m16_ef())
    assert good.eligible is True
    bad = evaluate_candidate_eligibility(research_qualified=adapt_qualification_result(q), economic_qualified=eq, execution_feasible=_m16_ef(liquidity_state=None))
    assert bad.eligible is False

def _m28_real_ef(**over):
    kw = dict(venue="BINANCE", symbol="SOL/USDT", market_type="futures", side="long", order_type="market", size_ref="real-validation-sol-1h", price_context="binance-futures-solusdt-1h", liquidity_state="UNKNOWN", venue_state="PASS", latency_state="UNKNOWN", market_condition_state="UNKNOWN", scenario_id="real-validation-sol-1h-v1", validation_scope="research-oos", provenance="CONSERVATIVE", policy_ref="PRODUCTION_MIN_EDGE_BPS", policy_version="v1", evidence_refs=("f85c12c7be229f9833bf2bc73bb4d6b4a9a24e5d2ef5632fdc0c4ceb33dffb14",), execution_feasibility_id="real-validation-sol-1h-ef-v1")
    kw.update(over)
    from sigforge.application.execution_feasibility_adapter import produce_execution_feasible
    return produce_execution_feasible(**kw)


def test_m28a_no_short_circuit_from_rq_eq_fail():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    from sigforge.application.economic_truth_production import qualify_evidence
    from sigforge.contracts.economic_scenario import conservative_scenario
    from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
    ev = AlphaEvidence(alpha_ref="a", hypothesis_id="H03", edge_bps=-34.245, gross_edge_bps=-17.245, tca_bps=17.0, net_edge_bps=-34.245, ci_low=-57.867, ci_high=-10.623, gross_ci_low_bps=-40.867, gross_ci_high_bps=6.377, sample_count=68, certified=False, derivation="d", provenance={}, evidence_fingerprints={"validation_trace_id": "trace-m28"}, validated_at="2026-01-01T00:00:00+00:00")
    assert qualify_research_evidence(ev).verdict == "FAIL"
    eq = qualify_evidence(evidence=ev, scenario=conservative_scenario(), evidence_ref="trace-m28")
    assert eq is not None and eq.verdict == "FAIL"
    ef = _m28_real_ef()
    assert ef.verdict == "UNKNOWN"
    assert "ResearchQualified" not in ef.reason_codes and "EconomicQualified" not in ef.reason_codes


def test_m28b_missing_liquidity_unknown():
    ef = _m28_real_ef(liquidity_state=None)
    assert ef.verdict == "UNKNOWN"


def test_m28c_identity_bound():
    ef = _m28_real_ef()
    assert ef.symbol == "SOL/USDT"
    assert "f85c12c7be229f9833bf2bc73bb4d6b4a9a24e5d2ef5632fdc0c4ceb33dffb14" in ef.evidence_refs
    assert len(ef.execution_feasibility_fingerprint) == 64


def test_m28d_no_realized_source():
    import pytest
    with pytest.raises(ValueError, match="EF_FORBIDDEN_SOURCE"):
        _m28_real_ef(source_kind="EXECUTION_TRUTH")
    with pytest.raises(ValueError, match="EF_FORBIDDEN_SOURCE"):
        _m28_real_ef(source_kind="ECONOMIC_SAMPLE")


def test_m28e_no_downstream_mutation():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
    ev = AlphaEvidence(alpha_ref="a", hypothesis_id="H03", edge_bps=-34.245, gross_edge_bps=-17.245, tca_bps=17.0, net_edge_bps=-34.245, ci_low=-57.867, ci_high=-10.623, gross_ci_low_bps=-40.867, gross_ci_high_bps=6.377, sample_count=68, certified=False, derivation="d", provenance={}, evidence_fingerprints={"validation_trace_id": "trace-m28"}, validated_at="2026-01-01T00:00:00+00:00")
    snap = (ev.gross_edge_bps, ev.sample_count)
    ef = _m28_real_ef()
    assert ef.verdict == "UNKNOWN"
    assert (ev.gross_edge_bps, ev.sample_count) == snap
    assert qualify_research_evidence(ev).verdict == "FAIL"
