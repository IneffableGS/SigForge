"""M12 Certification Consumption Closure - CandidateEligible precondition (RED first)."""
from __future__ import annotations

from decimal import Decimal


def _package(**overrides):
    pkg = {
        "candidate_id": "cand-1",
        "research_run_id": "run-1",
        "hypothesis_id": "H-TEST",
        "evidence_fingerprint": "0" * 64,
        "qualification_result_ref": "qual-ref-1",
        "criteria": {
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
            "evidence_integrity": "PASS",
            "provenance_integrity": "PASS",
        },
        "numbers": {
            "net_ci_low_bps": 25.0,
            "sample_count": 100,
            "net_edge_bps": 40.0,
        },
        "mechanical_checks": {
            "fingerprints_valid": True,
            "evidence_refs_resolved": True,
            "provenance_complete": True,
            "evidence_gate_passed": True,
        },
    }
    pkg.update(overrides)
    return pkg


def _qualification(status: str):
    from sigforge.contracts.qualification_result import QualificationResult
    claim = "INSUFFICIENT" if status == "INSUFFICIENT" else "CLAIMED"
    crit = "PASS" if status == "QUALIFIED" else ("NOT_RUN" if status == "NOT_RUN" else "PASS")
    if status == "NOT_QUALIFIED":
        crit = "PASS"
    results = {n: ("PASS" if status == "QUALIFIED" else ("NOT_RUN" if status == "NOT_RUN" else "PASS")) for n in ("oos", "robustness", "replication", "multiplicity")}
    _ = crit
    return QualificationResult(
        research_unit_ref="unit-1",
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="2" * 64,
        hypothesis_ref="hyp-1",
        evaluation_contract_ref="contract-1",
        claim_verdict_fingerprint="3" * 64,
        claim_status=claim,
        criterion_results=results,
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


def _elig(rq_status: str, eq_v: str, ef_v: str):
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    return evaluate_candidate_eligibility(
        research_qualified=adapt_qualification_result(_qualification(rq_status)),
        economic_qualified=_eq(eq_v),
        execution_feasible=_ef(ef_v),
    )


def _certify(package, elig, eq):
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
    return evaluate_certification(
        package,
        evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
        economic_qualified=eq,
        candidate_eligibility=elig,
    )


def test_m12a_false_eligibility_blocks_certified() -> None:
    for rq, eq, ef in [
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
        elig = _elig(rq, eq, ef)
        assert elig.eligible is False, (rq, eq, ef)
        d = _certify(_package(), elig, _eq("PASS") if eq == "PASS" else _eq(eq))
        assert d.decision == "NOT_CERTIFIED", (rq, eq, ef, d.decision_reason)
        assert d.decision != "CERTIFIED"
        assert "CANDIDATE_ELIGIBILITY_NOT_SATISFIED" in d.decision_reason


def test_m12b_true_permits_evaluation_but_not_automatic() -> None:
    elig = _elig("QUALIFIED", "PASS", "PASS")
    assert elig.eligible is True
    good = _certify(_package(), elig, _eq("PASS"))
    assert good.decision == "CERTIFIED"
    bad_pkg = _package(numbers={"net_ci_low_bps": 25.0, "sample_count": 10, "net_edge_bps": 40.0})
    bad = _certify(bad_pkg, elig, _eq("PASS"))
    assert bad.decision == "NOT_CERTIFIED"


def test_m12c_criteria_still_authoritative_under_true() -> None:
    elig = _elig("QUALIFIED", "PASS", "PASS")
    pkg = _package()
    pkg["criteria"] = dict(pkg["criteria"], robustness="FAIL")
    d = _certify(pkg, elig, _eq("PASS"))
    assert d.decision == "NOT_CERTIFIED"


def test_m12d_legacy_numbers_bypass_blocked() -> None:
    elig = _elig("NOT_RUN", "UNKNOWN", "UNKNOWN")
    assert elig.eligible is False
    d = _certify(_package(), elig, None)
    assert d.decision == "NOT_CERTIFIED"
    assert d.decision != "CERTIFIED"


def test_m12d_legacy_none_preserved_for_premigration() -> None:
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
    d = evaluate_certification(
        _package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
        economic_qualified=None, candidate_eligibility=None,
    )
    assert d.decision == "CERTIFIED"


def test_m12e_canonical_eq_path_unchanged_under_true() -> None:
    elig = _elig("QUALIFIED", "PASS", "PASS")
    d = _certify(_package(), elig, _eq("PASS"))
    assert d.decision == "CERTIFIED"
    assert d.criteria_results["ci_low_ge_22bps"] == "PASS"
    assert d.criteria_results["net_gt_0"] == "PASS"


def test_m12f_invalid_binding_unchanged() -> None:
    elig = _elig("QUALIFIED", "PASS", "PASS")
    d = _certify(_package(evidence_fingerprint="bad"), elig, _eq("PASS"))
    assert d.decision == "INVALID"
    import dataclasses
    bad_eq = dataclasses.replace(_eq("PASS"), economic_model_id="")
    d2 = _certify(_package(), elig, bad_eq)
    assert d2.decision == "INVALID"

def _m15_elig(rq_status: str, eq_v: str, ef_v: str):
    return _elig(rq_status, eq_v, ef_v)


def test_m15a_triple_pass_permits_evaluation():
    elig = _m15_elig("QUALIFIED", "PASS", "PASS")
    assert elig.eligible is True
    d = _certify(_package(), elig, _eq("PASS"))
    assert d.decision == "CERTIFIED"


def test_m15b_eq_fail_blocks():
    elig = _m15_elig("QUALIFIED", "FAIL", "PASS")
    assert elig.eligible is False
    d = _certify(_package(), elig, _eq("FAIL"))
    assert d.decision == "NOT_CERTIFIED"
    assert "CANDIDATE_ELIGIBILITY_NOT_SATISFIED" in d.decision_reason


def test_m15c_ef_unknown_blocks():
    elig = _m15_elig("QUALIFIED", "PASS", "UNKNOWN")
    assert elig.eligible is False
    d = _certify(_package(), elig, _eq("PASS"))
    assert d.decision == "NOT_CERTIFIED"


def test_m15d_rq_fail_blocks():
    elig = _m15_elig("NOT_QUALIFIED", "PASS", "PASS")
    assert elig.eligible is False
    d = _certify(_package(), elig, _eq("PASS"))
    assert d.decision == "NOT_CERTIFIED"


def test_m15e_canonical_root_requires_eligibility(tmp_path):
    from sigforge.application.canonical_certification_path import package_to_certification_gated
    import inspect
    assert "candidate_eligibility" not in inspect.signature(package_to_certification_gated).parameters
    src = inspect.getsource(package_to_certification_gated)
    assert "evaluate_evidence_package(package, economic_qualified=economic_qualified, candidate_eligibility=eligibility)" in src
    assert "candidate_eligibility=None" not in src


def test_m15f_legacy_none_preserved_for_premigration():
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
    d = evaluate_certification(_package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE, economic_qualified=None, candidate_eligibility=None)
    assert d.decision == "CERTIFIED"

def _m17_lineage():
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    from sigforge.application.execution_feasibility_adapter import produce_execution_feasible
    rq = adapt_qualification_result(_qualification("QUALIFIED"))
    eq = _eq("PASS")
    ef = produce_execution_feasible(venue="BINANCE", symbol="BTC/USDT", side="long", order_type="market", size_ref="size-1", price_context="mid", liquidity_state="PASS", venue_state="PASS", latency_state="PASS", market_condition_state="PASS", scenario_id="base", validation_scope="window", provenance="CONSERVATIVE", evidence_refs=("rq-fp", "eq-fp"))
    assert ef.verdict == "PASS"
    return rq, eq, ef


def test_m17a_same_lineage_composes_true(tmp_path):
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    from sigforge.application.canonical_certification_path import compose_candidate_eligibility, package_to_certification_gated
    rq, eq, ef = _m17_lineage()
    elig = evaluate_candidate_eligibility(research_qualified=rq, economic_qualified=eq, execution_feasible=ef)
    assert elig.eligible is True
    assert (elig.research_verdict, elig.economic_verdict, elig.execution_verdict) == ("PASS", "PASS", "PASS")
    assert elig.economic_qualified_fingerprint == eq.economic_model_fingerprint
    assert elig.execution_feasibility_fingerprint == ef.execution_feasibility_fingerprint
    assert elig.qualification_result_fingerprint == rq.qualification_result_fingerprint
    assert eq.evidence_ref == "ev"
    composed = compose_candidate_eligibility(research_qualified=rq, economic_qualified=eq, execution_feasible=ef)
    assert composed.eligible is True
    import inspect
    assert "candidate_eligibility=eligibility" in inspect.getsource(package_to_certification_gated)


def test_m17b_ef_unknown_composition_fail_closed():
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    from sigforge.application.execution_feasibility_adapter import produce_execution_feasible
    rq, eq, _ = _m17_lineage()
    ef = produce_execution_feasible(venue="BINANCE", symbol="BTC/USDT", side="long", liquidity_state=None, venue_state="PASS", latency_state="PASS", market_condition_state="PASS", scenario_id="base", validation_scope="window", provenance="UNKNOWN", evidence_refs=("rq-fp", "eq-fp"))
    assert ef.verdict == "UNKNOWN"
    elig = evaluate_candidate_eligibility(research_qualified=rq, economic_qualified=eq, execution_feasible=ef)
    assert elig.eligible is False
    d = _certify(_package(), elig, eq)
    assert d.decision == "NOT_CERTIFIED"


def test_m17c_eq_fail_composition_fail_closed():
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    rq, _, ef = _m17_lineage()
    eq = _eq("FAIL")
    elig = evaluate_candidate_eligibility(research_qualified=rq, economic_qualified=eq, execution_feasible=ef)
    assert elig.eligible is False
    d = _certify(_package(), elig, eq)
    assert d.decision == "NOT_CERTIFIED"


def test_m17d_rq_fail_composition_fail_closed():
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    _, eq, ef = _m17_lineage()
    rq = adapt_qualification_result(_qualification("NOT_QUALIFIED"))
    elig = evaluate_candidate_eligibility(research_qualified=rq, economic_qualified=eq, execution_feasible=ef)
    assert elig.eligible is False
    d = _certify(_package(), elig, eq)
    assert d.decision == "NOT_CERTIFIED"


def test_m17e_canonical_root_still_gated():
    from sigforge.application.canonical_certification_path import package_to_certification_gated
    import inspect
    src = inspect.getsource(package_to_certification_gated)
    assert "candidate_eligibility=None" not in src
    assert "candidate_eligibility=eligibility" in src


def test_m17f_legacy_none_does_not_bypass_canonical_root():
    from sigforge.application import canonical_certification_path as ccp
    import inspect
    assert hasattr(ccp, "package_to_certification_gated")
    assert "candidate_eligibility=None" not in inspect.getsource(ccp.package_to_certification_gated)

def test_ac02a_canonical_none_never_certified():
    from sigforge.application.research_certification import evaluate_canonical_certification
    d = evaluate_canonical_certification(_package(), candidate_eligibility=None)
    assert d.decision == "INVALID"
    assert "AC02_CANONICAL_ELIGIBILITY_REQUIRED" in d.decision_reason


def test_ac02b_canonical_package_none_never_certified():
    from sigforge.application.research_certification import evaluate_canonical_evidence_package
    from sigforge.contracts.evidence_package import EvidencePackage
    pkg = EvidencePackage(research_run_id="r-1", hypothesis_id="H-TEST", candidate_id="cand-1", measurement_source="measured", window_returns_source="src", alpha_validation_trace_ids=("t-1",), dataset_fingerprint="a"*64, evidence_gate_passed=True, sample_count=60, net_edge_bps=30.0, net_ci_low_bps=28.0, producer_identity="t")
    d = evaluate_canonical_evidence_package(pkg, candidate_eligibility=None)
    assert d.decision == "INVALID"


def test_ac02c_legacy_root_fail_closed(tmp_path):
    from sigforge.application.canonical_certification_path import package_to_certification
    from sigforge.contracts.evidence_package import EvidencePackage
    pkg = EvidencePackage(research_run_id="r-1", hypothesis_id="H-TEST", candidate_id="cand-1", measurement_source="measured", window_returns_source="src", alpha_validation_trace_ids=("t-1",), dataset_fingerprint="a"*64, evidence_gate_passed=True, sample_count=60, net_edge_bps=30.0, net_ci_low_bps=28.0, producer_identity="t")
    decision, record = package_to_certification(package=pkg, run_root=tmp_path)
    assert decision is not None and decision.decision == "INVALID"
