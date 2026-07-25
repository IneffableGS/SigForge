"""Phase 1B — RiskGuard blocks opens when Truth Verified is false."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.position_sync import PositionSync, RecoveryState
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="i-truth-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
        leverage=1,
    )


def _ctx() -> TradingContext:
    return TradingContext(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="testnet_default",
        approval_policy="hitl",
        capital_limit=CapitalLimit(min_usdt=Decimal("100"), max_usdt=Decimal("50000")),
        allow_real_order=True,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )


def _risk_ctx() -> RiskContext:
    return RiskContext(
        equity_usdt=Decimal("1000"),
        current_price=Decimal("100"),
        open_position_count=0,
        daily_pnl_pct=Decimal("0"),
    )


def test_risk_guard_blocks_when_sync_clear_but_truth_not_verified(tmp_path) -> None:
    """Stale/missing Truth Verified must fail-closed even if sync latch cleared."""
    repo = Repository(tmp_path / "g.db")
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": false, "opens_blocked": false, "recovery_state": "synced"}',
    )
    from sigforge.layer5_execution.safety import SafetyStateMachine

    SafetyStateMachine(repo)
    oms = OrderManagementSystem(
        MagicMock(),
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    sync.clear_open_block()
    sync._recovery_state = RecoveryState.SYNCED  # noqa: SLF001
    guard = RiskGuard(
        RiskEngine(_limits()),
        recovery_v0=True,
        position_sync=sync,
        repository=repo,
    )
    result = guard.pre(_intent(), _risk_ctx(), trading_context=_ctx())
    assert result.passed is False
    assert any("TRUTH" in r or "truth" in r.lower() for r in result.reasons)


def test_risk_guard_allows_open_when_truth_verified_and_sync_clear(tmp_path) -> None:
    repo = Repository(tmp_path / "g2.db")
    repo.save_execution_truth_state(
        type(
            "R",
            (),
            {
                "truth_verified": True,
                "opens_blocked": False,
                "recovery_state": RecoveryState.SYNCED,
                "reconciliation": type("C", (), {"passed": True, "sev1_count": 0})(),
                "recover_count": 0,
                "symbols_synced": (),
                "error": None,
            },
        )()
    )
    from sigforge.layer5_execution.safety import SafetyStateMachine

    SafetyStateMachine(repo)  # persist Safety NORMAL for Trading Safety Gate
    oms = OrderManagementSystem(
        MagicMock(),
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    sync.clear_open_block()
    sync._recovery_state = RecoveryState.SYNCED  # noqa: SLF001
    guard = RiskGuard(
        RiskEngine(_limits()),
        recovery_v0=True,
        position_sync=sync,
        repository=repo,
    )
    result = guard.pre(_intent(), _risk_ctx(), trading_context=_ctx())
    assert result.passed is True
