from __future__ import annotations

from sigforge.contracts.first_order_candidate import (
    FirstOrderCandidate,
    is_first_order_eligible,
    rank_first_order_candidates,
)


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


def test_uncertified_candidate_is_not_first_order_eligible():
    assert is_first_order_eligible(_candidate(certified=False), min_edge_bps=22.0) is False


def test_certified_below_ci_threshold_is_not_first_order_eligible():
    assert (
        is_first_order_eligible(
            _candidate(ci_low_bps=21.99, certified=True),
            min_edge_bps=22.0,
        )
        is False
    )


def test_missing_risk_safety_or_hitl_blocks_first_order():
    assert is_first_order_eligible(_candidate(risk_approved=False), min_edge_bps=22.0) is False
    assert is_first_order_eligible(_candidate(safety_approved=False), min_edge_bps=22.0) is False
    assert is_first_order_eligible(_candidate(hitl_ready=False), min_edge_bps=22.0) is False


def test_all_conditions_pass_is_first_order_eligible():
    assert is_first_order_eligible(_candidate(), min_edge_bps=22.0) is True


def test_ranking_orders_by_net_edge_desc_and_excludes_uncertified():
    low = _candidate(symbol="ETH/USDT", net_edge_bps=25.0, ci_low_bps=25.0)
    high = _candidate(symbol="BTC/USDT", net_edge_bps=30.0, ci_low_bps=30.0)
    uncertified = _candidate(symbol="SOL/USDT", net_edge_bps=99.0, certified=False)
    ranked = rank_first_order_candidates(
        [low, uncertified, high],
        min_edge_bps=22.0,
    )
    assert [c.symbol for c in ranked] == ["BTC/USDT", "ETH/USDT"]
