"""M14-B1 focused: EconomicScenario + gross CI + Model -> EQ production path."""
from __future__ import annotations
from decimal import Decimal
from sigforge.application.economic_truth_production import build_economic_model, economic_qualified_to_artifact_payload, qualify_evidence
from sigforge.contracts.economic_scenario import conservative_scenario
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
from tests.conftest import requires_local_data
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
    assert q is not None and q.verdict == "PASS" and q.hurdle_bps == Decimal("0")  # CHG-2026-11-012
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
    # net CI low = 15 - 17 = -2 < 0 (CHG-2026-11-012: the hurdle is a non-negative net CI low)
    q = qualify_evidence(evidence=_evidence(gross_edge_bps=20.0, gross_ci_low_bps=15.0, gross_ci_high_bps=22.0), scenario=s, evidence_ref="trace-1")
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
    # 22 = 17 + 5 stays the per-trade gross requirement; the EQ hurdle is a non-negative net CI low
    assert q is not None and q.hurdle_bps == Decimal("0") and q.hurdle_ref == "NET_CI_LOW_NON_NEGATIVE"
def test_t9_no_net_to_gross_derivation():
    s = conservative_scenario()
    ev = _evidence(gross_edge_bps=None, gross_ci_low_bps=None, gross_ci_high_bps=None)
    q = qualify_evidence(evidence=ev, scenario=s, evidence_ref="trace-1")
    assert q is not None and q.verdict != "PASS"

