"""Frozen protection repair: one-way reduce payloads + OMS fail-closed."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.core.config.binance_env import BinanceEnvironment
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer5_execution.exchange.binance import BinanceExchange
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.harness import PilotHarness, PilotRuntime
from sigforge.pilot.state import PilotStateMachine


class _RecordingCcxt:
    """ccxt-like client that captures create_order payloads."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.hedge_mode = False

    def amount_to_precision(self, symbol: str, amount: float) -> str:
        return str(amount)

    def price_to_precision(self, symbol: str, price: float) -> str:
        return str(price)

    def create_order(
        self,
        symbol: str,
        order_type: str,
        side: str,
        amount: float,
        price: float | None = None,
        params: dict | None = None,
    ) -> dict:
        self.calls.append(
            {
                "symbol": symbol,
                "type": order_type,
                "side": side,
                "amount": amount,
                "price": price,
                "params": dict(params or {}),
            }
        )
        return {"id": f"ord-{len(self.calls)}", "symbol": symbol, "side": side}


def _adapter(rec: _RecordingCcxt) -> BinanceExchange:
    return BinanceExchange(
        client=rec,
        api_key="",
        api_secret="",
        testnet=True,
        market_type="future",
        environment=BinanceEnvironment.DEMO,
    )


def test_stop_loss_one_way_sends_market_stop_with_reduce_only():
    rec = _RecordingCcxt()
    ex = _adapter(rec)
    ex.create_stop_loss("SOL/USDT", "sell", Decimal("0.52"), Decimal("96.97"))
    call = rec.calls[-1]
    # Binance USDT-M market-stop: ccxt maps type=market + stopLossPrice to
    # STOP_MARKET; the adapter must express one-way reduce semantics.
    assert call["type"] == "market"
    assert call["side"] == "sell"
    assert call["params"]["reduceOnly"] is True
    assert abs(float(call["params"]["stopLossPrice"]) - 96.97) < 0.001


def test_take_profit_one_way_sends_market_stop_with_reduce_only():
    rec = _RecordingCcxt()
    ex = _adapter(rec)
    ex.create_take_profit("SOL/USDT", "sell", Decimal("0.52"), Decimal("105.97"))
    call = rec.calls[-1]
    assert call["type"] == "market"
    assert call["params"]["reduceOnly"] is True
    assert abs(float(call["params"]["takeProfitPrice"]) - 105.97) < 0.001


def test_stop_loss_hedge_mode_uses_position_side_not_reduce_only():
    rec = _RecordingCcxt()
    ex = _adapter(rec)
    ex.set_hedge_mode(True)
    ex.create_stop_loss("SOL/USDT", "sell", Decimal("0.52"), Decimal("96.97"))
    call = rec.calls[-1]
    # A sell-side reduce closes the LONG position side in hedge mode.
    assert call["params"]["positionSide"] == "LONG"
    assert "reduceOnly" not in call["params"]


def _paper_pipeline(tmp_path, exchange: FakeExchange) -> tuple[ExecutionPipeline, Repository]:
    settings = load_sigforge_settings("config/pilot")
    repo = Repository(tmp_path / "sigforge.db")
    pipeline = ExecutionPipeline(
        exchange,
        repo,
        RiskLimits(
            max_position_pct=0.10,
            max_risk_per_trade_pct=0.02,
            max_daily_loss_pct=0.03,
            max_open_positions=1,
            approval_timeout_sec=600,
            price_drift_pct=0.005,
            max_leverage=1,
            liquidation_buffer_pct=0.2,
        ),
        audit_dir=tmp_path / "audit",
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("200"),
        live_trading=False,
        execution_backend="native",
        mode="paper",
        data_dir=tmp_path,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        policy_spine_v1=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        trading_context=TradingContext(
            mode=TradingMode.PAPER,
            venue="fake",
            execution_backend=ExecutionBackend.NATIVE,
            risk_profile="pilot",
            approval_policy="hitl",
            capital_limit=CapitalLimit(
                min_usdt=Decimal("100"), max_usdt=Decimal("200")
            ),
            allow_real_order=False,
        ),
    )
    return pipeline, repo


def _harness(tmp_path, exchange: FakeExchange):
    pipeline, repo = _paper_pipeline(tmp_path, exchange)
    runtime = PilotRuntime(
        pipeline=pipeline,
        repository=repo,
        settings=load_sigforge_settings("config/pilot"),
        data_dir=Path(tmp_path),
        mode="paper",
        config_dir=Path("config/pilot"),
    )
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER, run_id="run-prot")
    return PilotHarness(
        config,
        runtime,
        consent=False,
        state=PilotStateMachine(initial=PilotPhase.P1_PAPER),
    )


def test_protection_success_records_ids_and_fill(tmp_path):
    ex = FakeExchange(
        balance=Decimal("200"),
        prices={"SOL/USDT": Decimal("150")},
        adapter_idempotency_v0=True,
    )
    harness = _harness(tmp_path, ex)
    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    proposal = harness.propose(intent)
    order = harness.confirm(proposal.approval.approval_id)
    assert order.success is True
    assert order.stop_loss_order_id is not None
    assert order.take_profit_order_id is not None
    assert harness.runtime.repository.list_fills()


def test_protection_failure_fail_closed_no_fill_recorded(tmp_path):
    ex = FakeExchange(
        balance=Decimal("200"),
        prices={"SOL/USDT": Decimal("150")},
        adapter_idempotency_v0=True,
    )
    ex.fail_stop_loss = True
    harness = _harness(tmp_path, ex)
    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    proposal = harness.propose(intent)
    order = harness.confirm(proposal.approval.approval_id)
    assert order.success is False
    assert "PROTECTION_FAILED" in order.message
    assert harness.runtime.repository.list_fills() == []
    assert (
        harness.runtime.repository.get_open_position_for_symbol("SOL/USDT") is None
    )
