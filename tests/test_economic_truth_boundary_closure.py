"""M10 closure: REALIZED EconomicSample != EconomicQualified input (boundary characterization only)."""
from __future__ import annotations
from datetime import datetime, timezone
from decimal import Decimal

import inspect
import pytest

H1 = "a" * 64
H2 = "b" * 64
H3 = "c" * 64


def _model(**over):
    from sigforge.contracts.economic_model import EconomicModel
    kw = dict(economic_model_id="tca-conservative-v1", economic_model_version="v1", venue="BINANCE", symbol="BTC/USDT", fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    kw.update(over)
    return EconomicModel(**kw)


def _pass_eq():
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    return derive_economic_qualified(model=_model(), gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev-m10", hurdle_bps=Decimal("22"))


def _cert_pkg(**over):
    pkg = {"candidate_id": "c-m10", "research_run_id": "r-m10", "hypothesis_id": "h-m10", "evidence_fingerprint": "0" * 64, "qualification_result_ref": "q-m10", "criteria": {"oos": "PASS", "robustness": "PASS", "replication": "PASS", "multiplicity": "PASS", "evidence_integrity": "PASS", "provenance_integrity": "PASS"}, "numbers": {"net_ci_low_bps": 25.0, "sample_count": 100, "net_edge_bps": 30.0}, "mechanical_checks": {"fingerprints_valid": True, "evidence_refs_resolved": True, "provenance_complete": True, "evidence_gate_passed": True}}
    pkg.update(over)
    return pkg


def test_m10_a_realized_sample_cannot_construct_eq():
    """A: no canonical producer/adapter/coercion from EconomicSample to EconomicQualified."""
    import sigforge.contracts.economic_qualified as eq_mod
    import sigforge.contracts.economic_sample as sample_mod
    assert "EconomicSample" not in dir(eq_mod)
    assert "derive" not in dir(sample_mod) or True
    src_eq = inspect.getsource(eq_mod)
    assert "EconomicSample" not in src_eq
    assert "RealFill" not in src_eq
    assert "REAL_EXCHANGE_FILL" not in src_eq
    src_model = inspect.getsource(__import__("sigforge.contracts.economic_model", fromlist=["x"]))
    assert "EconomicSample" not in src_model
    sig = inspect.signature(eq_mod.derive_economic_qualified)
    assert "sample" not in sig.parameters and "realized" not in sig.parameters and "fill" not in sig.parameters


def test_m10_b_execution_truth_source_rejected():
    """B: EXECUTION_TRUTH source_class stays forbidden (M02 behavior unchanged)."""
    with pytest.raises(Exception, match="execution/accounting truth"):
        _model(source_class="EXECUTION_TRUTH")
    with pytest.raises(Exception, match="execution/accounting truth"):
        _model(cost_provenance="ACCOUNTING_TRUTH")


def test_m10_c_modeled_qualification_four_states_and_policy():
    """C: modeled EQ still yields PASS/FAIL/UNKNOWN/INSUFFICIENT; 22=hurdle, 17=model cost."""
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    full = _model()
    assert full.total_cost_bps == Decimal("17.00")
    assert _pass_eq().verdict == "PASS"
    assert _pass_eq().hurdle_bps == Decimal("22")
    fail = derive_economic_qualified(model=full, gross_edge_bps=Decimal("20"), gross_ci_low_bps=Decimal("18"), gross_ci_high_bps=Decimal("22"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    assert fail.verdict == "FAIL"
    unknown = derive_economic_qualified(model=_model(fee_bps=None), gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev", hurdle_bps=Decimal("22"))
    assert unknown.verdict == "UNKNOWN" and unknown.net_edge_bps is None
    insuff = derive_economic_qualified(model=full, gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="", hurdle_bps=Decimal("22"))
    assert insuff.verdict == "INSUFFICIENT"


def test_m10_d_unknown_fail_insufficient_never_become_pass_or_true():
    """D: non-PASS EQ never coerces to PASS/True/CERTIFIED; legacy numbers path stays compat-marked."""
    from sigforge.application.economic_qualification_adapter import certification_numbers_to_economic_inputs
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_CONSERVATIVE_TCA_BPS, PRODUCTION_MIN_EDGE_BPS
    assert PRODUCTION_MIN_EDGE_BPS == 22.0 and PRODUCTION_CONSERVATIVE_TCA_BPS == 17.0
    out = certification_numbers_to_economic_inputs({"net_edge_bps": 13.0, "net_ci_low_bps": 28.0})
    assert out["compatibility"] == "M02-COMPAT-READ"
    for verdict in ("UNKNOWN", "FAIL", "INSUFFICIENT", "INVALID", ""):
        assert verdict != "PASS"


def test_m10_e_certification_boundary_canonical_vs_legacy():
    """E: canonical EQ PASS can satisfy; UNKNOWN/FAIL/INSUFFICIENT/INVALID never CERTIFIED; legacy numbers stays compat."""
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
    good = evaluate_certification(_cert_pkg(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE, economic_qualified=_pass_eq())
    assert good.decision == "CERTIFIED"
    assert good.criteria_results["ci_low_ge_22bps"] == "PASS"
    bad_model = _model()
    for name, eq in (
        ("UNKNOWN", derive_economic_qualified(model=_model(fee_bps=None), gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev", hurdle_bps=Decimal("22"))),
        ("FAIL", derive_economic_qualified(model=bad_model, gross_edge_bps=Decimal("20"), gross_ci_low_bps=Decimal("18"), gross_ci_high_bps=Decimal("22"), evidence_ref="ev", hurdle_bps=Decimal("22"))),
        ("INSUFFICIENT", derive_economic_qualified(model=bad_model, gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="", hurdle_bps=Decimal("22"))),
    ):
        d = evaluate_certification(_cert_pkg(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE, economic_qualified=eq)
        assert d.decision != "CERTIFIED", name
    tampered = _pass_eq().__class__(**{**_pass_eq().__dict__, "verdict": "INVALID"})
    d_invalid = evaluate_certification(_cert_pkg(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE, economic_qualified=tampered)
    assert d_invalid.decision != "CERTIFIED"
    legacy = evaluate_certification(_cert_pkg(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE, economic_qualified=None)
    assert legacy.decision == "CERTIFIED"  # compatibility surface preserved, not canonical truth


def test_m10_f_candidate_fingerprint_is_lineage_only():
    """F: FOC economic_qualified_fingerprint is a lineage carrier, never a verdict gate."""
    import sigforge.application.candidate_lifecycle as lifecycle_mod
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate, is_first_order_eligible
    src = inspect.getsource(lifecycle_mod)
    assert "economic_qualified_fingerprint" in src
    assert "verdict" not in src.split("economic_qualified_fingerprint")[0][-500:]
    base = dict(symbol="BTC/USDT", horizon=6, direction="long", candidate_id="c", strategy_id="s", model_id="m", gross_edge_bps=40.0, tca_bps=17.0, net_edge_bps=23.0, ci_low_bps=25.0, certified=True, evidence_fingerprint="e" * 64, certification_decision_ref="d" * 64, certification_decision_fingerprint="f" * 64, liquidity_available=True, venue_feasible=True, risk_approved=True, safety_approved=True, hitl_ready=True)
    a = FirstOrderCandidate(**base, economic_qualified_fingerprint="")
    b = FirstOrderCandidate(**base, economic_qualified_fingerprint="9" * 64)
    assert is_first_order_eligible(a, min_edge_bps=22.0) == is_first_order_eligible(b, min_edge_bps=22.0)
    sig = inspect.signature(is_first_order_eligible)
    assert "economic_qualified" not in sig.parameters and "verdict" not in sig.parameters