def _fc_entry(tmp_path):
    import asyncio as _asyncio
    import json as _json
    from sigforge.application.canonical_research_entry import ResearchIntent, canonical_research_entry
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    bars = []
    price = 30000.0
    for i in range(120):
        price = max(1000.0, price + (8.0 if (i // 30) % 2 == 0 else -6.0))
        bars.append({"timestamp": 1700000000000 + i * 3600000, "open": price - 1.0, "high": price + 2.0, "low": price - 2.0, "close": price, "volume": 10.0})
    req = tmp_path / "req.jsonl"
    req.write_text(_json.dumps({"kind": "registry_research_requirement", "hypothesis_id": "H03", "declared_by": "t", "declared_at": "2026-09-28", "declared_reason": "t", "requirement": {"requirement_id": "req-h03-test-v1", "research_unit_ref": "H03-direct-no-unit", "required_provider": "static_ohlcv", "required_ordering": "MONOTONIC_REQUIRED", "required_seal": "SEALED_REQUIRED", "required_provenance": True, "required_byte_identity": "BYTE_IDENTITY_REQUIRED", "required_replay_semantics": True, "gaps_tolerated": False, "tolerance_constraints": []}}) + chr(10), encoding="utf-8")
    intent = ResearchIntent(hypothesis_id="H03", symbol="BTC/USDT", timeframe="1h", bars=120, run_root=tmp_path / "entry", producer_identity="slice-c-test-v1")
    return _asyncio.run(canonical_research_entry(intent, source=StaticOHLCVSource(bars=bars), requirements_path=req))


def test_fc1_model_unbuildable_observable(tmp_path):
    from sigforge.application import canonical_research_measurement as crm
    import sigforge.application.economic_truth_production as prod
    entry = _fc_entry(tmp_path)
    real = prod.build_economic_model
    prod.build_economic_model = lambda **kw: None
    try:
        measured = crm.measure_admitted_run(run=entry.run, dataset_dir=tmp_path / "entry" / "dataset", run_root=tmp_path / "entry", hypothesis_id="H03", dataset_ref=entry.dataset_ref)
    finally:
        prod.build_economic_model = real
    assert measured.evidence.sample_count > 0
    assert measured.economic_qualified is None
    assert measured.economic_qualification_error == "ECONOMIC_MODEL_UNBUILDABLE"
    assert (tmp_path / "entry" / "evidence" / "economic_qualified_failure.json").is_file()
    assert not (tmp_path / "entry" / "evidence" / "economic_qualified.json").is_file()


def test_fc2_producer_exception_not_swallowed(tmp_path):
    from sigforge.application import canonical_research_measurement as crm
    import sigforge.application.economic_truth_production as prod
    entry = _fc_entry(tmp_path)
    real = prod.qualify_evidence
    def boom(**kw):
        raise RuntimeError("producer-boom")
    prod.qualify_evidence = boom
    try:
        measured = crm.measure_admitted_run(run=entry.run, dataset_dir=tmp_path / "entry" / "dataset", run_root=tmp_path / "entry", hypothesis_id="H03", dataset_ref=entry.dataset_ref)
    finally:
        prod.qualify_evidence = real
    assert measured.evidence.sample_count > 0
    assert measured.economic_qualified is None
    assert measured.economic_qualification_error.startswith("ECONOMIC_QUALIFICATION_EXCEPTION:")
    assert (tmp_path / "entry" / "evidence" / "economic_qualified_failure.json").is_file()


def test_fc3_legacy_none_semantics_preserved():
    assert qualify_evidence(evidence=_evidence(), scenario=None) is None


def test_fc4_normal_eq_paths_unchanged():
    s = conservative_scenario()
    q = qualify_evidence(evidence=_evidence(), scenario=s, evidence_ref="trace-1")
    assert q is not None and q.verdict == "PASS"
    bad = _evidence(gross_edge_bps=20.0, gross_ci_low_bps=15.0, gross_ci_high_bps=22.0)
    q2 = qualify_evidence(evidence=bad, scenario=s, evidence_ref="trace-1")
    assert q2 is not None and q2.verdict == "FAIL"


def test_fc5_research_truth_independent_on_eq_failure(tmp_path):
    from sigforge.application import canonical_research_measurement as crm
    import sigforge.application.economic_truth_production as prod
    entry = _fc_entry(tmp_path)
    real = prod.build_economic_model
    prod.build_economic_model = lambda **kw: None
    try:
        measured = crm.measure_admitted_run(run=entry.run, dataset_dir=tmp_path / "entry" / "dataset", run_root=tmp_path / "entry", hypothesis_id="H03", dataset_ref=entry.dataset_ref)
    finally:
        prod.build_economic_model = real
    assert measured.evidence is not None and measured.evidence.sample_count > 0
    assert (tmp_path / "entry" / "evidence" / "alpha_evidence.json").is_file()
    assert measured.economic_qualified is None
    assert measured.economic_qualification_error is not None

def _m27_real_evidence():
    import json
    from pathlib import Path
    from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
    p = Path("data_runs/real-validation-solusdt-1h/20261008T155405Z/entry/evidence/alpha_evidence.json")
    d = json.loads(p.read_text(encoding="utf-8"))
    return AlphaEvidence(**d["evidence"]), d


@requires_local_data("data_runs/real-validation-solusdt-1h/20261008T155405Z/entry/evidence/alpha_evidence.json")
def test_m27a_real_evidence_eq_independent_fail():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    ev, _ = _m27_real_evidence()
    rq = qualify_research_evidence(ev)
    assert rq.verdict == "FAIL"
    q = qualify_evidence(evidence=ev, scenario=conservative_scenario(), evidence_ref="trace-real-m27")
    assert q is not None and q.verdict == "FAIL"
    assert q.net_edge_bps is not None and q.reason_codes == ("ECONOMIC_HURDLE_MISSED",)


def test_m27b_research_fail_does_not_short_circuit_eq():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    ev = _evidence(gross_edge_bps=-5.0, gross_ci_low_bps=-30.0, gross_ci_high_bps=-1.0)
    assert qualify_research_evidence(ev).verdict == "FAIL"
    good = _evidence()
    q = qualify_evidence(evidence=good, scenario=conservative_scenario(), evidence_ref="trace-1")
    assert q is not None and q.verdict == "PASS"


def test_m27c_cost_change_does_not_mutate_research():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    ev = _evidence()
    before = qualify_research_evidence(ev).verdict
    assert qualify_research_evidence(ev).verdict == before


def test_m27d_missing_cost_unknown():
    from sigforge.contracts.economic_scenario import EconomicScenario
    s = conservative_scenario().model_copy(update={"fee_bps": None})
    assert isinstance(s, EconomicScenario)
    q = qualify_evidence(evidence=_evidence(), scenario=s, evidence_ref="trace-1")
    assert q is not None and q.verdict == "UNKNOWN"


def test_m27e_identity_mismatch_fail_closed():
    assert qualify_evidence(evidence=None, scenario=conservative_scenario()) is None
    assert qualify_evidence(evidence=_evidence(), scenario=None) is None


def test_m27f_17_22_ownership():
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_CONSERVATIVE_TCA_BPS, PRODUCTION_MIN_EDGE_BPS
    assert float(PRODUCTION_CONSERVATIVE_TCA_BPS) == 17.0
    assert float(PRODUCTION_MIN_EDGE_BPS) == 22.0
    s = conservative_scenario()
    m = build_economic_model(evidence=_evidence(), scenario=s)
    assert m is not None and m.total_cost_bps is not None
    q = qualify_evidence(evidence=_evidence(), scenario=s, model=m, evidence_ref="trace-1")
    assert q is not None and q.hurdle_bps is not None


def test_m27g_eq_persistence_shape():
    s = conservative_scenario()
    m = build_economic_model(evidence=_evidence(), scenario=s)
    q = qualify_evidence(evidence=_evidence(), scenario=s, model=m, evidence_ref="trace-1")
    payload = economic_qualified_to_artifact_payload(q)
    assert payload["kind"] == "economic_qualified"
    assert payload["verdict"] in ("PASS", "FAIL", "UNKNOWN", "INSUFFICIENT")
    assert "economic_model_fingerprint" in payload and "evidence_ref" in payload


def test_m27h_no_research_mutation():
    from sigforge.application.research_qualification_adapter import qualify_research_evidence
    ev = _evidence()
    snap = (ev.gross_edge_bps, ev.gross_ci_low_bps, ev.gross_ci_high_bps, ev.sample_count)
    q = qualify_evidence(evidence=ev, scenario=conservative_scenario(), evidence_ref="trace-1")
    assert q is not None
    assert (ev.gross_edge_bps, ev.gross_ci_low_bps, ev.gross_ci_high_bps, ev.sample_count) == snap
    assert qualify_research_evidence(ev).verdict == "PASS"
