"""Coordinator idempotency — repeated orchestration of the same cycle must
return the same persisted decision identity without duplicate rows."""

from __future__ import annotations

from decimal import Decimal

from sigforge.application.strategy_engine.contract import StrategyAction
from tests.test_strategy_decision_coordinator_integration import (
    _foundation,
    _row_count,
    _world_n,
)
from tests.test_strategy_decision_context_integration import _truth_set


def test_repeated_orchestration_is_idempotent(tmp_path) -> None:
    world = _world_n(tmp_path, count=60)
    resolver, store, adapter = _foundation(tmp_path, world)
    eq, feas = _truth_set(world)
    from sigforge.application.strategy_decision_coordinator import (
        orchestrate_from_engine_context,
    )
    from sigforge.application.strategy_engine.contract import (
        MarketContext as MC,
        RiskContext as RC,
    )

    market = MC(
        symbol="SOL/USDT",
        timestamp=world["now"],
        regime="trending",
        liquidity_usdt=Decimal("1000000"),
    )
    risk = RC(equity_usdt=Decimal("10000"))
    kwargs = dict(
        canonical_candidate=world["candidate"],
        evidence=world["evidence"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        market=market,
        risk=risk,
        evidence_trace_id=world["trace_id"],
        evidence_identity=world["identity"],
        bound_evidence_package=world["bound"],
        research_run=world["run"],
        canonical_sequence=world["sequence"],
        evidence_ledger=world["ledger"],
        strategy_decision_store=store,
        foundation_resolver=resolver,
        canonical_adapter=adapter,
        symbol="SOL/USDT",
        authority_registry=world["registry"],
        economic_qualified=eq,
        execution_feasible=feas,
        now=world["now"],
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    first = orchestrate_from_engine_context(**kwargs)
    second = orchestrate_from_engine_context(**kwargs)
    assert first.action == StrategyAction.OPEN_LONG
    assert second.strategy_decision_id == first.strategy_decision_id
    assert _row_count(tmp_path) == 1
