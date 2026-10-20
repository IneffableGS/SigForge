"""M06 Production Strategy Authority - canonical Path B gate (RED first)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest


def _now() -> datetime:
    return datetime(2026, 9, 18, 12, 0, 0, tzinfo=timezone.utc)


def _strategy_definition():
    from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition

    return CanonicalStrategyDefinition(
        strategy_lineage_id="strat-lineage-1",
        strategy_version="v1",
        decision_definition={"rule": "m06-test"},
        feature_dependency_identity="feat-1",
    )


def _candidate(strategy_identity: str, strategy_version: str = "v1"):
    from sigforge.contracts.candidate import Candidate

    return Candidate(
        research_unit_ref="RU-1",
        hypothesis_ref="H-TEST",
        strategy_identity=strategy_identity,
        strategy_version=strategy_version,
        evidence_identity_ref="ev-ref-1",
        evidence_identity_fingerprint="b" * 64,
        symbol="BTC/USDT",
        horizon=6,
        direction="long",
    )


def _certified_decision(candidate_id: str, hypothesis_id: str, evidence_fp: str):
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE

    pkg = {
        "candidate_id": candidate_id,
        "research_run_id": "run-1",
        "hypothesis_id": hypothesis_id,
        "evidence_fingerprint": evidence_fp,
        "qualification_result_ref": "qual-1",
        "criteria": {
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
            "evidence_integrity": "PASS",
            "provenance_integrity": "PASS",
        },
        "numbers": {"net_ci_low_bps": 25.0, "sample_count": 100, "net_edge_bps": 40.0},
        "mechanical_checks": {
            "fingerprints_valid": True,
            "evidence_refs_resolved": True,
            "provenance_complete": True,
            "evidence_gate_passed": True,
        },
    }
    decision = evaluate_certification(pkg, evidence_type_verified=DIRECTIONAL_TRADE_EDGE)
    assert decision.decision == "CERTIFIED"
    return decision


def _pass_eq(evidence_ref: str = "ev-1"):
    from sigforge.contracts.economic_model import EconomicModel
    from sigforge.contracts.economic_qualified import derive_economic_qualified

    model = EconomicModel(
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
    q = derive_economic_qualified(
        model=model,
        gross_edge_bps=Decimal("50"),
        gross_ci_low_bps=Decimal("45"),
        gross_ci_high_bps=Decimal("55"),
        evidence_ref=evidence_ref,
        hurdle_bps=Decimal("22"),
    )
    assert q.verdict == "PASS"
    return q


def _pass_feasibility():
    from sigforge.contracts.execution_feasible import ExecutionFeasible

    feas = ExecutionFeasible.derive(
        execution_feasibility_id="feas-1",
        venue="BINANCE",
        symbol="BTC/USDT",
        scenario_id="base",
        validation_scope="scope-1",
        evidence_refs=("ev-1",),
        liquidity_state="PASS",
        venue_state="PASS",
        latency_state="PASS",
        market_condition_state="PASS",
        provenance="MODELED",
    )
    assert feas.verdict == "PASS"
    return feas


def _valid_setup(tmp_path):
    """Valid Path B world, including the sealed-package evidence binding.

    The gate requires a ``BoundEvidencePackage`` (sealed ``EvidencePackage``
    for this candidate + verified ``CanonicalEconomicBinding``) whose package
    fingerprint is the certification decision's ``evidence_fingerprint``. It is
    built through the real producers on the shared synthetic substrate (same
    construction as tests/test_m06_authority_enforcement.py).
    """
    from sigforge.application.evidence_binding import BoundEvidencePackage
    from sigforge.application.production_strategy_registry import ProductionStrategyRegistry
    from tests.test_evidence_binding import (
        _fixture as _substrate_fixture,
        _package as _substrate_package,
        build_canonical_economic_binding,
    )

    sd = _strategy_definition()
    cand = _candidate(sd.strategy_identity, sd.strategy_version)
    run, sequence, ledger, _ = _substrate_fixture(tmp_path / "substrate", count=2)
    package = _substrate_package(
        run, sequence, trace_ids=("trace-s10-1",), candidate_id=cand.candidate_id
    )
    binding = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    bound = BoundEvidencePackage(package=package, binding=binding)
    decision = _certified_decision(cand.candidate_id, "H-TEST", package.evidence_fingerprint)
    eq = _pass_eq()
    feas = _pass_feasibility()
    registry = ProductionStrategyRegistry(tmp_path / "registry.json")
    return sd, cand, decision, eq, feas, registry, bound


def test_m06_valid_authority_grant():
    """Valid triple-PASS + human grant + window grants ACTIVE authority."""
    import tempfile
    from pathlib import Path

    from sigforge.application.production_authority_gate import grant_canonical_authority

    tmp = Path(tempfile.mkdtemp())
    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp)
    record = grant_canonical_authority(
        candidate=cand,
        decision=decision,
        strategy_definition=sd,
        economic_qualified=eq,
        execution_feasible=feas,
        granted_by="human-1",
        effective_from=_now(),
        expires_at=_now() + timedelta(days=30),
        registry=registry,
        bound_evidence_package=bound,
    )
    assert record.status == "ACTIVE"
    assert record.granted_by == "human-1"


def test_m06_missing_human_grant_rejected(tmp_path):
    from sigforge.application.production_authority_gate import (
        ProductionAuthorityGateError,
        grant_canonical_authority,
    )
    from sigforge.application.production_strategy_authority import ProductionStrategyAuthorityError

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    with pytest.raises((ProductionAuthorityGateError, ProductionStrategyAuthorityError)):
        grant_canonical_authority(
            candidate=cand,
            decision=decision,
            strategy_definition=sd,
            economic_qualified=eq,
            execution_feasible=feas,
            granted_by="",
            effective_from=_now(),
            expires_at=_now() + timedelta(days=30),
            registry=registry,
            bound_evidence_package=bound,
        )


def test_m06_expired_authority_cannot_authorize(tmp_path):
    from sigforge.application.production_authority_gate import (
        grant_canonical_authority,
        require_active_canonical_authority_for_decision,
    )

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    grant_canonical_authority(
        candidate=cand,
        decision=decision,
        strategy_definition=sd,
        economic_qualified=eq,
        execution_feasible=feas,
        granted_by="human-1",
        effective_from=_now() - timedelta(days=60),
        expires_at=_now() - timedelta(days=30),
        registry=registry,
        bound_evidence_package=bound,
    )
    with pytest.raises(Exception):
        require_active_canonical_authority_for_decision(
            candidate=cand,
            decision=decision,
            strategy_definition=sd,
            economic_qualified=eq,
            execution_feasible=feas,
            registry=registry,
            bound_evidence_package=bound,
            now=_now(),
        )


def test_m06_revoked_authority_cannot_authorize(tmp_path):
    import dataclasses

    from sigforge.application.production_authority_gate import (
        grant_canonical_authority,
        require_active_canonical_authority_for_decision,
    )

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    record = grant_canonical_authority(
        candidate=cand,
        decision=decision,
        strategy_definition=sd,
        economic_qualified=eq,
        execution_feasible=feas,
        granted_by="human-1",
        effective_from=_now(),
        expires_at=_now() + timedelta(days=30),
        registry=registry,
        bound_evidence_package=bound,
    )
    revoked = record.__class__(**{**record.__dict__, "status": "REVOKED"})
    registry.upsert(revoked)
    with pytest.raises(Exception):
        require_active_canonical_authority_for_decision(
            candidate=cand,
            decision=decision,
            strategy_definition=sd,
            economic_qualified=eq,
            execution_feasible=feas,
            registry=registry,
            bound_evidence_package=bound,
            now=_now(),
        )


def test_m06_certification_lineage_mismatch_rejected(tmp_path):
    import dataclasses

    from sigforge.application.production_authority_gate import grant_canonical_authority

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    bad_id = decision.model_copy(update={"decision_id": "0" * 64})
    with pytest.raises(Exception):
        grant_canonical_authority(
            candidate=cand,
            decision=bad_id,
            strategy_definition=sd,
            economic_qualified=eq,
            execution_feasible=feas,
            granted_by="human-1",
            effective_from=_now(),
            expires_at=_now() + timedelta(days=30),
            registry=registry,
            bound_evidence_package=bound,
        )
    bad_fp = decision.model_copy(update={"decision_fingerprint": "1" * 64})
    with pytest.raises(Exception):
        grant_canonical_authority(
            candidate=cand,
            decision=bad_fp,
            strategy_definition=sd,
            economic_qualified=eq,
            execution_feasible=feas,
            granted_by="human-1",
            effective_from=_now(),
            expires_at=_now() + timedelta(days=30),
            registry=registry,
            bound_evidence_package=bound,
        )


def test_m06_strategy_identity_mismatch_rejected(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    other_sd = _strategy_definition()
    object.__setattr__(other_sd, "__dict__", dict(other_sd.__dict__))
    import pydantic

    try:
        wrong = other_sd.model_copy(update={"strategy_version": "v2"})
    except Exception:
        wrong = sd
        cand = _candidate("0" * 64, "v9")
    with pytest.raises(Exception):
        grant_canonical_authority(
            candidate=cand,
            decision=decision,
            strategy_definition=wrong,
            economic_qualified=eq,
            execution_feasible=feas,
            granted_by="human-1",
            effective_from=_now(),
            expires_at=_now() + timedelta(days=30),
            registry=registry,
            bound_evidence_package=bound,
        )


def test_m06_path_a_bypass_rejected(tmp_path):
    """Legacy FirstOrderCandidate/CertifiedStrategyVersion alone must not authorize."""
    from sigforge.application.production_authority_gate import (
        require_active_canonical_authority_for_decision,
    )
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    legacy = FirstOrderCandidate(
        symbol="BTC/USDT",
        horizon=6,
        direction="long",
        candidate_id=cand.candidate_id,
        strategy_id="legacy-strat",
        model_id="m",
        gross_edge_bps=40.0,
        tca_bps=17.0,
        net_edge_bps=23.0,
        ci_low_bps=25.0,
        certified=True,
        evidence_fingerprint="b" * 64,
        certification_decision_ref=decision.decision_id,
        certification_decision_fingerprint=decision.decision_fingerprint,
        liquidity_available=True,
        venue_feasible=True,
        risk_approved=True,
        safety_approved=True,
        hitl_ready=True,
    )
    with pytest.raises(Exception):
        require_active_canonical_authority_for_decision(
            candidate=legacy,
            decision=decision,
            strategy_definition=sd,
            economic_qualified=eq,
            execution_feasible=feas,
            registry=registry,
            bound_evidence_package=bound,
            now=_now(),
        )


def test_m06_unknown_truth_rejected(tmp_path):
    """ExecutionFeasible UNKNOWN must never grant."""
    import dataclasses

    from sigforge.application.production_authority_gate import grant_canonical_authority

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    unknown_feas = feas.model_copy(update={"verdict": "UNKNOWN"})
    with pytest.raises(Exception):
        grant_canonical_authority(
            candidate=cand,
            decision=decision,
            strategy_definition=sd,
            economic_qualified=eq,
            execution_feasible=unknown_feas,
            granted_by="human-1",
            effective_from=_now(),
            expires_at=_now() + timedelta(days=30),
            registry=registry,
            bound_evidence_package=bound,
        )


def test_m06_fail_truth_rejected(tmp_path):
    """EconomicQualified FAIL must never grant."""
    from decimal import Decimal

    from sigforge.application.production_authority_gate import grant_canonical_authority
    from sigforge.contracts.economic_model import EconomicModel
    from sigforge.contracts.economic_qualified import derive_economic_qualified

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    model = EconomicModel(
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
    fail_eq = derive_economic_qualified(
        model=model,
        gross_edge_bps=Decimal("20"),
        gross_ci_low_bps=Decimal("18"),
        gross_ci_high_bps=Decimal("22"),
        evidence_ref="ev-1",
        hurdle_bps=Decimal("22"),
    )
    assert fail_eq.verdict == "FAIL"
    with pytest.raises(Exception):
        grant_canonical_authority(
            candidate=cand,
            decision=decision,
            strategy_definition=sd,
            economic_qualified=fail_eq,
            execution_feasible=feas,
            granted_by="human-1",
            effective_from=_now(),
            expires_at=_now() + timedelta(days=30),
            registry=registry,
            bound_evidence_package=bound,
        )


def test_m06_valid_path_b_end_to_end(tmp_path):
    """Full canonical Path B: grant then require-active for decision."""
    from sigforge.application.production_authority_gate import (
        grant_canonical_authority,
        require_active_canonical_authority_for_decision,
    )

    sd, cand, decision, eq, feas, registry, bound = _valid_setup(tmp_path)
    record = grant_canonical_authority(
        candidate=cand,
        decision=decision,
        strategy_definition=sd,
        economic_qualified=eq,
        execution_feasible=feas,
        granted_by="human-1",
        effective_from=_now(),
        expires_at=_now() + timedelta(days=30),
        registry=registry,
        bound_evidence_package=bound,
    )
    active = require_active_canonical_authority_for_decision(
        candidate=cand,
        decision=decision,
        strategy_definition=sd,
        economic_qualified=eq,
        execution_feasible=feas,
        registry=registry,
        bound_evidence_package=bound,
        now=_now(),
    )
    assert active.authority_id == record.authority_id
    assert active.status == "ACTIVE"

def _m18_lineage(rq_status: str = "QUALIFIED", eq_v: str = "PASS", ef_states: dict | None = None):
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    from sigforge.application.execution_feasibility_adapter import produce_execution_feasible
    from sigforge.contracts.qualification_result import QualificationResult
    claim = "INSUFFICIENT" if rq_status == "INSUFFICIENT" else "CLAIMED"
    results = {n: ("PASS" if rq_status == "QUALIFIED" else "NOT_RUN") for n in ("oos", "robustness", "replication", "multiplicity")}
    if rq_status == "NOT_QUALIFIED":
        results = {n: "PASS" for n in results}
    q = QualificationResult(research_unit_ref="unit-1", research_unit_identity_sha256="1"*64, research_unit_lock_sha256="2"*64, hypothesis_ref="H-TEST", evaluation_contract_ref="c-1", claim_verdict_fingerprint="3"*64, claim_status=claim, criterion_results=results, qualification_status=rq_status, evidence_refs={}, producer_identity="t")
    rq = adapt_qualification_result(q)
    eq = _pass_eq() if eq_v == "PASS" else _fail_eq()
    st = ef_states or {"liquidity_state": "PASS", "venue_state": "PASS", "latency_state": "PASS", "market_condition_state": "PASS"}
    ef = produce_execution_feasible(venue="BINANCE", symbol="BTC/USDT", side="long", order_type="market", size_ref="s", price_context="mid", scenario_id="base", validation_scope="scope-1", provenance="MODELED", evidence_refs=("ev-1",), **st)
    elig = evaluate_candidate_eligibility(research_qualified=rq, economic_qualified=eq, execution_feasible=ef)
    return rq, eq, ef, elig


def test_m18a_full_pass_allows_authority(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority, require_active_canonical_authority_for_decision
    sd, cand, decision, _, _, registry, bound = _valid_setup(tmp_path)
    rq, eq, ef, elig = _m18_lineage()
    assert (rq.verdict, eq.verdict, ef.verdict) == ("PASS", "PASS", "PASS")
    assert elig.eligible is True
    assert elig.economic_qualified_fingerprint == eq.economic_model_fingerprint
    assert elig.execution_feasibility_fingerprint == ef.execution_feasibility_fingerprint
    record = grant_canonical_authority(candidate=cand, decision=decision, strategy_definition=sd, economic_qualified=eq, execution_feasible=ef, granted_by="human-1", effective_from=_now(), expires_at=_now() + timedelta(days=30), registry=registry, bound_evidence_package=bound)
    assert record.status == "ACTIVE"
    active = require_active_canonical_authority_for_decision(candidate=cand, decision=decision, strategy_definition=sd, economic_qualified=eq, execution_feasible=ef, registry=registry, now=_now(), bound_evidence_package=bound)
    assert active.authority_id == record.authority_id


def test_m18b_rq_fail_blocks_authority(tmp_path):
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
    sd, cand, _, _, _, registry, _ = _valid_setup(tmp_path)
    rq, eq, ef, elig = _m18_lineage(rq_status="NOT_QUALIFIED")
    assert elig.eligible is False
    assert elig.research_verdict == "FAIL"
    pkg = {"candidate_id": cand.candidate_id, "research_run_id": "run-1", "hypothesis_id": "H-TEST", "evidence_fingerprint": "b"*64, "qualification_result_ref": "qual-1", "criteria": {"oos": "PASS", "robustness": "PASS", "replication": "PASS", "multiplicity": "PASS", "evidence_integrity": "PASS", "provenance_integrity": "PASS"}, "numbers": {"net_ci_low_bps": 25.0, "sample_count": 100, "net_edge_bps": 40.0}, "mechanical_checks": {"fingerprints_valid": True, "evidence_refs_resolved": True, "provenance_complete": True, "evidence_gate_passed": True}}
    d = evaluate_certification(pkg, evidence_type_verified=DIRECTIONAL_TRADE_EDGE, economic_qualified=eq, candidate_eligibility=elig)
    assert d.decision == "NOT_CERTIFIED"
    assert "CANDIDATE_ELIGIBILITY_NOT_SATISFIED" in d.decision_reason


def test_m18c_eq_fail_blocks_authority(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority
    sd, cand, decision, _, _, registry, bound = _valid_setup(tmp_path)
    rq, eq, ef, elig = _m18_lineage(eq_v="FAIL")
    assert eq.verdict == "FAIL"
    assert elig.eligible is False
    assert elig.economic_verdict == "FAIL"
    with pytest.raises(Exception):
        grant_canonical_authority(candidate=cand, decision=decision, strategy_definition=sd, economic_qualified=eq, execution_feasible=ef, granted_by="human-1", effective_from=_now(), expires_at=_now() + timedelta(days=30), registry=registry, bound_evidence_package=bound)


def test_m18d_ef_unknown_blocks_authority(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority
    sd, cand, decision, _, _, registry, bound = _valid_setup(tmp_path)
    rq, eq, ef, elig = _m18_lineage(ef_states={"liquidity_state": "UNKNOWN", "venue_state": "PASS", "latency_state": "PASS", "market_condition_state": "PASS"})
    assert ef.verdict == "UNKNOWN"
    assert elig.eligible is False
    with pytest.raises(Exception):
        grant_canonical_authority(candidate=cand, decision=decision, strategy_definition=sd, economic_qualified=eq, execution_feasible=ef, granted_by="human-1", effective_from=_now(), expires_at=_now() + timedelta(days=30), registry=registry, bound_evidence_package=bound)


def test_m18e_non_certified_blocks_authority(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority
    sd, cand, _, _, _, registry, bound = _valid_setup(tmp_path)
    rq, eq, ef, elig = _m18_lineage()
    assert elig.eligible is True
    bad = _certified_decision(cand.candidate_id, "H-TEST", bound.package.evidence_fingerprint).model_copy(update={"decision": "NOT_CERTIFIED"})
    with pytest.raises(Exception):
        grant_canonical_authority(candidate=cand, decision=bad, strategy_definition=sd, economic_qualified=eq, execution_feasible=ef, granted_by="human-1", effective_from=_now(), expires_at=_now() + timedelta(days=30), registry=registry, bound_evidence_package=bound)


def test_m18f_missing_grant_blocks_authority(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority
    sd, cand, decision, _, _, registry, bound = _valid_setup(tmp_path)
    rq, eq, ef, elig = _m18_lineage()
    assert elig.eligible is True
    with pytest.raises(Exception):
        grant_canonical_authority(candidate=cand, decision=decision, strategy_definition=sd, economic_qualified=eq, execution_feasible=ef, granted_by="", effective_from=_now(), expires_at=_now() + timedelta(days=30), registry=registry, bound_evidence_package=bound)


def test_m18g_certified_alone_cannot_bypass_eligibility():
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility
    from sigforge.application.research_qualification_adapter import adapt_qualification_result
    rq, eq, ef, elig = _m18_lineage(rq_status="NOT_QUALIFIED")
    assert elig.eligible is False
    assert elig.research_verdict == "FAIL"

def _fail_eq():
    from sigforge.contracts.economic_model import EconomicModel
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    m = EconomicModel(economic_model_id="tca-conservative-v1", economic_model_version="v1", venue="BINANCE", symbol="BTC/USDT", fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    q = derive_economic_qualified(model=m, gross_edge_bps=Decimal("20"), gross_ci_low_bps=Decimal("18"), gross_ci_high_bps=Decimal("22"), evidence_ref="ev-1", hurdle_bps=Decimal("22"))
    assert q.verdict == "FAIL"
    return q
