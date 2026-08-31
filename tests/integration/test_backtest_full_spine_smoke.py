"""WP-09 T4: StrategyPort → full spine → Fake fill → Outcome (smoke).

Non-claim: not legacy pnl-backtest equivalence; not live readiness; no FT/AI.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.backtest_spine import BacktestSpineRunner
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.core.config.settings import EventSettings, ExecutionSettings, SigForgeSettings
from sigforge.core.event_bus.compat import to_envelope
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer4_decision.agents.supervisor import ExecutionSupervisorAgent
from sigforge.layer4_decision.schema import TradeDecision
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.event_store import EventQuery, SQLiteEventStore
from sigforge.persistence.repository import Repository


pytestmark = pytest.mark.m1_m5_integration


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


def _context() -> TradingContext:
    return TradingContext(
        mode=TradingMode.PAPER,
        venue="fake",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="paper_default",
        approval_policy="paper_auto",
        capital_limit=CapitalLimit(min_usdt=Decimal("100"), max_usdt=Decimal("50000")),
        allow_real_order=False,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )


def _snapshot(*, price: float = 100.0) -> MarketSnapshot:
    return MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=[
            OHLCVBar(
                timestamp=1_700_000_000_000,
                open=price,
                high=price + 1,
                low=price - 1,
                close=price,
                volume=10.0,
            )
        ],
        mark_price=price,
        captured_at=datetime.now(timezone.utc),
    )


def _decision_provider(snapshot: MarketSnapshot, context: TradingContext) -> TradeDecision:
    del context
    return TradeDecision(
        symbol=snapshot.symbol,
        action="open_long",
        confidence=0.85,
        position_size=0.05,
        stop_loss_pct=0.02,
        take_profit_pct=0.06,
        rationale="t4-full-spine-smoke",
    )


def _build_stack(tmp_path: Path, *, strategy_port_v0: bool):
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = DecisionLedger(tmp_path / "ledger.db")
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    exchange = FakeExchange(
        balance=Decimal("10000"),
        prices={"BTC/USDT": Decimal("100")},
    )
    repo = Repository(tmp_path / "oms.db")
    pipeline = ExecutionPipeline(
        exchange,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        risk_guard_v0=True,
        policy_spine_v1=True,
        mode="paper",
        trading_context=_context(),
        ledger_projector=projector,
    )

    settings = SigForgeSettings(
        execution=ExecutionSettings(
            strategy_port_v0=strategy_port_v0,
            risk_guard_v0=True,
            policy_spine_v1=True,
        ),
        event=EventSettings(
            production_event_wiring_v1=True,
            event_envelope_v2=True,
            ledger_projector_v1=True,
        ),
    )

    strategy = ExecutionSupervisorAgent(decision_provider=_decision_provider)
    runner = BacktestSpineRunner(
        strategy=strategy,
        pipeline=pipeline,
        bus=bus,
        event_store=store,
        decision_ledger=ledger,
        settings=settings,
    )
    return runner, repo, store, ledger


@pytest.mark.asyncio
async def test_backtest_full_spine_smoke_fills_and_outcome(tmp_path: Path) -> None:
    runner, repo, store, ledger = _build_stack(tmp_path, strategy_port_v0=True)
    result = await runner.run_once(_snapshot(), _context())

    assert result.intent is not None
    assert result.order is not None
    assert result.order.success is True
    assert result.filled is True
    assert result.outcome_published is True
    assert repo.count_open_positions() == 1

    corr = result.intent.correlation_id or result.intent.intent_id
    rows = await store.read(EventQuery(correlation_id=corr, event_types=("outcome",)))
    assert len(rows) >= 1
    assert ledger.has_stage(corr, "OUTCOME")


@pytest.mark.asyncio
async def test_backtest_spine_noop_when_flag_off(tmp_path: Path) -> None:
    runner, repo, store, ledger = _build_stack(tmp_path, strategy_port_v0=False)
    result = await runner.run_once(_snapshot(), _context())

    assert result.intent is None
    assert result.filled is False
    assert result.outcome_published is False
    assert repo.count_open_positions() == 0
    assert "strategy_port_v0" in (result.message or "").lower() or result.skipped
