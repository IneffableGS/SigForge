"""GATE-E1: data layer -> causal feature -> signal -> strategy -> decision -> intent."""

from __future__ import annotations

import ast
from decimal import Decimal
from pathlib import Path

from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.data_adapter import build_snapshot_from_raw
from sigforge.experiments.guard import guard_experimental_intent
from sigforge.experiments.lifecycle import ExperimentLifecycle
from sigforge.experiments.signal import (
    build_experimental_signal,
    build_feature_frame,
)
from sigforge.experiments.store import ExperimentalStore
from sigforge.experiments.strategy_chain import (
    SIGNAL_SIZE_PCT_EQUITY,
    evaluate_signal_strategy,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context

FIRST_OPEN_MS = 1_700_000_000_000
INTERVAL_MS = 300_000

UP_CLOSES = [100.0] * 25 + [101.0] * 5
BIG_UP_CLOSES = [100.0] * 25 + [102.0] * 5
DOWN_CLOSES = [100.0] * 25 + [99.0] * 5
FLAT_CLOSES = [100.0] * 30


def _bars(closes: list[float]) -> list[dict]:
    bars = []
    for i, close in enumerate(closes):
        bars.append(
            {
                "timestamp": FIRST_OPEN_MS + i * INTERVAL_MS,
                "open": close - 0.1,
                "high": close + 0.2,
                "low": close - 0.3,
                "close": close,
                "volume": 1.0,
            }
        )
    return bars


def _close_time(bars: list[dict], index: int = -1) -> int:
    return int(bars[index]["timestamp"]) + INTERVAL_MS


def _snapshot(closes: list[float], *, bars: list[dict] | None = None):
    bars = bars if bars is not None else _bars(closes)
    return build_snapshot_from_raw(
        symbol="SOLUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_close_time(bars),
    )


def _definition(**overrides) -> ExperimentalStrategyDefinition:
    base = {
        "experiment_id": "exp-signal-1",
        "strategy_id": "mom-causal-1",
        "strategy_version": "v1",
    }
    base.update(overrides)
    return ExperimentalStrategyDefinition(**base)


def _admitted_store(tmp_path, definition: ExperimentalStrategyDefinition):
    store = ExperimentalStore(tmp_path / "experiments.jsonl")
    store.add_definition(definition)
    store.approve(definition, approver="human-gate-e1")
    return store


def test_signal_strategy_produces_long_decision_with_full_provenance() -> None:
    definition = _definition()
    snapshot = _snapshot(UP_CLOSES)
    frame = build_feature_frame(snapshot)
    signal = build_experimental_signal(snapshot)
    assert frame is not None and signal is not None

    evaluation = evaluate_signal_strategy(definition, snapshot)
    assert evaluation.action == "LONG"
    decision = evaluation.decision
    assert decision is not None
    assert decision.action == "LONG"
    assert decision.experiment_id == "exp-signal-1"
    assert decision.symbol == "SOLUSDT"
    assert decision.timeframe == "5m"
    assert decision.signal_candle_close_time == snapshot.latest_closed_close_time
    assert decision.strategy_fingerprint == definition.fingerprint()
    assert decision.market_data_fingerprint == snapshot.fingerprint
    assert decision.feature_fingerprint == frame.feature_fingerprint
    assert decision.signal_fingerprint == signal.signal_fingerprint
    for value in (
        decision.feature_fingerprint,
        decision.signal_fingerprint,
        decision.strategy_fingerprint,
        decision.decision_fingerprint,
        decision.signal_identity,
    ):
        assert len(value) == 64


def test_confidence_is_derived_from_the_driving_feature() -> None:
    """0.5 + |momentum_24| / scale, quantized; never the legacy constant."""
    small = evaluate_signal_strategy(_definition(), _snapshot(UP_CLOSES)).decision
    bigger = evaluate_signal_strategy(_definition(), _snapshot(BIG_UP_CLOSES)).decision
    assert small is not None and bigger is not None
    assert small.confidence == Decimal("0.700000")
    assert bigger.confidence == Decimal("0.900000")
    assert small.confidence != Decimal("0.6")
    assert bigger.confidence > small.confidence


def test_risk_budget_is_derived_from_stop_distance_and_size() -> None:
    definition = _definition()
    decision = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    assert decision is not None
    assert decision.size_pct_equity == SIGNAL_SIZE_PCT_EQUITY
    assert decision.risk_budget_pct == definition.sl_pct * SIGNAL_SIZE_PCT_EQUITY


def test_negative_signal_produces_short_decision() -> None:
    evaluation = evaluate_signal_strategy(_definition(), _snapshot(DOWN_CLOSES))
    assert evaluation.action == "SHORT"
    assert evaluation.decision is not None
    assert evaluation.decision.action == "SHORT"


def test_flat_signal_is_hold_without_decision() -> None:
    evaluation = evaluate_signal_strategy(_definition(), _snapshot(FLAT_CLOSES))
    assert evaluation.action == "HOLD"
    assert evaluation.decision is None
    assert evaluation.signal is not None and evaluation.signal.value == 0


def test_non_ready_snapshot_is_no_decision() -> None:
    snapshot = build_snapshot_from_raw(
        symbol="SOLUSDT", timeframe="5m", bars=[], observed_at_ms=1
    )
    evaluation = evaluate_signal_strategy(_definition(), snapshot)
    assert evaluation.action == "NO_DECISION"
    assert evaluation.decision is None
    assert "DATA_UNAVAILABLE" in evaluation.reason


def test_decision_fingerprint_is_deterministic() -> None:
    definition = _definition()
    one = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    two = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    assert one is not None and two is not None
    assert one.decision_fingerprint == two.decision_fingerprint
    assert one.signal_identity == two.signal_identity


def test_decision_fingerprint_changes_with_signal() -> None:
    definition = _definition()
    long_decision = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    short_decision = evaluate_signal_strategy(
        definition, _snapshot(DOWN_CLOSES)
    ).decision
    assert long_decision is not None and short_decision is not None
    assert long_decision.decision_fingerprint != short_decision.decision_fingerprint
    assert long_decision.signal_identity != short_decision.signal_identity


def test_decision_fingerprint_changes_with_strategy_version() -> None:
    snapshot = _snapshot(UP_CLOSES)
    one = evaluate_signal_strategy(_definition(), snapshot).decision
    two = evaluate_signal_strategy(
        _definition(strategy_version="v2"), snapshot
    ).decision
    assert one is not None and two is not None
    assert one.decision_fingerprint != two.decision_fingerprint


def test_decision_fingerprint_binds_the_absolute_market_snapshot() -> None:
    """Same relative feature state at a different price is still a new decision."""
    definition = _definition()
    scaled = [50.0] * 25 + [50.5] * 5
    base = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    other = evaluate_signal_strategy(definition, _snapshot(scaled)).decision
    assert base is not None and other is not None
    assert base.feature_fingerprint == other.feature_fingerprint
    assert base.market_data_fingerprint != other.market_data_fingerprint
    assert base.decision_fingerprint != other.decision_fingerprint
    assert base.signal_identity != other.signal_identity


def test_chain_links_every_stage_fingerprint() -> None:
    """Data layer -> feature -> signal -> strategy -> decision provenance chain."""
    definition = _definition()
    snapshot = _snapshot(UP_CLOSES)
    frame = build_feature_frame(snapshot)
    signal = build_experimental_signal(snapshot)
    decision = evaluate_signal_strategy(definition, snapshot).decision
    assert frame is not None and signal is not None and decision is not None

    assert frame.market_data_fingerprint == snapshot.fingerprint
    assert signal.market_data_fingerprint == frame.market_data_fingerprint
    assert signal.feature_fingerprint == frame.feature_fingerprint
    assert decision.market_data_fingerprint == snapshot.fingerprint
    assert decision.feature_fingerprint == frame.feature_fingerprint
    assert decision.signal_fingerprint == signal.signal_fingerprint
    assert decision.strategy_fingerprint == definition.fingerprint()


def test_no_lookahead_future_bars_do_not_change_historical_signal() -> None:
    """A signal at bar 29 is identical whether or not bars 30+ exist."""
    bars = _bars([100.0] * 25 + [101.0] * 5 + [102.0] * 5)
    boundary = _close_time(bars, 29)
    prefix = build_snapshot_from_raw(
        symbol="SOLUSDT", timeframe="5m", bars=bars[:30], observed_at_ms=boundary
    )
    with_future = build_snapshot_from_raw(
        symbol="SOLUSDT", timeframe="5m", bars=bars, observed_at_ms=boundary
    )
    assert prefix.fingerprint == with_future.fingerprint

    prefix_signal = build_experimental_signal(prefix)
    future_signal = build_experimental_signal(with_future)
    assert prefix_signal is not None and future_signal is not None
    assert prefix_signal.signal_fingerprint == future_signal.signal_fingerprint
    assert prefix_signal.signal_candle_close_time == boundary

    definition = _definition()
    prefix_decision = evaluate_signal_strategy(definition, prefix).decision
    future_decision = evaluate_signal_strategy(definition, with_future).decision
    assert prefix_decision is not None and future_decision is not None
    assert prefix_decision.decision_fingerprint == future_decision.decision_fingerprint


def test_changed_future_bars_do_not_change_historical_decision() -> None:
    base = [100.0] * 25 + [101.0] * 5
    bars_a = _bars(base + [102.0] * 5)
    bars_b = _bars(base + [90.0] * 5)
    boundary = _close_time(bars_a, 29)
    definition = _definition()

    decision_a = evaluate_signal_strategy(
        definition,
        build_snapshot_from_raw(
            symbol="SOLUSDT", timeframe="5m", bars=bars_a, observed_at_ms=boundary
        ),
    ).decision
    decision_b = evaluate_signal_strategy(
        definition,
        build_snapshot_from_raw(
            symbol="SOLUSDT", timeframe="5m", bars=bars_b, observed_at_ms=boundary
        ),
    ).decision
    assert decision_a is not None and decision_b is not None
    assert decision_a.decision_fingerprint == decision_b.decision_fingerprint


def test_decision_builds_experimental_trade_intent(tmp_path) -> None:
    definition = _definition()
    store = _admitted_store(tmp_path, definition)
    lifecycle = ExperimentLifecycle(store, definition)
    decision = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    assert decision is not None
    assert lifecycle.mark_signal(decision) == []

    intent, reasons = lifecycle.prepare_intent(decision)
    assert reasons == []
    assert intent is not None
    assert intent.intent_source.value == "EXPERIMENTAL"
    assert intent.alpha_ref is None
    assert intent.signal_ref is None
    assert intent.prediction_ref is None
    assert 0.0 <= intent.confidence <= 1.0
    assert intent.leverage == definition.leverage

    source = intent.strategy_source or {}
    assert source["experiment_id"] == "exp-signal-1"
    assert source["strategy_fingerprint"] == definition.fingerprint()
    assert source["decision_fingerprint"] == decision.decision_fingerprint
    assert source["market_data_fingerprint"] == decision.market_data_fingerprint
    assert source["signal_identity"] == decision.signal_identity
    assert source["max_holding_seconds"] == definition.max_holding_seconds
    assert source["signal_fingerprint"] == decision.signal_fingerprint
    assert source["feature_fingerprint"] == decision.feature_fingerprint
    assert source["signal_name"] == decision.signal_name


def test_intent_passes_the_existing_experimental_guard(tmp_path) -> None:
    definition = _definition()
    store = _admitted_store(tmp_path, definition)
    lifecycle = ExperimentLifecycle(store, definition)
    decision = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    assert decision is not None
    assert lifecycle.mark_signal(decision) == []
    intent, reasons = lifecycle.prepare_intent(decision)
    assert intent is not None and reasons == []

    admission = store.admission_for(definition.experiment_id)
    assert guard_experimental_intent(intent, admission) == []


def test_intent_is_rejected_without_admission(tmp_path) -> None:
    definition = _definition()
    store = ExperimentalStore(tmp_path / "experiments.jsonl")
    store.add_definition(definition)
    lifecycle = ExperimentLifecycle(store, definition)
    decision = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    assert decision is not None
    assert lifecycle.mark_signal(decision) == []
    intent, reasons = lifecycle.prepare_intent(decision)
    assert intent is None
    assert any("admission" in reason for reason in reasons)


def test_experimental_guard_still_enforces_caps(tmp_path) -> None:
    definition = _definition()
    store = _admitted_store(tmp_path, definition)
    lifecycle = ExperimentLifecycle(store, definition)
    decision = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    assert decision is not None
    assert lifecycle.mark_signal(decision) == []
    intent, reasons = lifecycle.prepare_intent(decision)
    assert intent is not None and reasons == []
    admission = store.admission_for(definition.experiment_id)

    over_notional = intent.model_copy(deep=True)
    over_notional.entry = over_notional.entry.model_copy(
        update={"notional_usdt": Decimal("51")}
    )
    assert guard_experimental_intent(over_notional, admission) != []

    wrong_leverage = intent.model_copy(update={"leverage": 3})
    assert guard_experimental_intent(wrong_leverage, admission) != []


def test_chain_modules_do_not_import_production_authority() -> None:
    experiments_dir = (
        Path(__file__).resolve().parents[1] / "src" / "sigforge" / "experiments"
    )
    forbidden = (
        "certification",
        "candidate",
        "layer5_execution",
        "strategy_engine.engine",
        "strategy_intent_resolver",
        "alpha",
    )
    for name in ("signal.py", "strategy_chain.py"):
        tree = ast.parse((experiments_dir / name).read_text(encoding="utf-8"))
        imported: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
            elif isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
        for module in imported:
            for token in forbidden:
                assert token not in module, f"{name} must not import {module}"


def test_chain_is_repeatable_with_identical_intent(tmp_path) -> None:
    definition = _definition()

    def _run(run_dir) -> dict:
        store = _admitted_store(run_dir, definition)
        lifecycle = ExperimentLifecycle(store, definition)
        decision = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
        assert decision is not None
        assert lifecycle.mark_signal(decision) == []
        intent, reasons = lifecycle.prepare_intent(decision)
        assert intent is not None and reasons == []
        return {
            "strategy_source": intent.strategy_source,
            "confidence": intent.confidence,
            "leverage": intent.leverage,
            "entry": intent.entry.model_dump(mode="json"),
            "exit": intent.exit.model_dump(mode="json"),
            "intent_type": intent.intent_type.value,
        }

    assert _run(tmp_path / "run-a") == _run(tmp_path / "run-b")


def _paper_pipeline(tmp_path) -> ExecutionPipeline:
    exchange = FakeExchange(
        balance=Decimal("10000"), prices={"SOLUSDT": Decimal("100")}
    )
    repo = Repository(tmp_path / "sigforge.db")
    return ExecutionPipeline(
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


def test_chain_reaches_paper_pipeline_hitl_approval(tmp_path) -> None:
    """Paper mode only: the existing spine must produce a PendingApproval."""
    definition = _definition()
    store = _admitted_store(tmp_path, definition)
    lifecycle = ExperimentLifecycle(store, definition)
    decision = evaluate_signal_strategy(definition, _snapshot(UP_CLOSES)).decision
    assert decision is not None
    assert lifecycle.mark_signal(decision) == []
    intent, reasons = lifecycle.prepare_intent(decision)
    assert intent is not None and reasons == []

    pipeline = _paper_pipeline(tmp_path)
    proposal = pipeline.propose(intent, trace_id="gate-e1-paper")
    assert proposal.approval is not None
    assert proposal.intent is not None
    assert proposal.intent.intent_source.value == "EXPERIMENTAL"
