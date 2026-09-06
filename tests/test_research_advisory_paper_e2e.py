"""Task 8: paper end-to-end + freshness/risk revalidation."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

import sigforge.research_advisory.bridge as bridge_mod
from sigforge.application.strategy_engine.contract import ExitPlan
from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
    proposal_fingerprint,
)
from sigforge.research_advisory.bridge import (
    ResearchAdvisoryBridge,
    guard_research_advisory_intent,
)
from sigforge.research_advisory.proposal_store import AdvisoryProposalStore


def _sample_proposal(**overrides):
    base = {
        "proposal_id": "adv-abc123",
        "analysis_id": "analysis-1",
        "unit_ref": None,
        "symbol": "BTCUSDT",
        "direction": "long",
        "confidence": 0.6,
        "rationale": "sealed research artifact advisory",
        "artifact_fingerprint": "0" * 64,
        "artifact_type": "sealed_analysis",
        "generated_at_utc": datetime(2026, 9, 6, tzinfo=timezone.utc),
        "expires_at_utc": datetime(2099, 1, 1, tzinfo=timezone.utc),
    }
    base.update(overrides)
    return ResearchSignalProposal(**base)


def _defaults():
    return {
        "mode": "paper",
        "symbol_allowlist": ["BTCUSDT"],
        "notional_cap_usdt": 60,
        "leverage": 1,
        "freshness_window_s": 1800,
    }


def _exit_plan():
    return ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.05"),
    )


def _paper_pipeline(tmp_path):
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

    settings = load_sigforge_settings("config/pilot")
    exchange = FakeExchange(
        balance=Decimal("200"),
        prices={"BTCUSDT": Decimal("100000")},
        adapter_idempotency_v0=True,
    )
    repo = Repository(tmp_path / "sigforge.db")
    limits = RiskLimits(
        max_position_pct=Decimal("0.10"),
        max_risk_per_trade_pct=Decimal("0.02"),
        max_daily_loss_pct=Decimal("0.03"),
        max_open_positions=1,
        approval_timeout_sec=600,
        price_drift_pct=Decimal("0.005"),
        max_leverage=1,
        liquidation_buffer_pct=Decimal("0.2"),
    )
    pipeline = ExecutionPipeline(
        exchange,
        repo,
        limits,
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
            risk_profile="advisory",
            approval_policy="hitl",
            capital_limit=CapitalLimit(
                min_usdt=Decimal("100"), max_usdt=Decimal("200")
            ),
            allow_real_order=False,
        ),
    )
    return pipeline, exchange


def _approved_intent(monkeypatch, tmp_path, **proposal_overrides):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal(**proposal_overrides)
    store.create(p)
    approval = store.approve(p, approver="human-1")
    intent = ResearchAdvisoryBridge(_defaults()).build_intent(
        p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan()
    )
    assert intent is not None
    assert guard_research_advisory_intent(intent, approval) == []
    return store, intent


def test_paper_e2e_happy_path(monkeypatch, tmp_path):
    _, intent = _approved_intent(monkeypatch, tmp_path)
    pipeline, _ = _paper_pipeline(tmp_path)
    result = pipeline.propose(intent)
    assert result.risk_passed is True and result.approval is not None
    order = pipeline.confirm_and_execute(result.approval.approval_id)
    assert order.success is True


def test_cross_process_confirm_over_shared_repository(monkeypatch, tmp_path):
    _, intent = _approved_intent(monkeypatch, tmp_path)
    pipeline1, _ = _paper_pipeline(tmp_path)
    result = pipeline1.propose(intent)
    assert result.risk_passed is True
    approval_id = result.approval.approval_id
    pipeline2, _ = _paper_pipeline(tmp_path)
    order = pipeline2.confirm_and_execute(approval_id)
    assert order.success is True


def test_price_drift_fails_closed_at_confirm(monkeypatch, tmp_path):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal()
    store.create(p)
    approval = store.approve(p, approver="human-1")
    intent = ResearchAdvisoryBridge(_defaults()).build_intent(
        p,
        approval,
        equity_usdt=Decimal("100"),
        exit_plan=_exit_plan(),
        reference_price=Decimal("100000"),
    )
    assert intent is not None
    pipeline, exchange = _paper_pipeline(tmp_path)
    result = pipeline.propose(intent)
    assert result.risk_passed is True
    exchange.set_price("BTCUSDT", Decimal("101000"))
    order = pipeline.confirm_and_execute(result.approval.approval_id)
    assert order.success is False


def test_expired_approval_fails_closed_at_confirm(monkeypatch, tmp_path):
    import time

    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    p = _sample_proposal(
        expires_at_utc=datetime.now(timezone.utc)
        + __import__("datetime").timedelta(seconds=2)
    )
    store.create(p)
    approval = store.approve(p, approver="human-1")
    intent = ResearchAdvisoryBridge(_defaults()).build_intent(
        p, approval, equity_usdt=Decimal("100"), exit_plan=_exit_plan()
    )
    assert intent is not None
    pipeline, _ = _paper_pipeline(tmp_path)
    result = pipeline.propose(intent)
    assert result.risk_passed is True
    time.sleep(2.5)
    with pytest.raises(ValueError):
        pipeline.confirm_and_execute(result.approval.approval_id)


def test_rejected_or_expired_proposal_never_reaches_pipeline(monkeypatch, tmp_path):
    monkeypatch.setattr(
        bridge_mod, "ADVISORY_ELIGIBLE_ARTIFACTS", frozenset({"analysis-1"})
    )
    store = AdvisoryProposalStore(tmp_path / "proposals.jsonl")
    expired = _sample_proposal(
        expires_at_utc=datetime(2020, 1, 1, tzinfo=timezone.utc)
    )
    store.create(expired)
    with pytest.raises(ValueError, match="expired"):
        store.approve(expired, approver="human-1")
    bridge = ResearchAdvisoryBridge(_defaults())
    assert (
        bridge.build_intent(
            expired,
            {"proposal_fingerprint": proposal_fingerprint(expired), "version": 1},
            equity_usdt=Decimal("100"),
            exit_plan=_exit_plan(),
        )
        is None
    )
