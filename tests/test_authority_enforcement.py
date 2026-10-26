"""M06 Authority Enforcement - canonical prerequisite for StrategyDecision (RED)."""
from __future__ import annotations

from tests.test_evidence_binding import (
    _fixture as _substrate_fixture,
    _package as _substrate_package,
    build_canonical_economic_binding,
)
from sigforge.application.evidence_binding import BoundEvidencePackage
from datetime import datetime, timedelta, timezone
from decimal import Decimal

def _now():
    return datetime(2026, 9, 18, 12, 0, 0, tzinfo=timezone.utc)

def _sd():
    from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
    return CanonicalStrategyDefinition(strategy_lineage_id="strat-lineage-1", strategy_version="v1", decision_definition={"rule": "m06-enforce"}, feature_dependency_identity="feat-1")

def _cand(sd):
    from sigforge.contracts.candidate import Candidate
    return Candidate(research_unit_ref="RU-1", hypothesis_ref="H-TEST", strategy_identity=sd.strategy_identity, strategy_version=sd.strategy_version, evidence_identity_ref="ev-ref-1", evidence_identity_fingerprint="b" * 64, symbol="BTC/USDT", horizon=6, direction="long")

def _dec(cand, evidence_fingerprint):
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
    pkg = {"candidate_id": cand.candidate_id, "research_run_id": "run-1", "hypothesis_id": "H-TEST", "evidence_fingerprint": evidence_fingerprint, "qualification_result_ref": "qual-1", "criteria": {k: "PASS" for k in ("oos","robustness","replication","multiplicity","evidence_integrity","provenance_integrity")}, "numbers": {"net_ci_low_bps": 25.0, "sample_count": 100, "net_edge_bps": 40.0}, "mechanical_checks": {"fingerprints_valid": True, "evidence_refs_resolved": True, "provenance_complete": True, "evidence_gate_passed": True}}
    d = evaluate_certification(pkg, evidence_type_verified=DIRECTIONAL_TRADE_EDGE)
    assert d.decision == "CERTIFIED"
    return d

