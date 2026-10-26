"""M05 Certification Issuance - EQ canonical reference binding (RED first)."""
from __future__ import annotations

import dataclasses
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


def _pass_eq():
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
    return q


def test_m05_eq_reference_binding_required():
    """PASS verdict without EQ identity/lineage must never CERTIFY (fail-closed INVALID)."""
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE

    base = _pass_eq()
    mutations = [
        dataclasses.replace(base, economic_model_id=""),
        dataclasses.replace(base, economic_model_version=""),
        dataclasses.replace(base, economic_model_fingerprint=""),
        dataclasses.replace(base, economic_model_fingerprint="not-a-fingerprint"),
        dataclasses.replace(base, evidence_ref=""),
    ]
    for bad in mutations:
        assert bad.verdict == "PASS"
        decision = evaluate_certification(
            _package(),
            evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
            economic_qualified=bad,
        )
        assert decision.decision == "INVALID", decision.decision_reason


def test_m05_eq_valid_binding_still_certified():
    """Canonical EQ with complete identity still attests (no over-blocking)."""
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE

    decision = evaluate_certification(
        _package(),
        evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
        economic_qualified=_pass_eq(),
    )
    assert decision.decision == "CERTIFIED"
