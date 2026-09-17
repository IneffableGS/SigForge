from __future__ import annotations

from sigforge.application.candidate_authorization_adapter import (
    candidate_authorization_checks,
    evaluate_authorization_with_candidate,
)
from sigforge.application.first_order_authorization import REQUIRED_KEYS
from sigforge.contracts.first_order_candidate import FirstOrderCandidate


def _operational_checks() -> dict[str, bool]:
    return {key: True for key in REQUIRED_KEYS}


def _candidate(**overrides) -> FirstOrderCandidate:
    base = dict(
        symbol="BTC/USDT",
        horizon=6,
        direction="long",
        strategy_id="s1",
        model_id="m1",
        gross_edge_bps=39.0,
        tca_bps=17.0,
        net_edge_bps=22.0,
        ci_low_bps=22.0,
        ci_high_bps=22.0,
        certified=True,
        evidence_gate_passed=True,
        evidence_fingerprint="fp1",
        liquidity_available=True,
        venue_feasible=True,
        risk_approved=True,
        safety_approved=True,
        hitl_ready=True,
    )
    base.update(overrides)
    return FirstOrderCandidate(**base)


def test_no_candidate_blocks_existing_authorization():
    result = evaluate_authorization_with_candidate(
        None,
        min_edge_bps=22.0,
        operational_checks=_operational_checks(),
    )
    assert result.verdict == "NOT_READY"
    assert any("measured_edge_valid" in reason for reason in result.reasons)


def test_uncertified_candidate_blocks_existing_authorization():
    result = evaluate_authorization_with_candidate(
        _candidate(certified=False),
        min_edge_bps=22.0,
        operational_checks=_operational_checks(),
    )
    assert result.verdict == "NOT_READY"
    assert any("measured_edge_valid" in reason for reason in result.reasons)


def test_eligible_contract_compat_with_existing_authorization():
    # Contract compatibility only; this is not production evidence.
    result = evaluate_authorization_with_candidate(
        _candidate(),
        min_edge_bps=22.0,
        operational_checks=_operational_checks(),
    )
    assert result.verdict == "READY"


def test_candidate_checks_do_not_override_operational_authority():
    checks = candidate_authorization_checks(_candidate(), min_edge_bps=22.0)
    assert "alpha_authority_enhance_active" not in checks