def _eq():
    from sigforge.contracts.economic_model import EconomicModel
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    m = EconomicModel(economic_model_id="tca-conservative-v1", economic_model_version="v1", venue="BINANCE", symbol="BTC/USDT", fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    q = derive_economic_qualified(model=m, gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev-1", hurdle_bps=Decimal("22"))
    assert q.verdict == "PASS"
    return q

def _feas():
    from sigforge.contracts.execution_feasible import ExecutionFeasible
    f = ExecutionFeasible.derive(execution_feasibility_id="feas-1", venue="BINANCE", symbol="BTC/USDT", scenario_id="base", validation_scope="scope-1", evidence_refs=("ev-1",), liquidity_state="PASS", venue_state="PASS", latency_state="PASS", market_condition_state="PASS", provenance="MODELED")
    assert f.verdict == "PASS"
    return f

def _sc():
    from sigforge.layer7_evolution.alpha.strategy_candidate import CandidateStatus, StrategyCandidate
    return StrategyCandidate(candidate_id="cand-1", strategy_id="s1", model_version="v1", feature_version="v1", dataset_version="d1", cost_model_version="c1", symbol="BTC/USDT", horizon=6, direction="long", regime_scope="trending", expected_gross_edge_bps=Decimal("40"), expected_cost_bps=Decimal("15"), expected_net_edge_bps=Decimal("25"), net_ci_low_bps=Decimal("25"), net_ci_high_bps=Decimal("40"), sample_count=60, confidence=Decimal("0.7"), evidence_id="ev-1", created_at=_now(), status=CandidateStatus.CERTIFIED)

def _market():
    from sigforge.application.strategy_engine.contract import MarketContext
    return MarketContext(symbol="BTC/USDT", timestamp=_now(), regime="trending", liquidity_usdt=Decimal("1000000"))

def _risk():
    from sigforge.application.strategy_engine.contract import RiskContext
    return RiskContext(equity_usdt=Decimal("200"), available_balance_usdt=Decimal("200"), max_position_usdt=Decimal("20"), max_loss_usdt=Decimal("5"), allowed_leverage=1, max_leverage=3)

def _setup(tmp_path):
    from sigforge.application.production_strategy_registry import ProductionStrategyRegistry
    sd = _sd(); cand = _cand(sd)
    run, sequence, ledger, _ = _substrate_fixture(tmp_path / "substrate", count=2)
    package = _substrate_package(
        run, sequence, trace_ids=("trace-s10-1",), candidate_id=cand.candidate_id
    )
    binding = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    bound = BoundEvidencePackage(package=package, binding=binding)
    dec = _dec(cand, evidence_fingerprint=package.evidence_fingerprint)
    eq = _eq(); feas = _feas(); reg = ProductionStrategyRegistry(tmp_path / "registry.json")
    return sd, cand, dec, eq, feas, reg, bound

def _call(**kw):
    from sigforge.application.strategy_engine.authority import decide_with_canonical_authority
    return decide_with_canonical_authority(**kw)

def _base_kwargs(sd, cand, dec, eq, feas, reg, bound):
    return dict(candidate=_sc(), market=_market(), risk=_risk(), canonical_candidate=cand, certification_decision=dec, strategy_definition=sd, economic_qualified=eq, execution_feasible=feas, authority_registry=reg, authority_now=_now(), bound_evidence_package=bound, risk_budget_pct=Decimal("0.01"), stop_distance_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06"))

def test_a_certified_without_authority_rejected(tmp_path):
    from sigforge.application.strategy_engine.contract import StrategyAction
    sd, cand, dec, eq, feas, reg, bound = _setup(tmp_path)
    out = _call(**_base_kwargs(sd, cand, dec, eq, feas, reg, bound))
    assert out.action == StrategyAction.REJECT

def test_b_active_authority_may_proceed(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority
    from sigforge.application.strategy_engine.contract import StrategyAction
    sd, cand, dec, eq, feas, reg, bound = _setup(tmp_path)
    grant_canonical_authority(candidate=cand, decision=dec, strategy_definition=sd, economic_qualified=eq, execution_feasible=feas, granted_by="human-1", effective_from=_now(), expires_at=_now()+timedelta(days=30), registry=reg, bound_evidence_package=bound)
    out = _call(**_base_kwargs(sd, cand, dec, eq, feas, reg, bound))
    assert out.action in (StrategyAction.OPEN_LONG, StrategyAction.OPEN_SHORT)
    assert out.authority_id

def test_c_expired_rejected(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority
    from sigforge.application.strategy_engine.contract import StrategyAction
    sd, cand, dec, eq, feas, reg, bound = _setup(tmp_path)
    grant_canonical_authority(candidate=cand, decision=dec, strategy_definition=sd, economic_qualified=eq, execution_feasible=feas, granted_by="human-1", effective_from=_now()-timedelta(days=60), expires_at=_now()-timedelta(days=30), registry=reg, bound_evidence_package=bound)
    out = _call(**_base_kwargs(sd, cand, dec, eq, feas, reg, bound))
    assert out.action == StrategyAction.REJECT

def test_d_revoked_rejected(tmp_path):
    from sigforge.application.production_authority_gate import grant_canonical_authority
    from sigforge.application.strategy_engine.contract import StrategyAction
    sd, cand, dec, eq, feas, reg, bound = _setup(tmp_path)
    rec = grant_canonical_authority(candidate=cand, decision=dec, strategy_definition=sd, economic_qualified=eq, execution_feasible=feas, granted_by="human-1", effective_from=_now(), expires_at=_now()+timedelta(days=30), registry=reg, bound_evidence_package=bound)
    reg.upsert(rec.__class__(**{**rec.__dict__, "status": "REVOKED"}))
    out = _call(**_base_kwargs(sd, cand, dec, eq, feas, reg, bound))
    assert out.action == StrategyAction.REJECT

def test_e_path_a_without_path_b_rejected(tmp_path):
    from sigforge.application.strategy_engine.contract import StrategyAction
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate
    sd, cand, dec, eq, feas, reg, bound = _setup(tmp_path)
    legacy = FirstOrderCandidate(symbol="BTC/USDT", horizon=6, direction="long", candidate_id=cand.candidate_id, strategy_id="legacy", model_id="m", gross_edge_bps=40.0, tca_bps=17.0, net_edge_bps=23.0, ci_low_bps=25.0, certified=True, evidence_fingerprint="b"*64, certification_decision_ref=dec.decision_id, certification_decision_fingerprint=dec.decision_fingerprint, liquidity_available=True, venue_feasible=True, risk_approved=True, safety_approved=True, hitl_ready=True)
    kw = _base_kwargs(sd, cand, dec, eq, feas, reg, bound)
    kw["canonical_candidate"] = legacy
    out = _call(**kw)
    assert out.action == StrategyAction.REJECT
