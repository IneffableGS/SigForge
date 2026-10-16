"""DEV-09 real-context integration (HD-07/08/09 Plan A adaptations).

Evidence class: B — local isolated integration using the REAL application
contract types (MarketSnapshot / account-balance interface / RiskContext)
with synthetic values.  Not real-source (C) or production (D) evidence.

Regime authority source remains an open HD-07 item: regime is supplied as an
explicit test input and the no-regime rejection path is asserted.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.strategy_decision_coordinator import (
    StrategyDecisionCoordinatorError,
    build_risk_context_from_account,
    build_market_context,
    orchestrate_from_engine_context,
)
from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyRejectionReason,
)
from sigforge.layer1_data.models import MarketSnapshot
from tests.test_strategy_decision_coordinator_integration import (
    _foundation,
    _world_n,
)


def _snapshot(now) -> MarketSnapshot:
    return MarketSnapshot(symbol="SOL/USDT", captured_at=now, funding_rate=0.0001)


def _account() -> SimpleNamespace:
    """The EXISTING account-balance interface contract: free vs total are
    distinct facts (HD-08: free is never an implicit total substitute)."""
    return SimpleNamespace(
        fetch_balance_usdt=lambda: "10000",
        fetch_total_balance_usdt=lambda: "12000",
    )


def test_real_contract_context_reaches_persistence(tmp_path) -> None:
    world = _world_n(tmp_path, count=60)
    resolver, store, adapter = _foundation(tmp_path, world)
    eq, feas = None, None
    from tests.test_strategy_decision_context_integration import _truth_set

    eq, feas = _truth_set(world)
    market = build_market_context(snapshot=_snapshot(world["now"]), regime="trending")
    account = _account()
    risk = build_risk_context_from_account(
        total_equity_usdt=account.fetch_total_balance_usdt(),
        available_balance_usdt=account.fetch_balance_usdt(),
    )
    result = orchestrate_from_engine_context(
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
    assert result.action == StrategyAction.OPEN_LONG
    assert result.strategy_decision_id
    read_back = store.find_by_id(result.strategy_decision_id)
    assert read_back.strategy_decision_id == result.strategy_decision_id
    path = tmp_path / "strategy_decisions.jsonl"
    assert path.is_file()


def test_account_equity_unknown_fails_closed(tmp_path) -> None:
    world = _world_n(tmp_path, count=60)
    resolver, store, adapter = _foundation(tmp_path, world)
    from tests.test_strategy_decision_context_integration import _truth_set

    eq, feas = _truth_set(world)
    with pytest.raises(
        StrategyDecisionCoordinatorError,
        match="ENGINE_RISK_TOTAL_EQUITY_UNKNOWN",
    ):
        build_risk_context_from_account(total_equity_usdt=None)
    market = build_market_context(snapshot=_snapshot(world["now"]), regime="trending")
    # missing RiskContext object fails closed at the coordinator boundary
    with pytest.raises(StrategyDecisionCoordinatorError, match="ENGINE_CONTEXT_MISSING"):
        orchestrate_from_engine_context(
            canonical_candidate=world["candidate"],
            evidence=world["evidence"],
            certification_decision=world["certification"],
            strategy_definition=world["definition"],
            market=market,
            risk=None,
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
        )
    assert not (tmp_path / "strategy_decisions.jsonl").exists()


def test_symbol_mismatch_rejected_by_real_engine(tmp_path) -> None:
    world = _world_n(tmp_path, count=60)
    resolver, store, adapter = _foundation(tmp_path, world)
    from tests.test_strategy_decision_context_integration import _truth_set

    eq, feas = _truth_set(world)
    market = build_market_context(
        snapshot=MarketSnapshot(symbol="BTC/USDT", captured_at=world["now"]),
        regime="trending",
    )
    risk = build_risk_context_from_account(
        total_equity_usdt="12000",
        available_balance_usdt="10000",
    )
    result = orchestrate_from_engine_context(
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
        symbol="BTC/USDT",
        authority_registry=world["registry"],
        economic_qualified=eq,
        execution_feasible=feas,
        now=world["now"],
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    assert result.action == StrategyAction.REJECT
    assert "scope" in (result.decision_reason or "") or "BTC/USDT" in (result.decision_reason or "")
    assert not (tmp_path / "strategy_decisions.jsonl").exists()


def test_regime_undetermined_fails_closed_without_ohlcv(tmp_path) -> None:
    """R1 fail-closed (HD-07): a snapshot without OHLCV and no explicit
    regime cannot yield a determined regime -- the adapter raises instead of
    inheriting any upstream default.  Zero persistence."""
    world = _world_n(tmp_path, count=60)
    with pytest.raises(
        StrategyDecisionCoordinatorError,
        match="ENGINE_MARKET_REGIME_UNDETERMINED",
    ):
        build_market_context(snapshot=_snapshot(world['now']))
    assert not (tmp_path / 'strategy_decisions.jsonl').exists()