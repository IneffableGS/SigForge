"""Phase AL-3.2: Capital Allocation Constraint tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.contracts.alpha_decision import AlphaDecision, AlphaDecisionStatus
from sigforge.layer7_evolution.alpha.capital_allocator import (
    CapitalAllocation,
    CapitalAllocationConfig,
    CapitalAllocationConstraint,
)


def _decision(
    *,
    strategy_id: str = "momentum",
    allocation: dict | None = None,
    risk_budget: dict | None = None,
) -> AlphaDecision:
    return AlphaDecision(
        decision_id="d1",
        strategy_id=strategy_id,
        symbol="BTC/USDT",
        direction="long",
        confidence=0.6,
        recommended_allocation=(
            allocation if allocation is not None else {"momentum": 0.6, "carry": 0.4}
        ),
        risk_budget=risk_budget or {},
        status=AlphaDecisionStatus.VALIDATED,
        timestamp=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )


def test_default_size_from_weight() -> None:
    allocation = CapitalAllocationConstraint().apply(_decision())
    assert isinstance(allocation, CapitalAllocation)
    # 0.02 * 0.6 * 1 = 0.012 -> clamped to min 0.01? No: 0.012 >= 0.01
    assert allocation.size_pct_equity == pytest.approx(0.012)
    assert allocation.leverage_cap == 1
    assert allocation.recommendation_only is True
    assert allocation.source == "alpha_capital_allocator"


def test_size_clamped_to_bounds() -> None:
    constraint = CapitalAllocationConstraint(
        config=CapitalAllocationConfig(
            min_size_pct_equity=0.01,
            max_size_pct_equity=0.10,
            default_size_pct_equity=0.20,  # would exceed max after weight 1.0
        )
    )
    allocation = constraint.apply(
        _decision(allocation={"momentum": 1.0})
    )
    assert allocation.size_pct_equity == 0.10
    low = constraint.apply(_decision(allocation={"momentum": 0.01}))
    assert low.size_pct_equity == 0.01  # 0.2*0.01=0.002 clamped up


def test_max_notional_with_equity() -> None:
    allocation = CapitalAllocationConstraint().apply(
        _decision(allocation={"momentum": 1.0}),
        equity_usdt=1000.0,
    )
    # 0.02 * 1000 * 1 = 20
    assert allocation.max_notional_usdt == pytest.approx(20.0)
    assert allocation.risk_budget["max_notional_usdt"] == pytest.approx(20.0)


def test_risk_budget_leverage_cap_respected() -> None:
    allocation = CapitalAllocationConstraint().apply(
        _decision(risk_budget={"leverage_cap": 3}),
        equity_usdt=1000.0,
    )
    assert allocation.leverage_cap == 1  # config cap wins


def test_validate_bounds() -> None:
    constraint = CapitalAllocationConstraint()
    ok = constraint.apply(_decision())
    assert constraint.validate(ok) == (True, [])
    bad = CapitalAllocation(
        decision_id="x",
        strategy_id="s",
        symbol="BTC/USDT",
        direction="long",
        size_pct_equity=0.50,
        leverage_cap=1,
    )
    valid, reasons = constraint.validate(bad)
    assert valid is False
    assert "SIZE_PCT_OUT_OF_BOUNDS" in reasons


def test_missing_strategy_weight_defaults_to_full() -> None:
    allocation = CapitalAllocationConstraint().apply(
        _decision(allocation={"carry": 1.0})
    )
    assert allocation.size_pct_equity == pytest.approx(0.02)


def test_input_not_mutated() -> None:
    decision = _decision()
    before = decision.model_dump()
    CapitalAllocationConstraint().apply(decision)
    assert decision.model_dump() == before
