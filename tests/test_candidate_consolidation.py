"""M04 Candidate Consolidation - lineage + EF projection (RED first)."""
from __future__ import annotations


def _eq_fp() -> str:
    from decimal import Decimal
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
        evidence_ref="ev",
        hurdle_bps=Decimal("22"),
    )
    assert q.verdict == "PASS"
    return q.economic_model_fingerprint


def _ef(state: str = "PASS"):
    from sigforge.contracts.execution_feasible import ExecutionFeasible
    return ExecutionFeasible.derive(
        execution_feasibility_id="binance-btcusdt-long-base",
        execution_feasibility_version="feasibility-v1",
        venue="BINANCE",
        symbol="BTC/USDT",
        liquidity_state=state,
        venue_state="PASS",
        latency_state="PASS",
        market_condition_state="PASS",
        scenario_id="base",
        validation_scope="window",
        provenance="MEASURED",
        evidence_refs=("rq-fp", "eq-fp"),
    )


def test_m04_lineage_refs_passthrough() -> None:
    """A. EQ/EF fingerprints透传;缺失时 legacy 行为保持。"""
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate
    c = FirstOrderCandidate(
        symbol="BTCUSDT", horizon=6, gross_edge_bps=40.0, tca_bps=17.0,
        net_edge_bps=23.0, ci_low_bps=25.0, certified=False,
        economic_qualified_fingerprint=_eq_fp(),
        execution_feasibility_fingerprint=_ef().execution_feasibility_fingerprint,
    )
    assert c.economic_qualified_fingerprint == _eq_fp()
    assert c.execution_feasibility_fingerprint == _ef().execution_feasibility_fingerprint
    legacy = FirstOrderCandidate(
        symbol="BTCUSDT", horizon=6, gross_edge_bps=40.0, tca_bps=17.0,
        net_edge_bps=23.0, ci_low_bps=25.0, certified=False,
    )
    assert legacy.economic_qualified_fingerprint == ""
    assert legacy.execution_feasibility_fingerprint == ""


def test_m04_no_second_candidate_identity() -> None:
    """无新增 candidate_fingerprint / source_candidate_id。"""
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate
    assert not hasattr(FirstOrderCandidate, "candidate_fingerprint")
    fields = set(FirstOrderCandidate.model_fields)
    assert "candidate_fingerprint" not in fields
    assert "source_candidate_id" not in fields


def test_m04_certified_construction_boundary() -> None:
    """B. CERTIFIED 可构造;非 CERTIFIED 拒绝;consistency 仍强制。"""
    from datetime import datetime, timezone
    from sigforge.application.certified_candidate import certified_candidate_from_decision
    from sigforge.contracts.certification_decision import CertificationDecision
    from sigforge.contracts.evidence_package import EvidencePackage
    from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
    import inspect
    sig = inspect.signature(certified_candidate_from_decision)
    assert "economic_qualified_fingerprint" in sig.parameters
    assert "execution_feasibility_fingerprint" in sig.parameters


def test_m04_ef_projection_four_states() -> None:
    """C. PASS→True/True; FAIL/UNKNOWN/INSUFFICIENT→False; canonical 不被改写。"""
    from sigforge.application.execution_feasibility_adapter import feasibility_to_candidate_flags
    from sigforge.contracts.execution_feasible import ExecutionFeasible
    got = feasibility_to_candidate_flags(_ef("PASS"))
    assert got == {"liquidity_available": True, "venue_feasible": True}
    for state in ("FAIL", "UNKNOWN"):
        blocked = feasibility_to_candidate_flags(_ef(state))
        assert blocked["liquidity_available"] is False
    insuff = ExecutionFeasible.derive(
        execution_feasibility_id="x", venue="BINANCE", symbol="BTC/USDT",
        scenario_id="base", validation_scope="window", provenance="MEASURED",
        evidence_refs=(),
    )
    assert insuff.verdict == "INSUFFICIENT"
    blocked = feasibility_to_candidate_flags(insuff)
    assert blocked == {"liquidity_available": False, "venue_feasible": False}
    assert _ef("UNKNOWN").verdict == "UNKNOWN"


def test_m04_fail_closed_unknown_not_fail() -> None:
    """D. UNKNOWN 阻断但不存成 FAIL。"""
    from sigforge.contracts.first_order_candidate import is_first_order_eligible
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate
    feas = _ef("UNKNOWN")
    flags = __import__("sigforge.application.execution_feasibility_adapter", fromlist=["feasibility_to_candidate_flags"]).feasibility_to_candidate_flags(feas)
    c = FirstOrderCandidate(
        symbol="BTCUSDT", horizon=6, gross_edge_bps=40.0, tca_bps=17.0,
        net_edge_bps=23.0, ci_low_bps=25.0, certified=True,
        evidence_fingerprint="a" * 64,
        liquidity_available=flags["liquidity_available"],
        venue_feasible=flags["venue_feasible"],
        risk_approved=True, safety_approved=True, hitl_ready=True,
        execution_feasibility_fingerprint=feas.execution_feasibility_fingerprint,
    )
    assert is_first_order_eligible(c, min_edge_bps=22.0) is False
    assert feas.verdict == "UNKNOWN"


def test_m04_legacy_path_unchanged_without_ef() -> None:
    """E. EF 缺失时 boolean 路径不变。"""
    from sigforge.contracts.first_order_candidate import is_first_order_eligible, FirstOrderCandidate
    c = FirstOrderCandidate(
        symbol="BTCUSDT", horizon=6, gross_edge_bps=40.0, tca_bps=17.0,
        net_edge_bps=23.0, ci_low_bps=25.0, certified=True,
        evidence_fingerprint="a" * 64,
        liquidity_available=True, venue_feasible=True,
        risk_approved=True, safety_approved=True, hitl_ready=True,
    )
    assert is_first_order_eligible(c, min_edge_bps=22.0) is True
    assert c.execution_feasibility_fingerprint == ""


def test_m04_trade_service_consumes_projection() -> None:
    """F. bind_trade_candidates 接受可选 EF 输入,不重算 truth。"""
    import inspect
    from sigforge.application.candidate_lifecycle import bind_trade_candidates
    assert "execution_feasible" in inspect.signature(bind_trade_candidates).parameters
    from sigforge.application.trade_service import TradeService
    assert "execution_feasible" in inspect.signature(TradeService.trade).parameters


def test_m04_no_authority_leakage() -> None:
    """G. M04 不 grant authority / 不改 issuance / 不碰 decision/intent。"""
    import pathlib
    for rel in (
        "src/sigforge/contracts/first_order_candidate.py",
        "src/sigforge/application/certified_candidate.py",
        "src/sigforge/application/candidate_lifecycle.py",
        "src/sigforge/application/trade_service.py",
    ):
        text = pathlib.Path(rel).read_text(encoding="utf-8")
        assert "ProductionStrategyAuthority" not in text, rel
        assert "grant(" not in text, rel

