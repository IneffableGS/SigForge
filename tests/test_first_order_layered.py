"""Trade-path candidate eligibility follows the candidate's certification standard
(CHG-2026-11-012): cert-v2 candidates are not re-judged by the cert-v1 CI-low rule."""
from __future__ import annotations

from sigforge.contracts.first_order_candidate import FirstOrderCandidate, is_first_order_eligible


def _candidate(*, ci_low: float, net: float, rules: str = "") -> FirstOrderCandidate:
    return FirstOrderCandidate(symbol="BTCUSDT", horizon=24, direction="long", gross_edge_bps=net + 17.0, tca_bps=17.0,
                               net_edge_bps=net, ci_low_bps=ci_low, certified=True, evidence_fingerprint="a" * 64,
                               certification_rules_version=rules, liquidity_available=True, venue_feasible=True,
                               risk_approved=True, safety_approved=True, hitl_ready=True)


def test_cert_v2_candidates_use_the_per_trade_buffer():
    assert is_first_order_eligible(_candidate(ci_low=3.0, net=12.0, rules="cert-v2"), min_edge_bps=22.0)
    assert not is_first_order_eligible(_candidate(ci_low=3.0, net=4.0, rules="cert-v2"), min_edge_bps=22.0)


def test_legacy_candidates_keep_the_ci_low_rule():
    assert FirstOrderCandidate.model_fields["certification_rules_version"].default == ""
    assert not is_first_order_eligible(_candidate(ci_low=3.0, net=12.0), min_edge_bps=22.0)
    assert is_first_order_eligible(_candidate(ci_low=25.0, net=12.0), min_edge_bps=22.0)


def test_the_factory_carries_the_decision_rules_version(tmp_path):
    from sigforge.application.certified_candidate import certified_candidate_from_decision
    from tests.test_certified_candidate_factory import _decision_for, _evidence_like, _package, hex64

    package = _package(hex64("evidence"))
    decision = _decision_for(package)
    candidate = certified_candidate_from_decision(package=package, decision=decision, evidence=_evidence_like(),
                                                  symbol="BTC/USDT", direction="long")
    assert candidate is not None
    assert candidate.certification_rules_version == decision.certification_rules_version


def test_authorization_edge_check_uses_the_same_rule():
    from sigforge.application.candidate_authorization_adapter import candidate_authorization_checks

    v2 = _candidate(ci_low=3.0, net=12.0, rules="cert-v2").model_copy(update={"evidence_gate_passed": True})
    legacy = _candidate(ci_low=3.0, net=12.0).model_copy(update={"evidence_gate_passed": True})
    assert candidate_authorization_checks(v2, min_edge_bps=22.0)["measured_edge_ge_min"] is True
    assert candidate_authorization_checks(legacy, min_edge_bps=22.0)["measured_edge_ge_min"] is False
