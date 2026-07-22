"""WP-08 T5: Position sync mismatch alerts and blocks opens on testnet/live."""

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
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.position_sync import PositionSync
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


def _intent(intent_type: IntentType = IntentType.OPEN_LONG) -> TradeIntent:
    return TradeIntent(
        intent_id="i-sync-1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05"))
        if intent_type != IntentType.CLOSE
        else None,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
        leverage=1,
    )


def _trading_context(**overrides) -> TradingContext:
    base = dict(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="testnet_default",
        approval_policy="hitl",
        capital_limit=CapitalLimit(
            min_usdt=Decimal("100"), max_usdt=Decimal("50000")
        ),
        allow_real_order=True,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


def _oms_with_position(tmp_path, *, size: Decimal = Decimal("0.1")):
    repo = Repository(tmp_path / "sync.db")
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    oms = OrderManagementSystem(
        ex,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    oms.record_fill(
        fill_id="f-sync-1",
        symbol="BTC/USDT",
        side="buy",
        amount=size,
        price=Decimal("100"),
        intent_type="open_long",
    )
    return oms, repo, ex


def test_position_sync_match_does_not_block(tmp_path) -> None:
    oms, _repo, _ex = _oms_with_position(tmp_path, size=Decimal("0.1"))
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    result = sync.sync(
        "BTC/USDT",
        venue_size=Decimal("0.1"),
        mode=TradingMode.TESTNET,
    )
    assert result.matched is True
    assert result.opens_blocked is False
    assert sync.opens_blocked is False
    assert result.alert is None


def test_position_sync_mismatch_alerts_and_blocks_testnet_live(tmp_path) -> None:
    oms, repo, _ex = _oms_with_position(tmp_path, size=Decimal("0.1"))
    oms.record_fill = MagicMock(wraps=oms.record_fill)
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)

    result = sync.sync(
        "BTC/USDT",
        venue_size=Decimal("0.25"),
        mode=TradingMode.TESTNET,
    )
    assert result.matched is False
    assert result.opens_blocked is True
    assert sync.opens_blocked is True
    assert result.alert is not None
    assert "mismatch" in result.alert.lower() or "position" in result.alert.lower()
    # Must not invent fills to reconcile
    assert oms.record_fill.call_count == 0
    assert len(repo.list_fills()) == 1

    live = sync.sync(
        "BTC/USDT",
        venue_size=Decimal("0.25"),
        mode=TradingMode.LIVE,
    )
    assert live.opens_blocked is True


def test_position_sync_mismatch_on_paper_alerts_but_does_not_block(tmp_path) -> None:
    oms, _repo, _ex = _oms_with_position(tmp_path, size=Decimal("0.1"))
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.PAPER)
    result = sync.sync(
        "BTC/USDT",
        venue_size=Decimal("0.0"),
        mode=TradingMode.PAPER,
    )
    assert result.matched is False
    assert result.alert is not None
    assert result.opens_blocked is False
    assert sync.opens_blocked is False


def test_position_sync_flag_off_never_blocks(tmp_path) -> None:
    oms, _repo, _ex = _oms_with_position(tmp_path, size=Decimal("0.1"))
    sync = PositionSync(oms, recovery_v0=False)
    result = sync.sync(
        "BTC/USDT",
        venue_size=Decimal("9.9"),
        mode=TradingMode.LIVE,
    )
    assert result.matched is True  # inactive path treats as non-blocking no-op
    assert result.opens_blocked is False
    assert sync.opens_blocked is False


def test_risk_guard_blocks_opens_when_position_sync_blocked(tmp_path) -> None:
    oms, _repo, _ex = _oms_with_position(tmp_path, size=Decimal("0.1"))
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    sync.sync(
        "BTC/USDT",
        venue_size=Decimal("0.5"),
        mode=TradingMode.TESTNET,
    )
    guard = RiskGuard(
        RiskEngine(_limits()),
        recovery_v0=True,
        position_sync=sync,
    )
    ctx = RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100"))
    tc = _trading_context(mode=TradingMode.TESTNET)
    pre = guard.pre(_intent(IntentType.OPEN_LONG), ctx, trading_context=tc)
    assert pre.passed is False
    assert any("POSITION_SYNC" in r for r in pre.reasons)

    close = guard.pre(_intent(IntentType.CLOSE), ctx, trading_context=tc)
    assert close.passed is True or not any("POSITION_SYNC" in r for r in close.reasons)


def test_position_sync_rematch_clears_open_block_for_risk_guard(tmp_path) -> None:
    """Mismatch latches opens_blocked; rematch must clear so RiskGuard allows opens."""
    oms, _repo, _ex = _oms_with_position(tmp_path, size=Decimal("0.1"))
    sync = PositionSync(oms, recovery_v0=True, mode=TradingMode.TESTNET)
    guard = RiskGuard(
        RiskEngine(_limits()),
        recovery_v0=True,
        position_sync=sync,
    )
    ctx = RiskContext(equity_usdt=Decimal("300"), current_price=Decimal("100"))
    tc = _trading_context(mode=TradingMode.TESTNET)

    mismatch = sync.sync(
        "BTC/USDT",
        venue_size=Decimal("0.5"),
        mode=TradingMode.TESTNET,
    )
    assert mismatch.matched is False
    assert sync.opens_blocked is True
    blocked = guard.pre(_intent(IntentType.OPEN_LONG), ctx, trading_context=tc)
    assert blocked.passed is False
    assert any("POSITION_SYNC" in r for r in blocked.reasons)

    rematch = sync.sync(
        "BTC/USDT",
        venue_size=Decimal("0.1"),
        mode=TradingMode.TESTNET,
    )
    assert rematch.matched is True
    assert rematch.opens_blocked is False
    assert sync.opens_blocked is False

    allowed = guard.pre(_intent(IntentType.OPEN_LONG), ctx, trading_context=tc)
    assert allowed.passed is True
    assert not any("POSITION_SYNC" in r for r in allowed.reasons)
