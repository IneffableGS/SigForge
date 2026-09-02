"""Wave E — T2 Frozen enforcement: pipeline I6 gates + real authority (ADR-0515)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.cross_state_invariant import (
    evaluate_live_execution_invariants,
    evaluate_runtime_invariants_for,
    snapshot_from_pipeline,
)
from sigforge.application import trading_runtime
from sigforge.application.trading_runtime import (
    LiveStartupTruthError,
    ensure_live_startup_truth_and_risk,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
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


def _intent(intent_id: str = "we-1") -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="we",
    )


def _pipeline(tmp_path: Path, *, mode: str = "live", seed_unknown: bool = True) -> ExecutionPipeline:
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "qf.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        data_dir=tmp_path,
        mode=mode,
        submission_ledger_v0=True,
    )
    if seed_unknown and pipe.submission_ledger is not None:
        pipe.submission_ledger.claim(_intent("seed-1"))
        pipe.submission_ledger.mark_unknown("seed-1", reason="test")
    return pipe


def test_snapshot_from_pipeline_reads_submission_authority(tmp_path: Path) -> None:
    pipe = _pipeline(tmp_path, seed_unknown=True)
    snap = snapshot_from_pipeline(pipe)
    assert snap.mode == "live"
    assert "unknown" in snap.submission_states
    assert snap.position_sync is None  # recovery_v0 off -> no authority -> fail-closed


def test_snapshot_missing_ledger_is_fail_closed(tmp_path: Path) -> None:
    pipe = _pipeline(tmp_path, seed_unknown=True)
    pipe.submission_ledger = None
    verdict = evaluate_live_execution_invariants(pipe)
    assert verdict.ok is False
    assert "I2" in verdict.violated


def test_propose_live_rejects_on_invariant_violation(tmp_path: Path) -> None:
    pipe = _pipeline(tmp_path, seed_unknown=True)
    result = pipe.propose(_intent("new-1"))
    assert result.risk_passed is False
    assert "cross_state_invariant" in result.message


def test_confirm_and_execute_live_rejects_on_invariant_violation(tmp_path: Path) -> None:
    pipe = _pipeline(tmp_path, seed_unknown=True)
    result = pipe.confirm_and_execute("approval-x")
    assert result.success is False
    assert "cross_state_invariant" in result.message


def test_propose_paper_mode_not_gated(tmp_path: Path) -> None:
    pipe = _pipeline(tmp_path, mode="paper", seed_unknown=True)
    result = pipe.propose(_intent("paper-1"))
    assert "cross_state_invariant" not in result.message


def test_invariant_block_recorded_to_evaluation_ledger(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    pipe = _pipeline(tmp_path, seed_unknown=True)
    eval_db = tmp_path / "evaluation.db"
    ledger = EvaluationLedger(eval_db)
    pipe.evaluation_ledger = ledger
    result = pipe.propose(_intent("ledger-1"))
    assert result.risk_passed is False
    kinds = [r.get("kind") for r in ledger.by_kind("cross_state_invariant_block")]
    assert "cross_state_invariant_block" in kinds


async def test_startup_enforcement_raises_on_live_violation(tmp_path: Path, monkeypatch) -> None:
    pipe = _pipeline(tmp_path, seed_unknown=True)
    monkeypatch.setattr(
        trading_runtime,
        "run_trading_startup_recovery",
        lambda sf, *, venue_connected: {"phase": "ready", "truth_verified": True},
    )

    async def _risk_noop(sf):
        return {"kind": "noop"}

    monkeypatch.setattr(trading_runtime, "run_risk_halting_check", _risk_noop)
    sf = SimpleNamespace(mode="live", pipeline=pipe)
    with pytest.raises(LiveStartupTruthError, match="cross-state invariant"):
        await ensure_live_startup_truth_and_risk(sf)


async def test_startup_mock_pipeline_is_skipped(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        trading_runtime,
        "run_trading_startup_recovery",
        lambda sf, *, venue_connected: {"phase": "ready", "truth_verified": True},
    )

    async def _risk_noop(sf):
        return {"kind": "noop"}

    monkeypatch.setattr(trading_runtime, "run_risk_halting_check", _risk_noop)
    sf = SimpleNamespace(mode="live", pipeline=SimpleNamespace(audit=SimpleNamespace()))
    await ensure_live_startup_truth_and_risk(sf)  # must not raise


def test_runtime_invariant_helper_real_vs_harness(tmp_path: Path) -> None:
    pipe = _pipeline(tmp_path, seed_unknown=True)
    assert evaluate_runtime_invariants_for(SimpleNamespace(mode="live", pipeline=pipe)).ok is False
    assert evaluate_runtime_invariants_for(
        SimpleNamespace(mode="live", pipeline=SimpleNamespace())
    ).ok is True
