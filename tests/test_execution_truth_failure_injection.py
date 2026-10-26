"""Phase 1C — Failure injection & drill-equivalent verification for Execution Truth."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.recovery.position_sync import PositionSync, RecoveryState
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup
from sigforge.layer5_execution.truth.verified import trading_opens_allowed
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


def _oms(tmp_path, *, immutable: bool = True) -> OrderManagementSystem:
    repo = Repository(tmp_path / "p1c.db")
    ex = MagicMock()
    ex.fetch_position_size = MagicMock(return_value=Decimal("0"))
    ex.fills_stream = MagicMock(return_value=[])
    ex.query_order = MagicMock(return_value=None)
    return OrderManagementSystem(
        ex,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=immutable,
    )


def _startup(oms: OrderManagementSystem, *, immutable: bool = True) -> ExecutionTruthStartup:
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    recovery = FillRecovery(oms, oms.exchange, recovery_v0=True)
    return ExecutionTruthStartup(
        oms=oms,
        position_sync=sync,
        fill_recovery=recovery,
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=immutable,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )


# --- Fill failure ---


def test_p1c_duplicate_fill_idempotent(tmp_path) -> None:
    oms = _oms(tmp_path)
    assert oms.record_fill(
        fill_id="dup-1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.1"),
        price=Decimal("100"),
        intent_type="open_long",
    )
    assert (
        oms.record_fill(
            fill_id="dup-1",
            symbol="BTC/USDT",
            side="buy",
            amount=Decimal("0.1"),
            price=Decimal("100"),
            intent_type="open_long",
        )
        is False
    )
    pos = oms.repository.get_open_position_for_symbol("BTC/USDT")
    assert pos is not None
    assert pos.size == Decimal("0.1")


def test_p1c_partial_fills_project_net_size(tmp_path) -> None:
    oms = _oms(tmp_path)
    oms.record_fill(
        fill_id="p1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.04"),
        price=Decimal("100"),
        intent_type="open_long",
    )
    oms.record_fill(
        fill_id="p2",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.06"),
        price=Decimal("101"),
        intent_type="open_long",
    )
    pos = oms.repository.get_open_position_for_symbol("BTC/USDT")
    assert pos is not None
    assert pos.size == Decimal("0.10")


def test_p1c_missing_fill_causes_drift_halt(tmp_path) -> None:
    oms = _oms(tmp_path)
    oms.record_fill(
        fill_id="only-local",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.1"),
        price=Decimal("100"),
        intent_type="open_long",
    )
    # Venue larger → missing local fill / drift
    oms.exchange.fetch_position_size = MagicMock(return_value=Decimal("0.25"))
    result = _startup(oms).run(configured_universe=["BTC/USDT"], venue_connected=True)
    assert result.truth_verified is False
    assert result.opens_blocked is True
    assert result.reconciliation.passed is False
    assert trading_opens_allowed(mode="testnet", snap=result.snapshot) is False


# --- Position / recovery failure ---


def test_p1c_position_drift_halts(tmp_path) -> None:
    oms = _oms(tmp_path)
    oms.record_fill(
        fill_id="d1",
        symbol="ETH/USDT",
        side="buy",
        amount=Decimal("1"),
        price=Decimal("2000"),
        intent_type="open_long",
    )
    oms.exchange.fetch_position_size = MagicMock(return_value=Decimal("2"))
    result = _startup(oms).run(configured_universe=["ETH/USDT"])
    assert result.recovery_state == RecoveryState.MISMATCH
    assert result.opens_blocked is True
    assert result.truth_verified is False


def test_p1c_venue_timeout_fail_closed(tmp_path) -> None:
    oms = _oms(tmp_path)
    oms.repository.save_order_status(
        order_id="o1",
        symbol="BTC/USDT",
        status=OrderStatus.SUBMITTED,
        client_order_id="c1",
    )
    # Force sync universe via configured symbol + open order
    oms.exchange.fetch_position_size = MagicMock(side_effect=TimeoutError("venue timeout"))
    result = _startup(oms).run(configured_universe=["BTC/USDT"])
    assert result.truth_verified is False
    assert result.opens_blocked is True
    assert result.error is not None


def test_p1c_fill_recovery_failure_fail_closed(tmp_path) -> None:
    oms = _oms(tmp_path)
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    recovery = FillRecovery(oms, oms.exchange, recovery_v0=True)
    recovery.recover_open_orders = MagicMock(  # type: ignore[method-assign]
        side_effect=RuntimeError("stream down")
    )
    startup = ExecutionTruthStartup(
        oms=oms,
        position_sync=sync,
        fill_recovery=recovery,
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )
    result = startup.run(configured_universe=["BTC/USDT"])
    assert result.truth_verified is False
    assert result.opens_blocked is True
    assert result.error is not None


def test_p1c_restart_persistence_blocks_until_verified(tmp_path) -> None:
    oms = _oms(tmp_path)
    oms.exchange.fetch_position_size = MagicMock(return_value=Decimal("0.2"))
    oms.record_fill(
        fill_id="r1",
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.1"),
        price=Decimal("100"),
        intent_type="open_long",
    )
    first = _startup(oms).run(configured_universe=["BTC/USDT"])
    assert first.truth_verified is False
    loaded = oms.repository.load_execution_truth_state()
    assert loaded is not None
    assert loaded["truth_verified"] is False

    # Simulate new process: new PositionSync latch + same DB
    oms2 = OrderManagementSystem(
        oms.exchange,
        RiskEngine(_limits()),
        repository=oms.repository,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    sync2 = PositionSync(oms2, recovery_v0=True, mode=TradingMode.TESTNET)
    assert sync2.opens_blocked is True  # INIT_REQUIRED on restart
    assert sync2.recovery_state == RecoveryState.INIT_REQUIRED
    persisted = oms2.repository.load_execution_truth_state()
    assert persisted["truth_verified"] is False


def test_p1c_immutable_off_cannot_truth_verify(tmp_path) -> None:
    oms = _oms(tmp_path, immutable=False)
    result = _startup(oms, immutable=False).run(configured_universe=[])
    assert result.recovery_state == RecoveryState.SYNCED
    assert result.truth_verified is False  # immutable required
    assert trading_opens_allowed(mode="testnet", snap=result.snapshot) is False


def test_p1c_wallet_fetch_mode_cannot_truth_verify(tmp_path) -> None:
    oms = _oms(tmp_path)
    startup = ExecutionTruthStartup(
        oms=oms,
        position_sync=PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET),
        fill_recovery=FillRecovery(oms, oms.exchange, recovery_v0=True),
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=True,
        position_fetch_mode="wallet",
        position_mode="net_one_way",
    )
    result = startup.run(configured_universe=[])
    assert result.truth_verified is False


def test_p1c_hedge_mode_cannot_truth_verify(tmp_path) -> None:
    oms = _oms(tmp_path)
    startup = ExecutionTruthStartup(
        oms=oms,
        position_sync=PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET),
        fill_recovery=FillRecovery(oms, oms.exchange, recovery_v0=True),
        mode=TradingMode.TESTNET,
        immutable_fills_enabled=True,
        position_fetch_mode="futures_position",
        position_mode="hedge",
    )
    result = startup.run(configured_universe=[])
    assert result.truth_verified is False
