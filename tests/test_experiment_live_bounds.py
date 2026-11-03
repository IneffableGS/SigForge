"""Experiment 0 minimum live fix — declared vs executed bounds.

The tests exercise the FROZEN layer5 sizing authority
(``layer5_execution/risk/sizing.py::compute_order_amount`` and
``portfolio/engine.py::PositionSizer``) — the same code that produces the venue
order — so the Experiment 0 boundary is proven against reality instead of being
re-derived here.

Declared Experiment 0 contract:
    leverage = 5
    position notional <= 50 USDT
    initial margin    <= 10 USDT
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.contracts.execution import RiskContext
from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.guard import (
    EXPERIMENT_LEVERAGE,
    EXPERIMENT_MARGIN_CAP_USDT,
    EXPERIMENT_NOTIONAL_CAP_USDT,
    guard_experimental_intent,
)
from sigforge.experiments.intent import build_experimental_trade_intent
from sigforge.layer5_execution.portfolio.engine import PositionSizer
from sigforge.layer5_execution.risk.risk_rules import (
    RiskRuleConfig,
    RiskVerdict,
    evaluate_risk,
)
from sigforge.layer5_execution.risk.sizing import compute_order_amount
from sigforge.layer5_execution.risk_state.snapshot import RiskSnapshot

EQUITY = Decimal("200")
EXP0_PROFILE = "config/research/experiment0"
# Frozen layer5 order-amount quantum (``_size_fixed_notional`` / OMS quantize to
# 5 decimals); it is the only source of a sub-cap rounding difference.
AMOUNT_QUANTUM = Decimal("0.00001")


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


def _intent():
    intent = build_experimental_trade_intent(
        decision=_decision(_definition()),
        definition=_definition(),
    )
    assert intent is not None
    return intent


def _admission(definition: ExperimentalStrategyDefinition) -> dict:
    return {
        "status": "APPROVED",
        "approver": "human-1",
        "experiment_id": definition.experiment_id,
        "strategy_fingerprint": definition.fingerprint(),
    }


# ---------------------------------------------------------------- declaration


def test_definition_declares_one_consistent_dimension() -> None:
    definition = _definition()
    assert definition.leverage == EXPERIMENT_LEVERAGE == 5
    assert definition.notional_cap_usdt == EXPERIMENT_NOTIONAL_CAP_USDT == Decimal("50")
    assert definition.margin_cap_usdt == EXPERIMENT_MARGIN_CAP_USDT == Decimal("10")
    # The layer5 EntrySpec field is the PRE-LEVERAGE amount.
    assert definition.pre_leverage_notional_usdt == Decimal("10")


def test_intent_carries_the_pre_leverage_notional() -> None:
    intent = _intent()
    assert intent.leverage == 5
    assert intent.entry is not None
    assert intent.entry.notional_usdt == Decimal("10")
    assert intent.entry.notional_usdt * intent.leverage == Decimal("50")


def test_definition_fingerprint_is_unchanged_by_the_derived_accessor() -> None:
    """The sprint fix must not move the frozen Experiment 0 identity."""
    assert _definition().fingerprint() == (
        "fe4dc07c190b81b56dbdc24a84f03de19a8b2e2dac376647d3d0aa45113f595d"
    )


# ------------------------------------------------------------------- execution


@pytest.mark.parametrize("price", ["100", "137.42", "200.13", "1.5"])
def test_position_sizer_authorizes_exactly_the_declared_notional(price: str) -> None:
    intent = _intent()
    context = RiskContext(equity_usdt=EQUITY, current_price=Decimal(price))
    sizing = PositionSizer().size(intent, context)
    assert sizing.method == "fixed_notional_v1"
    # Exactly the declared cap — not leverage * cap.
    assert sizing.notional == EXPERIMENT_NOTIONAL_CAP_USDT
    # Initial margin at 5x is exactly the declared margin cap.
    assert sizing.notional / intent.leverage == EXPERIMENT_MARGIN_CAP_USDT
    assert intent.entry.notional_usdt == EXPERIMENT_MARGIN_CAP_USDT


@pytest.mark.parametrize("price", ["100", "137.42", "200.13", "1.5"])
def test_oms_order_amount_matches_the_declared_notional(price: str) -> None:
    intent = _intent()
    price_d = Decimal(price)
    amount = compute_order_amount(
        EQUITY,
        intent.entry.size_pct_equity,
        price_d,
        intent.leverage,
        notional_usdt=intent.entry.notional_usdt,
    )
    venue_notional = amount * price_d
    # The frozen 5-decimal order quantum is the ONLY allowed difference.
    assert venue_notional <= EXPERIMENT_NOTIONAL_CAP_USDT + AMOUNT_QUANTUM * price_d
    assert venue_notional >= EXPERIMENT_NOTIONAL_CAP_USDT - AMOUNT_QUANTUM * price_d
    margin = venue_notional / intent.leverage
    assert margin <= EXPERIMENT_MARGIN_CAP_USDT + AMOUNT_QUANTUM * price_d / intent.leverage
    assert margin >= EXPERIMENT_MARGIN_CAP_USDT - AMOUNT_QUANTUM * price_d / intent.leverage


def test_pre_fix_dimension_would_have_submitted_five_times_the_cap() -> None:
    """Pinned evidence of the defect this sprint removed.

    Passing the declared TOTAL notional into ``EntrySpec.notional_usdt`` makes
    the frozen sizing multiply by leverage again.
    """
    price = Decimal("100")
    amount = compute_order_amount(
        EQUITY, Decimal("0.05"), price, 5, notional_usdt=EXPERIMENT_NOTIONAL_CAP_USDT
    )
    assert amount * price == Decimal("250")


# ---------------------------------------------------------------- guard bounds


def test_guard_accepts_the_declared_experiment0_boundary() -> None:
    definition = _definition()
    assert guard_experimental_intent(_intent(), _admission(definition)) == []


def test_guard_rejects_one_step_over_the_notional_cap() -> None:
    definition = _definition()
    intent = _intent().model_copy(
        update={
            "entry": _intent().entry.model_copy(
                update={"notional_usdt": Decimal("10.01")}  # 10.01 * 5 = 50.05
            )
        }
    )
    reasons = guard_experimental_intent(intent, _admission(definition))
    assert any("position notional" in r for r in reasons)


def test_guard_rejects_one_step_over_the_margin_cap() -> None:
    definition = _definition()
    intent = _intent().model_copy(
        update={
            "entry": _intent().entry.model_copy(
                update={"notional_usdt": Decimal("10.00001")}
            )
        }
    )
    reasons = guard_experimental_intent(intent, _admission(definition))
    assert any("margin" in r for r in reasons)


@pytest.mark.parametrize("leverage", [1, 2, 10])
def test_guard_rejects_any_leverage_other_than_five(leverage: int) -> None:
    definition = _definition()
    intent = _intent().model_copy(update={"leverage": leverage})
    reasons = guard_experimental_intent(intent, _admission(definition))
    assert any("leverage" in r for r in reasons)


# ------------------------------------------------------------------ risk plane


def _risk_config() -> RiskRuleConfig:
    from sigforge.core.config.center import ConfigCenter

    return RiskRuleConfig.from_mapping(
        ConfigCenter(EXP0_PROFILE).load("sigforge_risk")
    )


def _snapshot(notional_exposure: str) -> RiskSnapshot:
    return RiskSnapshot(
        timestamp="2026-09-20T00:00:00+00:00",
        equity_usdt=EQUITY,
        balance_usdt=EQUITY,
        realized_pnl_usdt=Decimal("0"),
        unrealized_pnl_usdt=Decimal("0"),
        realized_pnl_day_usdt=Decimal("0"),
        margin_used_usdt=None,
        margin_available_usdt=None,
        exposure={"SOLUSDT": "0.25"},
        notional_exposure_usdt=Decimal(notional_exposure),
        daily_pnl_usdt=Decimal("0"),
        daily_pnl_pct=Decimal("0"),
        day_start_equity_usdt=EQUITY,
        peak_equity_usdt=EQUITY,
        drawdown_pct=Decimal("0"),
        trusted=True,
        degraded=False,
        mode="live",
    )


def test_experiment0_profile_hard_cap_is_the_declared_notional() -> None:
    config = _risk_config()
    assert config.max_notional_hard_cap_usdt == EXPERIMENT_NOTIONAL_CAP_USDT
    assert config.max_leverage == Decimal("5")


def test_normal_experiment0_position_does_not_halt_the_account() -> None:
    """The declared upper bound must not trip the account-level Safety HALT."""
    decision = evaluate_risk(
        _snapshot(str(EXPERIMENT_NOTIONAL_CAP_USDT)), _risk_config()
    )
    assert decision.verdict is not RiskVerdict.HALT
    assert decision.verdict is not RiskVerdict.EMERGENCY
    assert decision.rule_id != "EXPOSURE_NOTIONAL"


def test_pre_fix_exposure_would_have_halted_the_account() -> None:
    """Pinned evidence: the pre-fix 250 USDT position was an account HALT."""
    decision = evaluate_risk(_snapshot("250"), _risk_config())
    assert decision.verdict is RiskVerdict.HALT
    assert decision.rule_id == "EXPOSURE_NOTIONAL"


def test_venue_step_rounding_residual_is_pinned() -> None:
    """Documented residual (Human Gate item, not a sprint gate).

    The profile hard cap equals the declared target, and the frozen OMS rounds
    the order amount UP to the venue step, so a venue-rounded size can exceed
    the cap by at most one step and the EXPOSURE_NOTIONAL rule then HALTs. This
    test pins the arithmetic; neither the cap nor the frozen OMS is changed.
    """
    step = Decimal("0.001")  # SOLUSDT-like amount step (venue value is UNKNOWN here)
    price = Decimal("137.42")
    exact = EXPERIMENT_NOTIONAL_CAP_USDT / price
    venue_amount = (exact / step).to_integral_value(rounding="ROUND_CEILING") * step
    assert venue_amount * price > EXPERIMENT_NOTIONAL_CAP_USDT
    assert evaluate_risk(
        _snapshot(str(venue_amount * price)), _risk_config()
    ).rule_id == "EXPOSURE_NOTIONAL"
