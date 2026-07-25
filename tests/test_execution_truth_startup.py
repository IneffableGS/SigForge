"""Phase 1B — Execution Truth startup orchestrator (ETAS §3)."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.recovery.position_sync import PositionSync, RecoveryState
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup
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


def _oms(tmp_path) -> OrderManagementSystem:
    repo = Repository(tmp_path / "truth.db")
    ex = MagicMock()
    ex.fetch_position_size = MagicMock(return_value=Decimal("0"))
    ex.fills_stream = MagicMock(return_value=[])
    ex.query_order = MagicMock(return_value=None)
    return OrderManagementSystem(
        ex,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )


def test_startup_empty_exposure_truth_verified(tmp_path) -> None:
    oms = _oms(tmp_path)
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    recovery = FillRecovery(oms, oms.exchange, recovery_v0=True)
    startup = ExecutionTruthStartup(
        oms=oms,
        position_sync=sync,
        fill_recovery=recovery,
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )
    result = startup.run(configured_universe=["BTC/USDT"], venue_connected=True)
    assert result.truth_verified is True
    assert result.opens_blocked is False
    assert result.recovery_state == RecoveryState.SYNCED
    assert result.reconciliation.passed is True


def test_startup_mismatch_not_truth_verified(tmp_path) -> None:
    oms = _oms(tmp_path)
    oms.record_fill(
        fill_id="f1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.1"),
        price=Decimal("100"),
        intent_type="open_long",
    )
    oms.exchange.fetch_position_size = MagicMock(return_value=Decimal("0.2"))
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    recovery = FillRecovery(oms, oms.exchange, recovery_v0=True)
    startup = ExecutionTruthStartup(
        oms=oms,
        position_sync=sync,
        fill_recovery=recovery,
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )
    result = startup.run(configured_universe=["BTC/USDT"], venue_connected=True)
    assert result.truth_verified is False
    assert result.opens_blocked is True
    assert result.reconciliation.passed is False


def test_startup_persists_truth_state(tmp_path) -> None:
    oms = _oms(tmp_path)
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    recovery = FillRecovery(oms, oms.exchange, recovery_v0=True)
    startup = ExecutionTruthStartup(
        oms=oms,
        position_sync=sync,
        fill_recovery=recovery,
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )
    startup.run(configured_universe=["BTC/USDT"], venue_connected=True)
    loaded = oms.repository.load_execution_truth_state()
    assert loaded is not None
    assert loaded["truth_verified"] is True
    assert loaded["recovery_state"] == RecoveryState.SYNCED.value
