"""M02 Economic Truth Separation - U1 EconomicModel canonical contract (RED first)."""
from __future__ import annotations
from decimal import Decimal
import pytest
def _base(**over):
    from sigforge.contracts.economic_model import EconomicModel
    kw = dict(
        economic_model_id="tca-conservative-v1",
        economic_model_version="v1",
        venue="BINANCE",
        symbol="BTC/USDT",
        market_type="futures",
        direction_scope="long",
        fee_bps=None,
        spread_bps=None,
        slippage_bps=None,
        impact_bps=None,
        funding_bps=None,
        precision_bps=None,
        scenario_id="base",
        cost_provenance="CONSERVATIVE_MODEL",
        source_class="CONSERVATIVE_MODEL",
    )
    kw.update(over)
    return EconomicModel(**kw)
def test_economic_model_is_modeled_only_and_unknown_safe() -> None:
    model = _base()
    assert model.total_cost_bps is None
    assert "22" not in type(model).__name__
    assert not hasattr(model, "hurdle_bps")
    assert not hasattr(model, "realized_fee_bps")
def test_economic_model_rejects_execution_truth_source() -> None:
    with pytest.raises(Exception, match="execution/accounting truth"):
        _base(source_class="EXECUTION_TRUTH")
def test_economic_model_identity_covers_vector_scenario_provenance() -> None:
    a = _base()
    b = _base(scenario_id="stress")
    assert a.economic_model_fingerprint != b.economic_model_fingerprint
    assert len(a.economic_model_fingerprint) == 64
