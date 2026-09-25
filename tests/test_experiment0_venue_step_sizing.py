"""Experiment 0 — venue step-size safety (final live readiness sprint).

Proves, against the frozen OMS entry path (``layer5_execution/oms.py
::_execute_open`` -> ``compute_order_amount`` -> ``amount_to_precision_ceil``),
that the executable quantity cannot push the position notional above the
declared 50 USDT cap once the venue step is applied.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.core.config.center import ConfigCenter
from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.live_driver import (
    ExperimentLiveDriver,
    ExperimentLiveGuard,
)
from sigforge.experiments.sizing import (
    EXPERIMENT_PRICE_DRIFT_PCT,
    OMS_AMOUNT_QUANTUM,
    align_order_to_venue_step,
    resolve_venue_min_notional,
    resolve_venue_step,
)
from sigforge.experiments.store import ExperimentalStore
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.risk.risk_rules import (
    RiskRuleConfig,
    RiskVerdict,
    evaluate_risk,
)
from sigforge.layer5_execution.risk_state.snapshot import RiskSnapshot
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context

CAP = Decimal("50")
MARGIN_CAP = Decimal("10")
EXP0_PROFILE = "config/research/experiment0"


class StepVenueExchange(FakeExchange):
    """FakeExchange + the real venue LOT_SIZE semantics.

    ``amount_to_precision_ceil`` mirrors ``BinanceExchange``: round UP to the
    venue step (``market.precision.amount`` / ``stepSize``).
    """

    def __init__(
        self,
        *,
        step: Decimal,
        min_notional: Decimal | None = None,
        min_qty: Decimal | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._step = Decimal(step)
        self._min_notional = min_notional
        self._min_qty = min_qty
        self.entry_amounts: list[Decimal] = []

    def market_filters(self, symbol: str) -> dict:
        return {
            "min_qty": None if self._min_qty is None else str(self._min_qty),
            "step_size": str(self._step),
            "min_notional": (
                None if self._min_notional is None else str(self._min_notional)
            ),
            "market_symbol": symbol,
        }

    def amount_to_precision_ceil(self, symbol: str, amount: Decimal) -> Decimal:
        value = Decimal(str(amount))
        return (value / self._step).to_integral_value(rounding=ROUND_CEILING) * self._step

    def amount_to_precision(self, symbol: str, amount: Decimal) -> Decimal:
        return (Decimal(str(amount)) / self._step).to_integral_value() * self._step

    def create_entry_order(self, symbol, side, order_type, amount, price=None, client_order_id=None, **kwargs):
        self.entry_amounts.append(Decimal(str(amount)))
        return super().create_entry_order(
            symbol, side, order_type, amount, price, client_order_id, **kwargs
        )


def _definition() -> ExperimentalStrategyDefinition:
    return ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )


def _decision(definition: ExperimentalStrategyDefinition) -> ExperimentalStrategyDecision:
    return ExperimentalStrategyDecision(
        experiment_id=definition.experiment_id,
        strategy_id=definition.strategy_id,
        strategy_version=definition.strategy_version,
        strategy_fingerprint=definition.fingerprint(),
        market_data_fingerprint="0" * 64,
        symbol="SOLUSDT",
        timeframe="5m",
        signal_candle_open_time=1_700_000_000_000,
        signal_candle_close_time=1_700_000_300_000,
        action="LONG",
        ma_fast_period=5,
        ma_slow_period=20,
        previous_ma_fast=99.0,
        previous_ma_slow=100.0,
        current_ma_fast=101.0,
        current_ma_slow=100.5,
        reason="golden cross",
        signal_identity="sig-1",
        decision_fingerprint="1" * 64,
    )


def _runtime(tmp_path: Path, exchange: FakeExchange, *, price: Decimal) -> SimpleNamespace:
    exchange.set_price("SOLUSDT", price)
    pipeline = ExecutionPipeline(
        exchange,
        Repository(tmp_path / "qf.db"),
        RiskLimits(
            max_position_pct=Decimal("0.90"),
            max_risk_per_trade_pct=Decimal("0.02"),
            max_daily_loss_pct=Decimal("0.03"),
            max_open_positions=1,
            approval_timeout_sec=600,
            price_drift_pct=0.005,
            max_leverage=5,
            liquidation_buffer_pct=Decimal("0.2"),
        ),
        audit_dir=tmp_path / "audit",
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("10000"),
        live_trading=False,
        execution_backend="native",
        mode="paper",
        data_dir=tmp_path,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_close_reduce=False,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        trading_context=make_paper_trading_context(),
    )
    return SimpleNamespace(pipeline=pipeline, settings=None, mode="live")


def _live_driver(
    tmp_path: Path,
    exchange: FakeExchange,
    *,
    price: Decimal,
) -> tuple[ExperimentLiveDriver, SimpleNamespace]:
    definition = _definition()
    store = ExperimentalStore(tmp_path / "exp.jsonl")
    store.add_definition(definition)
    store.approve(definition, approver="human-1")
    runtime = _runtime(tmp_path, exchange, price=price)
    driver = ExperimentLiveDriver(
        runtime=runtime,
        definition=definition,
        store=store,
        mode="live",
        consent=True,
    )
    preflight = driver.run_preflight(
        runtime_truth={"verdict": "ok"},
        venue_readiness={"ok": True, "rounds": 3},
        venue_leverage_ok=True,
        open_orders_ok=True,
    )
    assert preflight.passed is True
    return driver, runtime


# ------------------------------------------------------------- profile coupling


def test_alignment_headroom_matches_the_profile_price_drift() -> None:
    """The reserved drift headroom must equal the drift the risk plane allows."""
    risk = ConfigCenter(EXP0_PROFILE).load("sigforge_risk") or {}
    assert Decimal(str(risk["price_drift_pct"])) == EXPERIMENT_PRICE_DRIFT_PCT


def test_profile_hard_cap_and_leverage_are_unchanged() -> None:
    risk = ConfigCenter(EXP0_PROFILE).load("sigforge_risk") or {}
    assert Decimal(str(risk["max_notional_hard_cap_usdt"])) == CAP
    assert Decimal(str(risk["max_leverage"])) == Decimal("5")


# ------------------------------------------------ Case A / D / E : step safety


@pytest.mark.parametrize(
    ("price", "step"),
    [
        ("137.42", "0.01"),
        ("137.42", "0.001"),
        ("200.13", "0.01"),
        ("94.06", "0.01"),
        ("1.5", "0.1"),
        ("137.42", None),
    ],
)
def test_aligned_quantity_is_step_exact_and_within_the_cap(price: str, step: str | None) -> None:
    definition = _definition()
    price_d = Decimal(price)
    step_d = Decimal(step) if step is not None else OMS_AMOUNT_QUANTUM
    aligned = align_order_to_venue_step(
        definition=definition,
        step_size=step_d,
        reference_price=price_d,
    )
    assert aligned is not None
    # Step-exact quantity (so the frozen ceil cannot move it).
    assert aligned.quantity % aligned.step_size == 0
    assert aligned.quantity >= aligned.step_size
    # Declared cap holds, including the worst case the drift rule permits.
    assert aligned.executable_notional <= CAP
    assert aligned.worst_case_notional <= CAP
    # Dimensions unchanged: pre-leverage notional / margin.
    assert aligned.pre_leverage_notional <= MARGIN_CAP
    assert aligned.pre_leverage_notional * definition.leverage == aligned.executable_notional
    assert aligned.executable_notional / definition.leverage <= MARGIN_CAP


def test_unaligned_ceil_would_have_exceeded_the_cap() -> None:
    """Case D evidence: the raw quantity is not a step multiple at this price."""
    price = Decimal("137.42")
    step = Decimal("0.01")
    raw = (CAP / price / step).to_integral_value(
        rounding="ROUND_HALF_EVEN"
    ) * step
    ceilinged = (CAP / price / step).to_integral_value(rounding=ROUND_CEILING) * step
    # raw quantity != venue-ceilinged quantity: that is the rounding remainder
    assert raw != ceilinged
    assert raw * price <= CAP
    assert ceilinged * price > CAP
    # the aligned path instead floors, so the bound holds
    aligned = align_order_to_venue_step(
        definition=_definition(), step_size=step, reference_price=price
    )
    assert aligned is not None
    assert aligned.quantity == raw
    assert aligned.quantity < ceilinged
    assert aligned.quantity * price <= CAP
    assert (
        aligned.quantity / aligned.step_size
    ).to_integral_value() * aligned.step_size == aligned.quantity


def test_alignment_fails_closed_when_the_cap_is_not_expressible() -> None:
    definition = _definition()
    # one whole SOL step at this price needs ~137 USDT > 50 USDT cap
    assert (
        align_order_to_venue_step(
            definition=definition,
            step_size=Decimal("1"),
            reference_price=Decimal("137.42"),
        )
        is None
    )
    # venue minimum notional above the cap
    assert (
        align_order_to_venue_step(
            definition=definition,
            step_size=Decimal("0.01"),
            reference_price=Decimal("137.42"),
            min_notional=Decimal("100"),
        )
        is None
    )
    # unknown/invalid step
    assert (
        align_order_to_venue_step(
            definition=definition,
            step_size=Decimal("0"),
            reference_price=Decimal("137.42"),
        )
        is None
    )


# ------------------------------------- end-to-end through the frozen OMS entry


def test_frozen_oms_submits_exactly_the_aligned_step_quantity(tmp_path) -> None:
    price = Decimal("137.42")
    step = Decimal("0.01")
    exchange = StepVenueExchange(balance=Decimal("1000"), step=step)
    driver, _runtime_ns = _live_driver(tmp_path, exchange, price=price)

    proposal = driver.propose(_decision(_definition()))
    assert proposal.approval is not None
    intent = driver._last_intent
    assert intent is not None and intent.entry is not None
    aligned = align_order_to_venue_step(
        definition=_definition(), step_size=step, reference_price=price
    )
    assert aligned is not None
    # the intent froze the sizing price and the aligned pre-leverage notional
    assert intent.entry.price == price
    assert intent.entry.notional_usdt == aligned.pre_leverage_notional
    assert intent.leverage == 5

    order = driver.confirm(proposal.approval.approval_id)
    assert order.success is True
    assert exchange.entry_amounts, "no entry order was submitted"
    submitted = exchange.entry_amounts[0]
    assert submitted == aligned.quantity
    assert submitted * price <= CAP
    assert submitted * price / Decimal(5) <= MARGIN_CAP


def test_live_propose_fails_closed_without_a_venue_step(tmp_path) -> None:
    """A plain FakeExchange has no market filters -> no provable bound."""
    exchange = FakeExchange(balance=Decimal("1000"), prices={"SOLUSDT": Decimal("137.42")})
    assert resolve_venue_step(exchange, "SOLUSDT") is None
    assert resolve_venue_min_notional(exchange, "SOLUSDT") is None
    driver, _ = _live_driver(tmp_path, exchange, price=Decimal("137.42"))
    with pytest.raises(ExperimentLiveGuard):
        driver.propose(_decision(_definition()))


def test_live_propose_fails_closed_when_the_cap_is_not_expressible(tmp_path) -> None:
    exchange = StepVenueExchange(balance=Decimal("1000"), step=Decimal("1"))
    driver, _ = _live_driver(tmp_path, exchange, price=Decimal("137.42"))
    with pytest.raises(ExperimentLiveGuard):
        driver.propose(_decision(_definition()))


# ------------------------------------------------ Case B / C : Risk boundaries


def _risk_config() -> RiskRuleConfig:
    return RiskRuleConfig.from_mapping(ConfigCenter(EXP0_PROFILE).load("sigforge_risk"))


def _snapshot(notional: str) -> RiskSnapshot:
    return RiskSnapshot(
        timestamp="2026-09-20T00:00:00+00:00",
        equity_usdt=Decimal("200"),
        balance_usdt=Decimal("200"),
        realized_pnl_usdt=Decimal("0"),
        unrealized_pnl_usdt=Decimal("0"),
        realized_pnl_day_usdt=Decimal("0"),
        margin_used_usdt=None,
        margin_available_usdt=None,
        exposure={"SOLUSDT": "0.36"},
        notional_exposure_usdt=Decimal(notional),
        daily_pnl_usdt=Decimal("0"),
        daily_pnl_pct=Decimal("0"),
        day_start_equity_usdt=Decimal("200"),
        peak_equity_usdt=Decimal("200"),
        drawdown_pct=Decimal("0"),
        trusted=True,
        degraded=False,
        mode="live",
    )


@pytest.mark.parametrize(("price", "step"), [("137.42", "0.01"), ("200.13", "0.001")])
def test_worst_case_aligned_notional_does_not_halt_the_account(price: str, step: str) -> None:
    """Case B: the aligned worst case is <= 50 and must not trip EXPOSURE_NOTIONAL."""
    aligned = align_order_to_venue_step(
        definition=_definition(),
        step_size=Decimal(step),
        reference_price=Decimal(price),
    )
    assert aligned is not None
    decision = evaluate_risk(_snapshot(str(aligned.worst_case_notional)), _risk_config())
    assert decision.rule_id != "EXPOSURE_NOTIONAL"
    assert decision.verdict is not RiskVerdict.HALT


def test_executable_notional_above_the_cap_still_halts() -> None:
    """Case C: the hard cap itself is unchanged and still HALTs above 50."""
    decision = evaluate_risk(_snapshot("50.01"), _risk_config())
    assert decision.verdict is RiskVerdict.HALT
    assert decision.rule_id == "EXPOSURE_NOTIONAL"


def test_static_dimension_regression_is_not_reintroduced() -> None:
    """Case E: 50 x 5 = 250 must never come back through the experiment plane."""
    definition = _definition()
    assert definition.pre_leverage_notional_usdt == Decimal("10")
    assert (
        definition.pre_leverage_notional_usdt * definition.leverage
        == definition.notional_cap_usdt
    )
    aligned = align_order_to_venue_step(
        definition=definition,
        step_size=Decimal("0.01"),
        reference_price=Decimal("137.42"),
    )
    assert aligned is not None
    assert aligned.executable_notional != Decimal("250")
    assert aligned.pre_leverage_notional != Decimal("50")
