"""DEV-09 / HD-07 R1 integration tests.

R1 (authoritative regime source, pending formal sign-off): the regime is
derived by layer2 RegimeEngineV3 from the same decision-time MarketSnapshot
(same-source provenance).  Empty snapshots fail closed instead of inheriting
the upstream default."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.strategy_decision_coordinator import (
    StrategyDecisionCoordinatorError,
    build_market_context,
    orchestrate_from_engine_context,
)
from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyRejectionReason,
)
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from tests.test_strategy_decision_coordinator_integration import (
    _foundation,
    _row_count,
    _world_n,
)
from tests.test_strategy_decision_context_integration import _truth_set

_BASE_TS = 1798900000000


def _ohlcv_snapshot(now, symbol="SOL/USDT") -> MarketSnapshot:
    bars = [
        OHLCVBar(
            timestamp=_BASE_TS + i * 3600000,
            open=100.0 + i,
            high=101.0 + i,
            low=99.0 + i,
            close=100.5 + i,
            volume=10.0,
        )
        for i in range(30)
    ]
    return MarketSnapshot(symbol=symbol, captured_at=now, ohlcv=bars)


def test_regime_derived_via_regime_engine_reaches_persistence(tmp_path) -> None:
    """R1: no explicit regime -> RegimeEngineV3 derives it from the same
    snapshot -> real engine runs -> full persistence + read-back."""
    world = _world_n(tmp_path, count=60)
    resolver, store, adapter = _foundation(tmp_path, world)
    eq, feas = _truth_set(world)
    market = build_market_context(snapshot=_ohlcv_snapshot(world["now"]))
    assert market.regime == "ranging"  # real detection output
    assert market.timestamp == world["now"]
    result = orchestrate_from_engine_context(
        canonical_candidate=world["candidate"],
        evidence=world["evidence"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        market=market,
        risk=build_market_context and __import__(
            "sigforge.application.strategy_decision_coordinator",
            fromlist=["build_risk_context_from_account"],
        ).build_risk_context_from_account(total_equity_usdt="12000", available_balance_usdt="10000"),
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
    assert result.regime == "ranging"
    assert result.strategy_decision_id
    read_back = store.find_by_id(result.strategy_decision_id)
    assert read_back.strategy_decision_id == result.strategy_decision_id


def test_empty_snapshot_without_regime_fails_closed(tmp_path) -> None:
    """No OHLCV and no explicit regime -> regime undetermined -> fail-closed
    (no upstream 'ranging' default masking)."""
    world = _world_n(tmp_path, count=60)
    resolver, store, adapter = _foundation(tmp_path, world)
    with pytest.raises(
        StrategyDecisionCoordinatorError,
        match="ENGINE_MARKET_REGIME_UNDETERMINED",
    ):
        build_market_context(
            snapshot=MarketSnapshot(
                symbol="SOL/USDT", captured_at=world["now"]
            )
        )
    assert _row_count(tmp_path) == 0


def test_derived_regime_unsupported_by_engine_fails_closed(tmp_path) -> None:
    """If detection yields an unsupported regime the engine must reject
    (fail-closed preserved for R1)."""
    world = _world_n(tmp_path, count=60)
    resolver, store, adapter = _foundation(tmp_path, world)
    eq, feas = _truth_set(world)
    # Force a detected regime the engine does not support via explicit override
    # on a snapshot that would otherwise derive 'ranging'.
    market = build_market_context(
        snapshot=_ohlcv_snapshot(world["now"]), regime="high_volatility"
    )
    assert market.regime == "high_volatility"
    result = orchestrate_from_engine_context(
        canonical_candidate=world["candidate"],
        evidence=world["evidence"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        market=market,
        risk=__import__('sigforge.application.strategy_decision_coordinator', fromlist=['build_risk_context_from_account']).build_risk_context_from_account(total_equity_usdt='12000', available_balance_usdt='10000'),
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
    assert result.action == StrategyAction.REJECT
    assert result.rejection_reason == StrategyRejectionReason.REGIME_UNSUPPORTED
    assert _row_count(tmp_path) == 0


def build_risk_context_from_account_test_helper():
    from sigforge.application.strategy_decision_coordinator import (
        build_risk_context_from_account,
    )

    return build_risk_context_from_account(equity_usdt="10000")
