"""Commit F: full Experiment 0 paper E2E + governance isolation guards.

Paper/FakeExchange only. Proves the engineering chain through the existing
Frozen Execution Spine; never produces AlphaEvidence/Certification/Candidate.
"""

from __future__ import annotations

import ast
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.position_lifecycle import (
    ExitReason,
    PositionManager,
)
from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.data_adapter import build_snapshot_from_hub
from sigforge.experiments.lifecycle import ExperimentLifecycle
from sigforge.experiments.store import ExperimentalStore
from sigforge.experiments.strategy import evaluate_experiment_strategy
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context


def _golden_snapshot() -> MarketSnapshot:
    closes = [100.0] * 16 + [90.0, 88.0, 86.0, 84.0, 200.0]
    first = 1_700_000_000_000
    bars = []
    for i, close in enumerate(closes):
        bars.append(
            OHLCVBar(
                timestamp=first + i * 300_000,
                open=close - 0.1,
                high=close + 0.2,
                low=close - 0.3,
                close=close,
                volume=1.0,
            )
        )
    return MarketSnapshot(symbol="SOLUSDT", timeframe="5m", ohlcv=bars)


def _paper_pipeline(tmp_path) -> ExecutionPipeline:
    exchange = FakeExchange(
        balance=Decimal("10000"),
        prices={"SOLUSDT": Decimal("100")},
    )
    repo = Repository(tmp_path / "sigforge.db")
    pipe = ExecutionPipeline(
        exchange,
        repo,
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
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        trading_context=make_paper_trading_context(),
    )
    return pipe


def test_experiment0_paper_round_trip_chain(tmp_path) -> None:
    definition = ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )
    store = ExperimentalStore(tmp_path / "experiments.jsonl")
    store.add_definition(definition)
    store.approve(definition, approver="human-1")
    lifecycle = ExperimentLifecycle(store, definition)

    observed_at = (
        1_700_000_000_000 + 21 * 300_000 + 1000
    )
    snap = build_snapshot_from_hub(
        _golden_snapshot(),
        expected_symbol="SOLUSDT",
        expected_timeframe="5m",
        observed_at_ms=observed_at,
    )
    assert snap.quality_status == "READY"
    evaluation = evaluate_experiment_strategy(definition, snap)
    assert evaluation.action == "LONG"
    decision = evaluation.decision
    assert decision is not None

    assert lifecycle.mark_signal(decision) == []
    intent, reasons = lifecycle.prepare_intent(decision)
    assert intent is not None and reasons == []
    assert intent.intent_source.value == "EXPERIMENTAL"

    pipe = _paper_pipeline(tmp_path)
    trace_id = "exp0-paper-e2e"
    proposal = pipe.propose(intent, trace_id=trace_id)
    assert proposal.approval is not None
    entry = pipe.confirm_and_execute(proposal.approval.approval_id, trace_id=trace_id)
    assert entry.success is True
    assert lifecycle.on_entry_fill(entry) is True

    manager = PositionManager()
    controller = ExitController(manager=manager, oms=pipe.oms)
    ok, msg = controller.register_open_from_fill(
        position_id="exp0-pos",
        symbol="SOLUSDT",
        side="long",
        intent=intent,
        order_result=entry,
    )
    assert ok, msg
    pos = controller.manager.get("exp0-pos")
    assert pos is not None and pos.state.value == "open"
    assert pos.max_holding_seconds == 1800

    # Max-hold exit via the single exit authority (paper reduce-only close).
    assert lifecycle.on_exit_request() is True  # store ENTERED -> EXIT_PENDING
    outcome = controller.handle_exit_trigger(
        position_id="exp0-pos",
        trigger=ExitReason.MAX_HOLDING,
    )
    assert outcome.action == "closed", outcome.reason
    closed = controller.manager.get("exp0-pos")
    assert closed.state.value == "closed"
    assert outcome.order is not None
    assert lifecycle.on_exit_fill(outcome.order) is True

    ledger = DecisionLedger(tmp_path / "decision.db")

    app = SimpleNamespace(
        decision_ledger=ledger,
        data_dir=tmp_path,
    )
    closure = record_post_trade_closure(
        app,
        correlation_id=trace_id,
        intent=intent,
        order=outcome.order,
        evaluation_kind="experimental_strategy_outcome",
    )
    assert closure["status"] == "RECORDED", closure
    assert lifecycle.record_reconciliation("PASS") is True
    assert lifecycle.record_outcome() is True
    assert lifecycle.record_evaluation() is True
    assert lifecycle.complete() is True

    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    rows = evaluation.by_kind("experimental_strategy_outcome")
    assert len(rows) == 1
    assert rows[0]["payload"]["experiment_id"] == "exp-0"
    assert lifecycle.status == "EXPERIMENT_COMPLETED"


def test_experiments_modules_are_governance_isolated() -> None:
    repo_root = Path(__file__).resolve().parents[1] / "src"
    experiments_dir = repo_root / "sigforge" / "experiments"
    forbidden = (
        "certification_decision",
        "research_certification",
        "candidate_lifecycle",
        "evidence_envelope",
        "layer5_execution",
        "strategy_engine.engine",
        "alpha.canonical",
    )
    for path in experiments_dir.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                for token in forbidden:
                    assert token not in node.module, (
                        f"{path.name} must not import {node.module}"
                    )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for token in forbidden:
                        assert token not in alias.name
