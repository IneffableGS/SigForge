"""M14-B1 focused: EconomicScenario + gross CI + Model -> EQ production path."""
from __future__ import annotations
from decimal import Decimal
from sigforge.application.economic_truth_production import build_economic_model, economic_qualified_to_artifact_payload, qualify_evidence
from sigforge.contracts.economic_scenario import conservative_scenario
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
def _evidence(**over):
    kw = dict(alpha_ref="a", hypothesis_id="h", edge_bps=30.0, gross_edge_bps=47.0, tca_bps=17.0, net_edge_bps=30.0, ci_low=28.0, ci_high=32.0, gross_ci_low_bps=45.0, gross_ci_high_bps=49.0, sample_count=60, certified=True, derivation="d", provenance={}, evidence_fingerprints={"validation_trace_id": "trace-1"}, validated_at="2026-01-01T00:00:00+00:00")
    kw.update(over)
    return AlphaEvidence(**kw)
def test_t1_valid_path_pass():
    s = conservative_scenario()
    ev = _evidence()
    m = build_economic_model(evidence=ev, scenario=s)
    assert m is not None and m.total_cost_bps == Decimal("17")
    q = qualify_evidence(evidence=ev, scenario=s, model=m, evidence_ref="trace-1", validation_scope="scope")
    assert q is not None and q.verdict == "PASS" and q.hurdle_bps == Decimal("22")
    payload = economic_qualified_to_artifact_payload(q)
    assert payload["verdict"] == "PASS" and payload["economic_model_fingerprint"] == m.economic_model_fingerprint
def test_t2_missing_scenario_not_pass():
    assert qualify_evidence(evidence=_evidence(), scenario=None) is None
def test_t3_missing_gross_ci_not_pass():
    s = conservative_scenario()
    q = qualify_evidence(evidence=_evidence(gross_ci_low_bps=None, gross_ci_high_bps=None), scenario=s, evidence_ref="trace-1")
    assert q is not None and q.verdict != "PASS"
def test_t4_below_hurdle_fail():
    s = conservative_scenario()
    q = qualify_evidence(evidence=_evidence(gross_edge_bps=20.0, gross_ci_low_bps=18.0, gross_ci_high_bps=22.0), scenario=s, evidence_ref="trace-1")
    assert q is not None and q.verdict == "FAIL"
def test_t5_edge_stats_produces_gross_ci():
    stats = _edge_stats([50.0] * 60, cost_bps=17.0, min_samples=10, min_edge_bps=22.0)
    assert stats["gross_confidence_interval"]["low"] > stats["confidence_interval"]["low"]
def test_t6_economic_sample_forbidden():
    from sigforge.contracts.economic_sample import EconomicSample
    import inspect
    from sigforge.application import economic_truth_production as prod
    src = inspect.getsource(prod)
    assert "EconomicSample" not in src
def test_t7_execution_truth_forbidden():
    s = conservative_scenario()
    bad = s.model_copy(update={"source_class": "EXECUTION_TRUTH"})
    assert build_economic_model(evidence=_evidence(), scenario=bad) is None
def test_t8_17_22_separated():
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_CONSERVATIVE_TCA_BPS, PRODUCTION_MIN_EDGE_BPS
    assert float(PRODUCTION_CONSERVATIVE_TCA_BPS) == 17.0 and float(PRODUCTION_MIN_EDGE_BPS) == 22.0
    q = qualify_evidence(evidence=_evidence(), scenario=conservative_scenario(), evidence_ref="trace-1")
    assert q is not None and q.hurdle_bps == Decimal("22")
def test_t9_no_net_to_gross_derivation():
    s = conservative_scenario()
    ev = _evidence(gross_edge_bps=None, gross_ci_low_bps=None, gross_ci_high_bps=None)
    q = qualify_evidence(evidence=ev, scenario=s, evidence_ref="trace-1")
    assert q is not None and q.verdict != "PASS"
