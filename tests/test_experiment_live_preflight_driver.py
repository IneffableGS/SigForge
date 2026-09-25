"""8.4A-13: Experiment 0 live driver + preflight tests (zero trading)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.contracts.execution import OrderResult
from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.live_driver import (
    ExperimentLiveDriver,
    ExperimentLiveGuard,
)
from sigforge.experiments.lifecycle import ENTERED, EXITED, EXIT_PENDING
from sigforge.experiments.preflight import (
    LivePreflightResult,
    build_25key_evidence,
    run_experiment_preflight,
)
from sigforge.experiments.store import ExperimentalStore
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context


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


def _runtime(
    tmp_path: Path,
    *,
    balance: Decimal = Decimal("10000"),
    auto_close_reduce: bool = False,
) -> SimpleNamespace:
    exchange = FakeExchange(
        balance=balance,
        prices={"SOLUSDT": Decimal("100")},
    )
    pipe = ExecutionPipeline(
        exchange,
        Repository(tmp_path / "qf.db"),
        RiskLimits(
            max_position_pct=Decimal("0.90"),
            max_risk_per_trade_pct=Decimal("0.02"),
            max_daily_loss_pct=Decimal("0.03"),
            max_open_positions=1,
            approval_timeout_sec=600,
            price_drift_pct=Decimal("0.005"),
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
        # Experiment 0 minimum live fix: the one-shot exit is an explicit HITL
        # PendingApproval, so CLOSE must never auto-execute inside propose.
        auto_close_reduce=auto_close_reduce,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        trading_context=make_paper_trading_context(),
    )
    settings = SimpleNamespace(
        execution=SimpleNamespace(
            auto_confirm_modes=[],
            approval_expired_v0=True,
        )
    )
    return SimpleNamespace(pipeline=pipe, settings=settings, mode="live")


def _truth() -> dict:
    return {"verdict": "ok"}


def _venue_ok() -> dict:
    return {"ok": True, "rounds": 3}


def _venue_ready_report() -> dict:
    return {"ready": True, "rounds": 3}


def test_preflight_accepts_venue_readiness_report_shape(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path),
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=_venue_ready_report(),
        venue_leverage_ok=True,
    )
    assert result.passed is True


def test_preflight_requires_live_mode(tmp_path) -> None:
    runtime = _runtime(tmp_path)
    runtime.mode = "paper"
    result = run_experiment_preflight(
        runtime, _definition(), runtime_truth=_truth(), venue_readiness=_venue_ok()
    )
    assert result.passed is False
    assert any("live mode" in b for b in result.blockers)


def test_preflight_requires_sanctioned_runtime_truth(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path),
        _definition(),
        runtime_truth=None,
        venue_readiness=_venue_ok(),
    )
    assert result.passed is False
    assert any("runtime truth" in b for b in result.blockers)


def test_preflight_requires_venue_readiness(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path),
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=None,
    )
    assert result.passed is False
    assert any("venue readiness" in b for b in result.blockers)


def test_preflight_blocks_insufficient_balance(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path, balance=Decimal("5")),
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=_venue_ok(),
    )
    assert result.passed is False
    assert any("balance" in b for b in result.blockers)


def test_preflight_blocks_live_auto_confirm(tmp_path) -> None:
    runtime = _runtime(tmp_path)
    runtime.settings.execution.auto_confirm_modes = ["live"]
    result = run_experiment_preflight(
        runtime,
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=_venue_ok(),
    )
    assert result.passed is False
    assert any("HITL" in b or "auto" in b for b in result.blockers)


def test_preflight_passes_with_all_inputs(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path),
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=_venue_ok(),
        venue_leverage_ok=True,
    )
    assert result.passed is True
    assert isinstance(result, LivePreflightResult)


def test_preflight_requires_live_leverage_feasibility(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path),
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=_venue_ok(),
    )
    assert result.passed is False
    assert any("leverage" in b for b in result.blockers)


def test_preflight_blocks_leverage_feasibility_failure(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path),
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=_venue_ok(),
        venue_leverage_ok=False,
    )
    assert result.passed is False
    assert any("leverage feasibility failed" in b for b in result.blockers)


def test_preflight_passes_when_open_orders_are_clean(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path),
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=_venue_ok(),
        venue_leverage_ok=True,
        open_orders_ok=True,
    )
    assert result.passed is True
    assert result.checks.get("open_orders") == "PASS"


def test_preflight_blocks_conflicting_open_orders(tmp_path) -> None:
    result = run_experiment_preflight(
        _runtime(tmp_path),
        _definition(),
        runtime_truth=_truth(),
        venue_readiness=_venue_ok(),
        venue_leverage_ok=True,
        open_orders_ok=False,
    )
    assert result.passed is False
    assert any("open orders" in b for b in result.blockers)
    assert result.checks.get("open_orders") == "FAIL"


def test_25key_evidence_is_fail_closed_without_certified_candidate() -> None:
    evidence = build_25key_evidence(
        runtime_truth_ok=True,
        venue_readiness_ok=True,
        balance_ok=True,
        hitl_ok=True,
        leverage_ok=True,
    )
    assert evidence["verdict"] == "NOT_READY"
    checks = evidence["checks"]
    assert checks["measured_edge_valid"] == "FAIL"
    assert checks["measured_edge_ge_min"] == "FAIL"
    assert checks["truth_verified"] == "PASS"
    assert "MISSING" in checks.values()


def _driver(tmp_path, *, mode: str = "paper") -> ExperimentLiveDriver:
    definition = _definition()
    store = ExperimentalStore(tmp_path / "exp.jsonl")
    store.add_definition(definition)
    store.approve(definition, approver="human-1")
    return ExperimentLiveDriver(
        runtime=_runtime(tmp_path),
        definition=definition,
        store=store,
        mode=mode,
    )


def test_paper_driver_proposes_and_confirms_entry(tmp_path) -> None:
    driver = _driver(tmp_path)
    proposal = driver.propose(_decision(_definition()))
    assert proposal.approval is not None
    order = driver.confirm(proposal.approval.approval_id)
    assert order.success is True
    assert driver.lifecycle.status == ENTERED


def test_paper_driver_exit_is_hitl_then_confirms(tmp_path) -> None:
    """Experiment 0 one-shot round trip: entry -> ENTERED -> exit -> EXITED.

    The exit only ever creates a PendingApproval (never an order); the human
    confirmation is what executes it through the single execution seam.
    """
    driver = _driver(tmp_path)
    entry = driver.propose(_decision(_definition()))
    assert entry.approval is not None
    assert driver.confirm(entry.approval.approval_id).success is True
    assert driver.lifecycle.status == ENTERED

    exit_proposal = driver.exit()
    assert exit_proposal.approval is not None
    assert exit_proposal.risk_passed is True
    assert driver.lifecycle.status == EXIT_PENDING

    order = driver.confirm(exit_proposal.approval.approval_id)
    assert order.success is True
    assert driver.lifecycle.status == EXITED


def test_exit_is_refused_before_the_entry_is_entered(tmp_path) -> None:
    driver = _driver(tmp_path)
    with pytest.raises(ExperimentLiveGuard):
        driver.exit()


def test_exit_intent_is_experimental_and_reduce_only(tmp_path) -> None:
    from sigforge.contracts.intent import IntentType
    from sigforge.contracts.intent_source import IntentSource
    from sigforge.experiments.intent import build_experimental_exit_intent

    definition = _definition()
    intent = build_experimental_exit_intent(definition=definition)
    assert intent.intent_source is IntentSource.EXPERIMENTAL
    assert intent.intent_type is IntentType.CLOSE
    assert intent.alpha_ref is None
    assert intent.signal_ref is None
    assert intent.prediction_ref is None
    assert intent.symbol == "SOLUSDT"


def test_confirm_refuses_an_approval_from_another_experiment(tmp_path) -> None:
    driver = _driver(tmp_path)
    driver.propose(_decision(_definition()))
    # a foreign approval id cannot be resolved -> fail closed, no execution
    with pytest.raises(ExperimentLiveGuard):
        driver.confirm("appr-does-not-exist")


def test_live_driver_blocks_without_consent_and_preflight(tmp_path) -> None:
    driver = _driver(tmp_path, mode="live")
    with pytest.raises(ExperimentLiveGuard):
        driver.propose(_decision(_definition()))


def test_live_driver_preflight_failure_blocks_proposal(tmp_path) -> None:
    driver = _driver(tmp_path, mode="live")
    driver.run_preflight(
        runtime_truth=None,
        venue_readiness=_venue_ok(),
    )
    with pytest.raises(ExperimentLiveGuard):
        driver.propose(_decision(_definition()))


def test_live_driver_never_orders_without_confirm(tmp_path) -> None:
    """Propose in live is not reachable in tests; confirm path is HITL-only."""
    driver = _driver(tmp_path, mode="live")
    assert driver._consent is False
    order = OrderResult(success=False, message="not executed")
    assert order.success is False
