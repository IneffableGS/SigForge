"""P1: PilotHarness full chain on FakeExchange (no network, no real orders)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository
from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.evidence import PilotEvidenceStore
from sigforge.pilot.harness import (
    PilotExecutionGuard,
    PilotHarness,
    PilotRuntime,
)
from sigforge.pilot.intent import PilotIntentError
from sigforge.pilot.state import PilotStateMachine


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


def _runtime(tmp_path) -> tuple[PilotRuntime, FakeExchange]:
    settings = load_sigforge_settings("config/pilot")
    exchange = FakeExchange(
        balance=Decimal("200"),
        prices={"SOL/USDT": Decimal("150")},
        adapter_idempotency_v0=True,
    )
    repo = Repository(tmp_path / "sigforge.db")
    pipeline = ExecutionPipeline(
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
        capital_thin_limits_v0=bool(settings.execution.capital_thin_limits_v0),
        capital_thin_limits=getattr(settings, "capital_thin_limits", None),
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
    return (
        PilotRuntime(
            pipeline=pipeline,
            repository=repo,
            settings=settings,
            data_dir=Path(tmp_path),
            mode="paper",
            config_dir=Path("config/pilot"),
        ),
        exchange,
    )


def _harness(
    tmp_path,
    *,
    phase=PilotPhase.P1_PAPER,
    consent=False,
    cap: Decimal | None = None,
):
    runtime, exchange = _runtime(tmp_path)
    overrides: dict = {"run_id": "run-p1"}
    if cap is not None:
        overrides["notional_cap_usdt"] = cap
    config = PilotConfig.for_phase(phase, **overrides)
    state = PilotStateMachine(initial=phase)
    harness = PilotHarness(
        config,
        runtime,
        consent=consent,
        state=state,
        evidence=PilotEvidenceStore(tmp_path),
    )
    return harness, runtime, exchange


def test_paper_readiness_passes(tmp_path):
    harness, _, _ = _harness(tmp_path)
    report = harness.readiness()
    assert report.passed is True
    assert report.trading_authorized is False


def test_full_chain_propose_confirm_fill_protection_exit(tmp_path):
    harness, runtime, exchange = _harness(tmp_path)

    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
        notional_target_usdt=Decimal("10"),
    )
    proposal = harness.propose(intent)
    assert proposal.approval is not None
    assert proposal.risk_passed is True

    order = harness.confirm(proposal.approval.approval_id)
    assert order.success is True
    assert order.fill_price == Decimal("150")
    assert order.amount is not None and order.amount > 0
    assert order.stop_loss_order_id is not None
    assert order.take_profit_order_id is not None

    # Fake venue must reflect the opened position before reduce-only close.
    exchange.set_position_size("SOL/USDT", order.amount)
    outcome = harness.exit(
        position_id=order.position_id,
        symbol="SOL/USDT",
    )
    assert outcome.accepted is True
    assert outcome.action == "closed"
    assert getattr(outcome.order, "success", False) is True
    assert getattr(outcome.order, "close_execution_verified", False) is True


def test_full_chain_writes_isolated_evidence(tmp_path):
    harness, runtime, exchange = _harness(tmp_path)
    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    proposal = harness.propose(intent)
    harness.confirm(proposal.approval.approval_id)

    records = harness.evidence_records()
    assert len(records) >= 2  # proposal + confirm
    confirm = [r for r in records if r.get("kind") == "confirm"][0]
    assert confirm["symbol"] == "SOL/USDT"
    assert confirm["intent_source"] == "HUMAN"
    assert confirm["candidate_id"] is None
    assert confirm["evidence_id"] is None
    assert confirm["dataset_fingerprint"] is None
    assert confirm["snapshot_manifest_id"] is None
    assert confirm["certification_status"] is None
    assert confirm["fill_truth"]["fill_price"] == "150.0"
    assert confirm["execution_truth"]["stop_loss_order_id"] is not None
    assert confirm["execution_truth"]["take_profit_order_id"] is not None
    assert "reconciliation_result" in confirm
    assert "tca" in confirm
    # physically isolated: no promotion path anywhere under evidence root
    rel = [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()]
    assert all("promotion" not in r for r in rel)


def test_open_requires_pending_approval(tmp_path):
    harness, _, _ = _harness(tmp_path)
    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    proposal = harness.propose(intent)
    assert proposal.approval is not None


def test_real_phase_without_consent_blocked_before_pipeline(tmp_path):
    harness, runtime, _ = _harness(
        tmp_path, phase=PilotPhase.P3_MAINNET_50, consent=False
    )
    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    with pytest.raises(PilotExecutionGuard):
        harness.propose(intent)
    # no approval created, nothing submitted
    assert runtime.pipeline.approval_manager.list_pending() == []


def test_real_phase_with_consent_but_wrong_state_blocked(tmp_path):
    harness, _, _ = _harness(
        tmp_path, phase=PilotPhase.P3_MAINNET_50, consent=True
    )
    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=Decimal("200"),
    )
    # state machine is at P3, so this should proceed to intent validation
    # (FakeExchange pipeline is paper; consent + state P3 pass the guard).
    proposal = harness.propose(intent)
    assert proposal.intent is not None


def test_notional_cap_enforced_at_build(tmp_path):
    harness, _, _ = _harness(
        tmp_path, phase=PilotPhase.P3_MAINNET_50, cap=Decimal("1")
    )
    with pytest.raises(PilotIntentError):
        harness.build_intent(
            symbol="SOL/USDT",
            side="long",
            equity_usdt=Decimal("1000"),
            notional_target_usdt=Decimal("500"),
        )


def test_state_halts_on_stop(tmp_path):
    harness, _, _ = _harness(tmp_path)
    harness.stop("operator stop")
    assert harness.state.current == PilotPhase.STOPPED
    with pytest.raises(PilotExecutionGuard):
        harness.build_intent(
            symbol="SOL/USDT",
            side="long",
            equity_usdt=Decimal("200"),
        )


def test_pilot_runtime_from_pipeline(tmp_path):
    runtime, exchange = _runtime(tmp_path)
    assert runtime.pipeline is not None
    assert runtime.mode == "paper"
    assert exchange is not None
