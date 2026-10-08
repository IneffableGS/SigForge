"""M11 Candidate Eligibility Closure - RQ adapter + triple-AND projection (RED first)."""
from __future__ import annotations

from decimal import Decimal


def _qualification(status: str, claim: str = "CLAIMED"):
    from sigforge.contracts.qualification_result import QualificationResult
    return QualificationResult(
        research_unit_ref="unit-1",
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="2" * 64,
        hypothesis_ref="hyp-1",
        evaluation_contract_ref="contract-1",
        claim_verdict_fingerprint="3" * 64,
        claim_status=claim,
        criterion_results={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
        qualification_status=status,
        evidence_refs={},
        producer_identity="test",
    )


def _model(**over):
    from sigforge.contracts.economic_model import EconomicModel
    kw = dict(
        economic_model_id="tca-conservative-v1",
        economic_model_version="v1",
        venue="BINANCE",
        symbol="BTC/USDT",
        fee_bps=Decimal("5"),
        spread_bps=Decimal("2"),
        slippage_bps=Decimal("2"),
        impact_bps=Decimal("1"),
        funding_bps=Decimal("6.85"),
        precision_bps=Decimal("0.15"),
    )
    kw.update(over)
    return EconomicModel(**kw)


def _eq(verdict: str):
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    full = _model()
    if verdict == "PASS":
        return derive_economic_qualified(
            model=full, gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"),
            gross_ci_high_bps=Decimal("55"), evidence_ref="ev", hurdle_bps=Decimal("22"),
        )
    if verdict == "FAIL":
        return derive_economic_qualified(
            model=full, gross_edge_bps=Decimal("20"), gross_ci_low_bps=Decimal("18"),
            gross_ci_high_bps=Decimal("22"), evidence_ref="ev", hurdle_bps=Decimal("22"),
        )
    if verdict == "UNKNOWN":
        return derive_economic_qualified(
            model=_model(fee_bps=None), gross_edge_bps=Decimal("50"),
            gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"),
            evidence_ref="ev", hurdle_bps=Decimal("22"),
        )
    return derive_economic_qualified(
        model=full, gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"),
        gross_ci_high_bps=Decimal("55"), evidence_ref="", hurdle_bps=Decimal("22"),
    )


def _ef(verdict: str):
    from sigforge.contracts.execution_feasible import ExecutionFeasible
    base = dict(
        execution_feasibility_id="binance-btcusdt-long-base",
        execution_feasibility_version="feasibility-v1",
        venue="BINANCE",
        symbol="BTC/USDT",
        scenario_id="base",
        validation_scope="window",
        provenance="MEASURED",
    )
    if verdict == "PASS":
        return ExecutionFeasible.derive(
            **base, liquidity_state="PASS", venue_state="PASS",
            latency_state="PASS", market_condition_state="PASS",
            evidence_refs=("rq-fp", "eq-fp"),
        )
    if verdict == "FAIL":
        return ExecutionFeasible.derive(
            **base, liquidity_state="FAIL", venue_state="PASS",
            latency_state="PASS", market_condition_state="PASS",
            evidence_refs=("rq-fp", "eq-fp"),
        )
    if verdict == "UNKNOWN":
        return ExecutionFeasible.derive(
            **base, liquidity_state="UNKNOWN", venue_state="PASS",
            latency_state="PASS", market_condition_state="PASS",
            evidence_refs=("rq-fp", "eq-fp"),
        )
    return ExecutionFeasible.derive(**base, evidence_refs=())


def _rq(status: str):
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    claim = "INSUFFICIENT" if status == "INSUFFICIENT" else "CLAIMED"
    return adapt_qualification_result(_qualification(status, claim))


def test_m11a_research_mapping_four_states() -> None:
    assert _rq("QUALIFIED").verdict == "PASS"
    assert _rq("NOT_QUALIFIED").verdict == "FAIL"
    assert _rq("INSUFFICIENT").verdict == "INSUFFICIENT"
    assert _rq("NOT_RUN").verdict == "UNKNOWN"


def test_m11a_unknown_inputs_stay_unknown() -> None:
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    assert adapt_qualification_result(None).verdict == "UNKNOWN"
    tampered = adapt_qualification_result(type("X", (), {"qualification_status": "BOGUS"})())
    assert tampered.verdict == "UNKNOWN"


def test_m11b_triple_and_positive() -> None:
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    out = evaluate_candidate_eligibility(
        research_qualified=_rq("QUALIFIED"),
        economic_qualified=_eq("PASS"),
        execution_feasible=_ef("PASS"),
    )
    assert out.eligible is True
    assert (out.research_verdict, out.economic_verdict, out.execution_verdict) == ("PASS", "PASS", "PASS")


def test_m11c_fail_closed_all_non_pass() -> None:
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    for rq_status, eq_v, ef_v in [
        ("NOT_QUALIFIED", "PASS", "PASS"),
        ("NOT_RUN", "PASS", "PASS"),
        ("INSUFFICIENT", "PASS", "PASS"),
        ("QUALIFIED", "FAIL", "PASS"),
        ("QUALIFIED", "UNKNOWN", "PASS"),
        ("QUALIFIED", "INSUFFICIENT", "PASS"),
        ("QUALIFIED", "PASS", "FAIL"),
        ("QUALIFIED", "PASS", "UNKNOWN"),
        ("QUALIFIED", "PASS", "INSUFFICIENT"),
    ]:
        out = evaluate_candidate_eligibility(
            research_qualified=_rq(rq_status),
            economic_qualified=_eq(eq_v),
            execution_feasible=_ef(ef_v),
        )
        assert out.eligible is False, (rq_status, eq_v, ef_v)
        assert out.research_verdict != "PASS" or out.economic_verdict != "PASS" or out.execution_verdict != "PASS"


def test_m11d_legacy_booleans_cannot_author_eligibility() -> None:
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate, is_first_order_eligible
    legacy = FirstOrderCandidate(
        symbol="BTCUSDT", horizon=6, gross_edge_bps=40.0, tca_bps=17.0,
        net_edge_bps=23.0, ci_low_bps=25.0, certified=True,
        evidence_fingerprint="a" * 64, liquidity_available=True, venue_feasible=True,
        risk_approved=True, safety_approved=True, hitl_ready=True,
    )
    assert is_first_order_eligible(legacy, min_edge_bps=22.0) is True
    out = evaluate_candidate_eligibility(
        research_qualified=_rq("NOT_RUN"),
        economic_qualified=_eq("UNKNOWN"),
        execution_feasible=_ef("UNKNOWN"),
    )
    assert out.eligible is False


def test_m11e_positive_canonical_path_allows_foc() -> None:
    from sigforge.application.candidate_eligibility import (
        allows_first_order_candidate,
        evaluate_candidate_eligibility,
    )
    out = evaluate_candidate_eligibility(
        research_qualified=_rq("QUALIFIED"),
        economic_qualified=_eq("PASS"),
        execution_feasible=_ef("PASS"),
    )
    assert allows_first_order_candidate(out) is True
    assert allows_first_order_candidate(None) is False


def test_m11f_lineage_preserved_not_recomputed() -> None:
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    qr = _qualification("QUALIFIED")
    eq = _eq("PASS")
    ef = _ef("PASS")
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    rq = adapt_qualification_result(qr)
    assert rq.result_id == qr.result_id
    assert rq.qualification_result_fingerprint == qr.qualification_result_fingerprint
    out = evaluate_candidate_eligibility(
        research_qualified=rq, economic_qualified=eq, execution_feasible=ef,
    )
    assert out.result_id == qr.result_id
    assert out.qualification_result_fingerprint == qr.qualification_result_fingerprint
    assert out.economic_qualified_fingerprint == eq.economic_model_fingerprint
    assert out.execution_feasibility_fingerprint == ef.execution_feasibility_fingerprint
    assert out.research_verdict == "PASS"