def test_economic_model_total_cost_sums_only_when_complete() -> None:
    m = _base(fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    assert m.total_cost_bps == Decimal("17.00")
def test_economic_qualified_binds_model_and_policy_hurdle() -> None:
    """EconomicQualified verdict binds model identity + 22 policy hurdle (M02-U2)."""
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    model = _base(fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    q = derive_economic_qualified(
        model=model,
        gross_edge_bps=Decimal("50"),
        gross_ci_low_bps=Decimal("45"),
        gross_ci_high_bps=Decimal("55"),
        evidence_ref="evidence-fp",
        hurdle_ref="PRODUCTION_MIN_EDGE_BPS",
        hurdle_bps=Decimal("22"),
        validation_scope="window",
    )
    assert q.verdict == "PASS"
    assert q.net_edge_bps == Decimal("33.00")
    assert q.economic_model_fingerprint == model.economic_model_fingerprint
    assert q.hurdle_bps == Decimal("22")

def test_economic_qualified_four_states() -> None:
    """FAIL on hurdle miss, UNKNOWN on missing cost, INSUFFICIENT on missing evidence (M02-U2)."""
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    full = _base(fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    fail = derive_economic_qualified(model=full, gross_edge_bps=Decimal("20"), gross_ci_low_bps=Decimal("18"), gross_ci_high_bps=Decimal("22"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    assert fail.verdict == "FAIL"
    unknown = derive_economic_qualified(model=_base(), gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    assert unknown.verdict == "UNKNOWN"
    assert unknown.net_edge_bps is None
    insuff = derive_economic_qualified(model=full, gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="", hurdle_bps=Decimal("22"))
    assert insuff.verdict == "INSUFFICIENT"

def test_economic_qualified_never_writes_research() -> None:
    """EconomicQualified carries no Research fields and never mutates gross (M02-U2)."""
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    model = _base(fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    gross = Decimal("50")
    q = derive_economic_qualified(model=model, gross_edge_bps=gross, gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    assert gross == Decimal("50")
    assert not hasattr(q, "research_gross_edge_bps")
    assert not hasattr(q, "claim_status")

def test_m01_gross_flows_into_economic_net_without_contamination() -> None:
    """M01 research_* gross derives M02 net; Research files stay untouched (M02-U3)."""
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    gross, low, high = Decimal("50"), Decimal("45"), Decimal("55")
    model = _base(fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    q = derive_economic_qualified(model=model, gross_edge_bps=gross, gross_ci_low_bps=low, gross_ci_high_bps=high, evidence_ref="m01-evidence", hurdle_bps=Decimal("22"))
    assert q.net_edge_bps == gross - Decimal("17.00")
    assert q.net_ci_low_bps == low - Decimal("17.00")
    assert q.net_ci_high_bps == high - Decimal("17.00")
    assert gross == Decimal("50")

def test_economic_unknown_cost_never_zero_fills_net() -> None:
    """UNKNOWN cost yields UNKNOWN net, never net==gross (M02-U3)."""
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    q = derive_economic_qualified(model=_base(), gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    assert q.verdict == "UNKNOWN"
    assert q.net_edge_bps is None

def test_certification_package_maps_to_economic_qualified_compat() -> None:
    """Certification 22/net maps to EconomicQualified without changing cert values (M02-U4)."""
    from sigforge.application.economic_qualification_adapter import certification_numbers_to_economic_inputs
    out = certification_numbers_to_economic_inputs({"net_edge_bps": 13.0, "net_ci_low_bps": 28.0, "net_ci_high_bps": 32.0})
    assert out["net_edge_bps"] == 13.0
    assert out["hurdle_ref"] == "PRODUCTION_MIN_EDGE_BPS"
    assert out["compatibility"] == "M02-COMPAT-READ"

def test_authority_boundary_consumes_economic_qualified_without_recompute() -> None:
    """Authority path accepts EconomicQualified ref, never recomputes 22/net (M02-U5)."""
    from sigforge.application.economic_qualification_adapter import authority_may_consume
    assert authority_may_consume(economic_qualified_verdict="PASS", certification_decision="CERTIFIED") is True
    assert authority_may_consume(economic_qualified_verdict="FAIL", certification_decision="CERTIFIED") is False

def test_mu1_certification_signature_consumes_economic_qualified() -> None:
    """MU1 RED: evaluate_certification must accept canonical EconomicQualified (M02 owns 22/net)."""
    import inspect
    from sigforge.application.research_certification import evaluate_certification
    assert "economic_qualified" in inspect.signature(evaluate_certification).parameters


def test_mu1_canonical_verdict_drives_certification() -> None:
    """MU1 GREEN: FAIL qualified forces FAIL criteria even when numbers look good."""
    from decimal import Decimal
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    from sigforge.contracts.economic_model import EconomicModel
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
    model = EconomicModel(economic_model_id="tca-conservative-v1", economic_model_version="v1", venue="BINANCE", symbol="BTC/USDT", fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    fail_q = derive_economic_qualified(model=model, gross_edge_bps=Decimal("20"), gross_ci_low_bps=Decimal("18"), gross_ci_high_bps=Decimal("22"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    assert fail_q.verdict == "FAIL"
    pkg = {"candidate_id": "c", "research_run_id": "r", "hypothesis_id": "h", "evidence_fingerprint": "0" * 64, "qualification_result_ref": "q", "criteria": {"oos": "PASS", "robustness": "PASS", "replication": "PASS", "multiplicity": "PASS", "evidence_integrity": "PASS", "provenance_integrity": "PASS"}, "numbers": {"net_ci_low_bps": 99.0, "sample_count": 100, "net_edge_bps": 99.0}, "mechanical_checks": {"a": True}}
    d = evaluate_certification(pkg, evidence_type_verified=DIRECTIONAL_TRADE_EDGE, economic_qualified=fail_q)
    assert d.criteria_results["ci_low_ge_22bps"] == "FAIL"
    assert d.criteria_results["net_gt_0"] == "FAIL"
    assert d.decision == "NOT_CERTIFIED"


def test_mu2_verdict_marks_research_scope_and_gross() -> None:
    """MU2 RED: directional CLAIMED must expose gross + research-only scope."""
    from pathlib import Path as _P
    from types import SimpleNamespace
    from sigforge.application.directional_claim import DIRECTION_LONG, build_directional_claim_measurement, build_directional_submission, evaluate_directional_claim
    from sigforge.layer7_evolution.alpha.evidence_pipeline import OosPoint
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    import tempfile
    tmp = _P(tempfile.mkdtemp())
    run = SimpleNamespace(research_run_id="a"*64, run_fingerprint="b"*64, sequence_ref=SimpleNamespace(sequence_id="c"*64, sequence_fingerprint="c"*64), research_unit_ref="H03-direct-no-unit", lock_sha256="d"*64, dataset_identity=SimpleNamespace(dataset_identity_fingerprint="e"*64), hypothesis_identity=SimpleNamespace(mapping_fingerprint="f"*64), economic_unit_version="econ-v1")
    pts = [OosPoint(ts=f"2026-01-01T{i:02d}:00:00+00:00", raw_prob=1.0, label=1, forward_return=0.01, regime="") for i in range(12)]
    ledger = EvaluationLedger(tmp / "evaluation.db")
    measured = build_directional_claim_measurement(run=run, points=pts, direction=DIRECTION_LONG, dataset_ref="d", hypothesis_id="H03", horizon_bars=6, evaluation_contract_ref="c", ledger=ledger, symbol="BTC/USDT")
    verdict = evaluate_directional_claim(build_directional_submission(measurement=measured, data_cutoff="2026-01-02T00:00:00+00:00", window_end="2026-01-02T00:00:00+00:00"), ledger)
    summary = verdict.windows[0]
    assert summary.get("claim_scope") == "RESEARCH_EXISTENCE_ONLY"
    assert summary.get("economic_truth_owner") == "ECONOMIC_QUALIFIED"
    assert "research_gross_edge_bps" in summary


def test_mu3_binder_accepts_canonical_economic_qualified() -> None:
    """MU3 RED: binder must accept EconomicQualified and skip candidate recompute."""
    import inspect
    from sigforge.application.strategy_authority import bind_certified_strategy_version
    assert "economic_qualified" in inspect.signature(bind_certified_strategy_version).parameters


def test_mu3_fail_qualified_blocks_binding_without_legacy() -> None:
    """MU3 GREEN: FAIL EconomicQualified blocks bind even when candidate looks good."""
    from decimal import Decimal
    from datetime import datetime, timezone
    from sigforge.application.strategy_authority import bind_certified_strategy_version
    from sigforge.contracts.certification_decision import CertificationDecision
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    from sigforge.contracts.economic_model import EconomicModel
    cand = FirstOrderCandidate(symbol="BTCUSDT", horizon=6, direction="long", candidate_id="h1", strategy_id="h1", model_id="m", gross_edge_bps=40.0, tca_bps=17.0, net_edge_bps=23.0, ci_low_bps=25.0, ci_high_bps=80.0, certified=True, evidence_fingerprint="a"*64, certification_decision_ref="d"*64, certification_decision_fingerprint="b"*64, liquidity_available=True, venue_feasible=True)
    dec = CertificationDecision(candidate_id="h1", research_run_id="r", hypothesis_id="h1", decision="CERTIFIED", decision_reason="t", criteria_results={"oos": "PASS", "robustness": "PASS", "replication": "PASS", "multiplicity": "PASS", "evidence_integrity": "PASS", "provenance_integrity": "PASS", "ci_low_ge_22bps": "PASS", "n_ge_50": "PASS", "net_gt_0": "PASS"}, evidence_fingerprint="a"*64, certification_rules_version="cert-v1", decision_id="d"*64, decision_fingerprint="b"*64, decision_timestamp_utc=datetime(2026, 9, 16, tzinfo=timezone.utc))
    model = EconomicModel(economic_model_id="tca-conservative-v1", economic_model_version="v1", venue="BINANCE", symbol="BTC/USDT", fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    fail_q = derive_economic_qualified(model=model, gross_edge_bps=Decimal("20"), gross_ci_low_bps=Decimal("18"), gross_ci_high_bps=Decimal("22"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    assert fail_q.verdict == "FAIL"
    from unittest.mock import patch as _patch
    with _patch("sigforge.application.strategy_authority.StrategyIntentResolver.certification_reference_valid", return_value=True):
        out = bind_certified_strategy_version(candidate=cand, certification_decision=dec, decision_store=None, economic_qualified=fail_q)
    assert out is None
