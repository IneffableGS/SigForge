from __future__ import annotations

from sigforge.application.candidate_first_order_preflight import (
    first_order_preflight_from_candidate,
)
from sigforge.contracts.first_order_candidate import FirstOrderCandidate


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
        evidence_fingerprint="fp1",
        liquidity_available=True,
        venue_feasible=True,
        risk_approved=True,
        safety_approved=True,
        hitl_ready=True,
    )
    base.update(overrides)
    return FirstOrderCandidate(**base)


def test_first_order_preflight_blocked_without_candidate():
    verdict = first_order_preflight_from_candidate(None, min_edge_bps=22.0)
    assert verdict.passed is False
    assert "no certified executable candidate" in verdict.reason


def test_first_order_preflight_blocked_for_uncertified_candidate():
    verdict = first_order_preflight_from_candidate(
        _candidate(certified=False),
        min_edge_bps=22.0,
    )
    assert verdict.passed is False


def test_first_order_preflight_passes_for_eligible_contract():
    verdict = first_order_preflight_from_candidate(_candidate(), min_edge_bps=22.0)
    assert verdict.passed is True
    assert verdict.candidate.symbol == "BTC/USDT"
