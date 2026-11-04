"""The strategy binder follows the certification standard of the decision it binds
(CHG-2026-11-012): cert-v2 decisions are not re-judged by the cert-v1 CI-low rule."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

from sigforge.application.strategy_authority import bind_certified_strategy_version
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.first_order_candidate import FirstOrderCandidate


def _candidate(*, ci_low: float, net: float) -> FirstOrderCandidate:
    return FirstOrderCandidate(symbol="BTCUSDT", horizon=24, direction="long", candidate_id="h1", strategy_id="h1",
                               model_id="m", gross_edge_bps=net + 17.0, tca_bps=17.0, net_edge_bps=net,
                               ci_low_bps=ci_low, ci_high_bps=80.0, certified=True, evidence_fingerprint="a" * 64,
                               certification_decision_ref="d" * 64, certification_decision_fingerprint="b" * 64,
                               liquidity_available=True, venue_feasible=True)


def _decision(rules: str) -> CertificationDecision:
    return CertificationDecision(candidate_id="h1", research_run_id="r", hypothesis_id="h1", decision="CERTIFIED",
                                 decision_reason="t", criteria_results={"n_ge_50": "PASS"}, evidence_fingerprint="a" * 64,
                                 certification_rules_version=rules, decision_id="d" * 64, decision_fingerprint="b" * 64,
                                 decision_timestamp_utc=datetime(2026, 11, 4, tzinfo=timezone.utc))


def _bind(candidate, decision):
    with patch("sigforge.application.strategy_authority.StrategyIntentResolver.certification_reference_valid",
               return_value=True):
        return bind_certified_strategy_version(candidate=candidate, certification_decision=decision,
                                               decision_store=None, economic_qualified=None)


def test_cert_v2_binds_on_the_per_trade_buffer_not_the_ci_low():
    assert _bind(_candidate(ci_low=3.0, net=12.0), _decision("cert-v2")) is not None
    assert _bind(_candidate(ci_low=3.0, net=4.0), _decision("cert-v2")) is None  # below 22 - 17 = 5


def test_cert_v1_keeps_the_legacy_ci_low_check():
    assert _bind(_candidate(ci_low=3.0, net=12.0), _decision("cert-v1")) is None
    assert _bind(_candidate(ci_low=25.0, net=12.0), _decision("cert-v1")) is not None
