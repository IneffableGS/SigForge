"""Certification uses the layered standard (cert-v2, CHG-2026-11-012); the legacy numbers
path (cert-v1) stays byte-identical for historical recomputation."""
from __future__ import annotations

from decimal import Decimal

from sigforge.application.certification_standard import CRITERIA, LayeredEconomics, planned_order_notional_usdt
from sigforge.application.research_certification import evaluate_certification, evaluate_evidence_package
from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
from tests.certauth_helpers import canonical_substrate
from tests.test_evidence_type_certification import _package


def _layered(verdict="PASS", **override):
    criteria = {name: "PASS" for name in CRITERIA} | override
    return LayeredEconomics(criteria=criteria, cost_source="modeled", statistics={}, verdict=verdict)


def test_legacy_path_is_byte_identical():
    d = evaluate_certification(_package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE)
    assert (d.decision, d.certification_rules_version) == ("CERTIFIED", "cert-v1")
    assert d.decision_id == "15f2255bed6ed7838e06d193360dd482706b7f0e5f91bd114d3562972bd12f07"


def test_layered_pass_certifies_with_cert_v2_criteria():
    d = evaluate_certification(_package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
                               layered_economics=_layered())
    assert (d.decision, d.certification_rules_version) == ("CERTIFIED", "cert-v2")
    assert set(CRITERIA) <= set(d.criteria_results)
    assert not {"ci_low_ge_22bps", "net_gt_0"} & set(d.criteria_results)


def test_layered_fail_is_not_certified():
    d = evaluate_certification(_package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
                               layered_economics=_layered("FAIL", dsr_ge_0_95="FAIL"))
    assert d.decision == "NOT_CERTIFIED"
    assert "dsr_ge_0_95=FAIL" in d.decision_reason


def test_layered_unknown_is_not_certified():
    d = evaluate_certification(_package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
                               layered_economics=_layered("UNKNOWN", capacity_within_validated_notional="UNKNOWN"))
    assert d.decision == "NOT_CERTIFIED"


def test_authority_entry_uses_the_layered_standard(tmp_path):
    substrate = canonical_substrate(tmp_path, sample_count=2)
    d = evaluate_evidence_package(substrate.package(), **substrate.canonical_inputs())
    assert d.certification_rules_version == "cert-v2"
    assert d.decision == "NOT_CERTIFIED"
    assert d.criteria_results["n_ge_50"] == "FAIL"
    assert "ci_low_ge_22bps" not in d.criteria_results


def test_authority_entry_with_unreadable_registry_is_not_certified(tmp_path):
    substrate = canonical_substrate(tmp_path, sample_count=2)
    d = evaluate_evidence_package(substrate.package(), confirmatory_tests=None, **substrate.canonical_inputs())
    assert d.criteria_results["dsr_ge_0_95"] == "NOT_RUN"  # the layered UNKNOWN in the decision vocabulary
    assert d.decision == "NOT_CERTIFIED"


def test_planned_notional_is_the_first_live_rung_cap():
    assert planned_order_notional_usdt() == Decimal("100.0")


def test_economic_qualification_hurdle_is_non_negative_net_ci():
    from types import SimpleNamespace

    from sigforge.application.economic_truth_production import qualify_evidence
    from sigforge.contracts.economic_scenario import conservative_scenario

    evidence = SimpleNamespace(gross_edge_bps=30.0, gross_ci_low_bps=18.0, gross_ci_high_bps=45.0,
                               evidence_fingerprints={"validation_trace_id": "t1"})
    eq = qualify_evidence(evidence=evidence, scenario=conservative_scenario(), evidence_ref="t1")
    assert eq.hurdle_ref == "NET_CI_LOW_NON_NEGATIVE"
    assert eq.hurdle_bps == Decimal("0")
    # 17 bps conservative cost: net CI low 18 - 17 = 1 >= 0 passes; under the old 22 hurdle it failed
    assert eq.verdict == "PASS"
