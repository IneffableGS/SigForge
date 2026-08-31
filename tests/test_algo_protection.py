"""Algo/conditional protection verification + cleanup (Frozen fix)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.core.config.binance_env import BinanceEnvironment
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer5_execution.exchange.binance import BinanceExchange
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import (
    OrderManagementSystem,
    ProtectionPlacementError,
)
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.harness import PilotHarness, PilotRuntime
from sigforge.pilot.intent import build_pilot_intent
from sigforge.pilot.state import PilotStateMachine


class _AlgoCcxt:
    """Recording ccxt-like client with algo (conditional) endpoints."""

    def __init__(
        self,
        open_algos=None,
        *,
        fail_query=False,
        fail_cancel=False,
        next_ids=None,
    ):
        self.open_algos = list(open_algos or [])
        self.fail_query = fail_query
        self.fail_cancel = fail_cancel
        self.create_calls: list[dict] = []
        self.cancel_calls: list[dict] = []
        self._ids = iter(next_ids or ["algo-1", "algo-2", "algo-3"])

    def market(self, symbol: str) -> dict:
        return {"symbol": "SOL/USDT:USDT", "info": {"filters": []}}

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
        self.create_calls.append(
            {
                "type": order_type,
                "side": side,
                "amount": amount,
                "price": price,
                "params": dict(params or {}),
            }
        )
        return {
            "id": next(self._ids),
            "info": {"orderType": order_type, "algoStatus": "NEW"},
        }

    def fapiPrivateGetOpenAlgoOrders(self, params: dict) -> list[dict]:
        if self.fail_query:
            raise RuntimeError("conditional query failed")
        return list(self.open_algos)

    def fapiPrivateDeleteAlgoOrder(self, params: dict) -> dict:
        if self.fail_cancel:
            raise RuntimeError("conditional cancel failed")
        self.cancel_calls.append(dict(params))
        return {"code": 200, "msg": "ok"}


def _adapter(rec: _AlgoCcxt) -> BinanceExchange:
    return BinanceExchange(
        client=rec,
        api_key="",
        api_secret="",
        testnet=True,
        market_type="future",
        environment=BinanceEnvironment.DEMO,
    )


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.10,
        max_risk_per_trade_pct=0.02,
        max_daily_loss_pct=0.03,
        max_open_positions=1,
        approval_timeout_sec=600,
        price_drift_pct=0.005,
        max_leverage=1,
        liquidation_buffer_pct=0.2,
    )


def _oms(rec: _AlgoCcxt) -> OrderManagementSystem:
    return OrderManagementSystem(
        _adapter(rec),
        RiskEngine(_limits()),
    )


def _intent():
    cfg = PilotConfig.for_phase(PilotPhase.P1_PAPER)
    return build_pilot_intent(
        cfg,
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )


def _algo(oid, otype, side, trigger, *, reduce_only=True, position_side="BOTH"):
    return {
        "algoId": oid,
        "orderType": otype,
        "side": side,
        "triggerPrice": trigger,
        "reduceOnly": reduce_only,
        "positionSide": position_side,
        "algoStatus": "NEW",
    }


# --- adapter helpers ---


def test_fetch_open_conditional_orders_uses_algo_namespace():
    rec = _AlgoCcxt(
        open_algos=[_algo("algo-1", "STOP_MARKET", "SELL", "97.0")]
    )
    ex = _adapter(rec)
    algos = ex.fetch_open_conditional_orders("SOL/USDT")
    assert len(algos) == 1
    assert algos[0]["algoId"] == "algo-1"


def test_cancel_conditional_order_uses_algo_namespace():
    rec = _AlgoCcxt()
    ex = _adapter(rec)
    ex.cancel_conditional_order("SOL/USDT", "1")
    assert rec.cancel_calls[-1]["symbol"] == "SOLUSDT"
    assert rec.cancel_calls[-1]["algoId"] == 1


def test_hedge_reduce_close_carries_position_side_not_reduce_only():
    """Hedge-mode reduce-only close must send positionSide (not reduceOnly)."""
    rec = _AlgoCcxt()
    ex = _adapter(rec)
    ex.set_hedge_mode(True)
    ex.create_entry_order(
        "SOL/USDT", "sell", "market", Decimal("0.06"), None,
        client_order_id="close-1", reduce_only=True, position_side="LONG",
    )
    call = rec.create_calls[-1]
    assert call["params"]["positionSide"] == "LONG"
    assert "reduceOnly" not in call["params"]


# --- protection verification ---


def test_place_protection_verifies_algo_fields_happy():
    rec = _AlgoCcxt(
        open_algos=[
            _algo("algo-1", "STOP_MARKET", "SELL", "97.0"),
            _algo("algo-2", "TAKE_PROFIT_MARKET", "SELL", "106.0"),
        ]
    )
    oms = _oms(rec)
    result = oms._place_protection(_intent(), "buy", Decimal("0.52"), Decimal("100"))
    assert result["stop_loss_order_id"] == "algo-1"
    assert result["take_profit_order_id"] == "algo-2"


def test_place_protection_fails_when_algo_missing():
    rec = _AlgoCcxt(open_algos=[])
    oms = _oms(rec)
    with pytest.raises(ProtectionPlacementError):
        oms._place_protection(_intent(), "buy", Decimal("0.52"), Decimal("100"))


def test_place_protection_fails_on_field_mismatch():
    rec = _AlgoCcxt(
        open_algos=[
            _algo("algo-1", "STOP_MARKET", "SELL", "90.0"),  # wrong trigger
        ]
    )
    oms = _oms(rec)
    with pytest.raises(ProtectionPlacementError):
        oms._place_protection(_intent(), "buy", Decimal("0.52"), Decimal("100"))


def test_place_protection_fails_on_query_error():
    rec = _AlgoCcxt(
        open_algos=[_algo("algo-1", "STOP_MARKET", "SELL", "97.0")],
        fail_query=True,
    )
    oms = _oms(rec)
    with pytest.raises(ProtectionPlacementError):
        oms._place_protection(_intent(), "buy", Decimal("0.52"), Decimal("100"))


# --- close cleanup (FakeExchange) ---


def _fake() -> FakeExchange:
    return FakeExchange(
        balance=Decimal("200"),
        prices={"SOL/USDT": Decimal("150")},
        adapter_idempotency_v0=True,
    )


def _pipeline(tmp_path, exchange: FakeExchange) -> ExecutionPipeline:
    from sigforge.contracts.trading_context import (
        CapitalLimit,
        ExecutionBackend,
        TradingContext,
        TradingMode,
    )

    settings = load_sigforge_settings("config/pilot")
    repo = Repository(tmp_path / "sigforge.db")
    return ExecutionPipeline(
        exchange,
        repo,
        _limits(),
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


def _harness(tmp_path, exchange: FakeExchange) -> PilotHarness:
    pipeline = _pipeline(tmp_path, exchange)
    runtime = PilotRuntime(
        pipeline=pipeline,
        repository=pipeline.repo,
        settings=load_sigforge_settings("config/pilot"),
        data_dir=Path(tmp_path),
        mode="paper",
        config_dir=Path("config/pilot"),
    )
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER, run_id="run-algo")
    return PilotHarness(
        config,
        runtime,
        consent=False,
        state=PilotStateMachine(initial=PilotPhase.P1_PAPER),
    )


def test_close_cancels_residual_algo_protections(tmp_path):
    ex = _fake()
    harness = _harness(tmp_path, ex)
    intent = harness.build_intent(
        symbol="SOL/USDT", side="long", equity_usdt=Decimal("200")
    )
    proposal = harness.propose(intent)
    order = harness.confirm(proposal.approval.approval_id)
    assert order.stop_loss_order_id is not None
    assert order.take_profit_order_id is not None
    assert len(ex.fetch_open_conditional_orders("SOL/USDT")) == 2
    harness.exit_replay(symbol="SOL/USDT")
    assert ex.fetch_open_conditional_orders("SOL/USDT") == []
    assert ex.fetch_open_orders("SOL/USDT") == []


def test_close_cleanup_failure_not_fabricated(tmp_path):
    ex = _fake()
    harness = _harness(tmp_path, ex)
    intent = harness.build_intent(
        symbol="SOL/USDT", side="long", equity_usdt=Decimal("200")
    )
    proposal = harness.propose(intent)
    harness.confirm(proposal.approval.approval_id)
    ex.fail_conditional_cancel = True
    outcome = harness.exit_replay(symbol="SOL/USDT")
    assert getattr(outcome.order, "close_execution_verified", False) is True
    assert "ALGO_CLEANUP_FAILED" in getattr(outcome.order, "message", "")
    assert len(ex.fetch_open_conditional_orders("SOL/USDT")) == 2
