"""Native OMS fill → live_alpha projection (WP-B2)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer7_evolution.ledger import EvaluationLedger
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


def _intent(**overrides) -> TradeIntent:
    base = dict(
        intent_id="i-native-alpha-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(
            type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05")
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="native alpha projection test",
    )
    base.update(overrides)
    return TradeIntent(**base)


def _testnet_context() -> TradingContext:
    return TradingContext(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="testnet",
        approval_policy="hitl",
        capital_limit=CapitalLimit(max_usdt=Decimal("200")),
        allow_real_order=True,
    )


def _pipeline(
    tmp_path,
    *,
    native_alpha_projection_v0: bool,
    ledger: EvaluationLedger,
) -> ExecutionPipeline:
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "native_alpha.db")
    return ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="native",
        mode="testnet",
        trading_context=_testnet_context(),
        evaluation_ledger=ledger,
        native_alpha_projection_v0=native_alpha_projection_v0,
    )


def _success_order(**overrides) -> OrderResult:
    base = dict(
        success=True,
        order_id="ord-1",
        fill_price=Decimal("100"),
        amount=Decimal("0.01"),
    )
    base.update(overrides)
    return OrderResult(**base)


def test_native_alpha_projection_flag_off_writes_nothing(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    pipe = _pipeline(tmp_path, native_alpha_projection_v0=False, ledger=ledger)
    intent = _intent()
    order = _success_order()

    pipe._record_fill(intent, order, None, trace_id="trace-1")

    assert ledger.count("live_alpha") == 0


def test_native_alpha_projection_flag_on_writes_one_row(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    pipe = _pipeline(tmp_path, native_alpha_projection_v0=True, ledger=ledger)
    intent = _intent()
    order = _success_order()

    pipe._record_fill(intent, order, None, trace_id="trace-1")

    assert ledger.count("live_alpha") == 1
    rows = ledger.by_trace("trace-1")
    live_rows = [r for r in rows if r["kind"] == "live_alpha"]
    assert len(live_rows) == 1
    payload = live_rows[0]["payload"]
    assert payload["fill_id"] == "ord-1"
    assert payload["mode"] == "testnet"
    assert payload["venue"] == "binance_testnet"
    assert payload["correlation_id"] == "trace-1"
    assert payload["outcome_id"] == "outcome-ord-1"
    assert payload["fee_usdt"] is None
    assert payload["oms_fill"] is True


def test_native_alpha_projection_writes_real_exchange_fee(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    pipe = _pipeline(tmp_path, native_alpha_projection_v0=True, ledger=ledger)
    intent = _intent()
    order = _success_order(fee_usdt=Decimal("0.0047795"))

    pipe._record_fill(intent, order, None, trace_id="trace-fee")

    rows = [r for r in ledger.by_trace("trace-fee") if r["kind"] == "live_alpha"]
    assert len(rows) == 1
    assert rows[0]["payload"]["fee_usdt"] == 0.0047795


def test_native_alpha_projection_idempotent_by_fill_id(tmp_path) -> None:
    ledger = EvaluationLedger(tmp_path / "eval.db")
    pipe = _pipeline(tmp_path, native_alpha_projection_v0=True, ledger=ledger)
    intent = _intent()
    order = _success_order()

    pipe._record_fill(intent, order, None, trace_id="trace-1")
    pipe._record_fill(intent, order, None, trace_id="trace-1")

    assert ledger.count("live_alpha") == 1


def test_native_alpha_projection_writes_regime_probability(tmp_path) -> None:
    from sigforge.layer7_evolution.alpha.native_projection import (
        project_native_outcome_to_live_alpha,
    )
    from sigforge.application.outcome import build_outcome

    ledger = EvaluationLedger(tmp_path / "eval.db")
    intent = _intent()
    order = _success_order()
    outcome = build_outcome(
        "trace-rp",
        intent,
        order,
        regime="trending",
        regime_probability={"trending": 0.7, "ranging": 0.3},
    )
    ok = project_native_outcome_to_live_alpha(
        ledger,
        outcome,
        fill_id="fill-rp-1",
        order=order,
        trading_context=_testnet_context(),
        mode="testnet",
        regime="trending",
        regime_probability=outcome.regime_probability,
    )
    assert ok is True
    rows = [r for r in ledger.by_trace("trace-rp") if r["kind"] == "live_alpha"]
    assert len(rows) == 1
    assert rows[0]["payload"]["regime_probability"] == {"trending": 0.7, "ranging": 0.3}


def test_native_alpha_projection_regime_probability_defaults_none(tmp_path) -> None:
    from sigforge.layer7_evolution.alpha.native_projection import (
        project_native_outcome_to_live_alpha,
    )
    from sigforge.application.outcome import build_outcome

    ledger = EvaluationLedger(tmp_path / "eval.db")
    intent = _intent()
    order = _success_order()
    outcome = build_outcome("trace-norp", intent, order, regime="ranging")
    ok = project_native_outcome_to_live_alpha(
        ledger,
        outcome,
        fill_id="fill-norp-1",
        order=order,
        trading_context=_testnet_context(),
        mode="testnet",
        regime="ranging",
    )
    assert ok is True
    rows = [r for r in ledger.by_trace("trace-norp") if r["kind"] == "live_alpha"]
    assert len(rows) == 1
    assert rows[0]["payload"].get("regime_probability") is None
