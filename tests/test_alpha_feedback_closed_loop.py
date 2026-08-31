"""Alpha Feedback Closed Loop integration tests.

Covers: data source -> AlphaScoreSet; AlphaScoreSet -> BanditPrior ->
StrategySelection; ShadowPortfolio -> RewardFeedback -> StrategyScorecard;
policy isolation; execution isolation; fallback behavior.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.application.decision_pipeline import run_alpha_decision
from sigforge.contracts.alpha_decision import AlphaDecisionStatus
from sigforge.layer7_evolution.alpha.strategy_selection import (
    StrategySelectionEngine,
)
from sigforge.layer7_evolution.alpha_feedback_loop import AlphaFeedbackLoop
from sigforge.layer7_evolution.bandit.arms import ARM_IDS
from sigforge.layer7_evolution.bandit.context import CONTEXT_DIM
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB
from sigforge.layer7_evolution.bandit.prior import BanditPriorAdapter
from sigforge.layer7_evolution.bandit.recorder import BanditRecorder
from sigforge.layer7_evolution.bandit.reward import RewardConfig
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from sigforge.layer7_evolution.shadow_evaluation import ShadowEvaluationPipeline


class _FakeLedger:
    def __init__(self) -> None:
        self._records: list[dict] = []

    def append(self, *, trace_id, symbol, kind, payload) -> None:
        self._records.append(
            {
                "trace_id": trace_id,
                "symbol": symbol,
                "kind": kind,
                "payload": payload,
                "created_at": payload.get(
                    "created_at", datetime.now(timezone.utc).isoformat()
                ),
            }
        )

    def by_kind(self, kind: str) -> list[dict]:
        return [r for r in self._records if r["kind"] == kind]

    def by_trace(self, trace_id: str) -> list[dict]:
        return [r for r in self._records if r["trace_id"] == trace_id]


def _paper_records(n: int = 12) -> list[dict]:
    # Time-windowed aggregation uses window_days=30 against the current UTC
    # clock; generate records relative to now so they stay inside the window
    # regardless of wall-clock date (pre-CI test hygiene).
    base = datetime.now(timezone.utc) - timedelta(days=n - 1)
    return [
        {
            "trace_id": f"paper-{i}",
            "symbol": "BTC/USDT",
            "kind": "paper_alpha",
            "regime": "trending",
            "created_at": (base + timedelta(days=i)).isoformat(),
            "payload": {
                "symbol": "BTC/USDT",
                "family": "momentum",
                "pnl": 1.0,
                "return_pct": 0.01 if i % 2 == 0 else -0.002,
                "created_at": (base + timedelta(days=i)).isoformat(),
            },
        }
        for i in range(n)
    ]


def _recorder(ledger: _FakeLedger) -> BanditRecorder:
    return BanditRecorder(
        ledger=ledger,
        policy=DiscountedLinUCB(
            arms=ARM_IDS,
            dim=CONTEXT_DIM,
            alpha=1.0,
            gamma=0.98,
        ),
        scorecard=StrategyScorecard(),
        reward_config=RewardConfig(),
    )


def test_data_source_configured_kinds_feed_alpha_score_set() -> None:
    ledger = _FakeLedger()
    for rec in _paper_records():
        ledger.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    # Default remains shadow_alpha-only (legacy behavior unchanged).
    default_pipeline = ShadowEvaluationPipeline(ledger)
    assert len(default_pipeline.score_set(symbol="BTC/USDT")) == 0
    # Explicit paper_alpha source now feeds AlphaScoreSet.
    pipeline = ShadowEvaluationPipeline(
        ledger,
        source_kinds=("paper_alpha",),
    )
    score_set = pipeline.score_set(symbol="BTC/USDT")
    assert "momentum" in score_set
    assert score_set["momentum"].samples >= 10


def test_bandit_prior_feeds_selection_and_policy_unchanged() -> None:
    ledger = _FakeLedger()
    for rec in _paper_records():
        ledger.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    recorder = _recorder(ledger)
    policy_before = recorder.policy.to_state()

    pipeline = ShadowEvaluationPipeline(
        ledger,
        source_kinds=("paper_alpha",),
    )
    scores = pipeline.score_set(symbol="BTC/USDT")
    prior = BanditPriorAdapter().from_alpha_scores(scores.scores)
    selection = StrategySelectionEngine().select(
        scores,
        bandit_prior=prior,
        regime="trending",
    )
    assert selection.selected
    assert abs(sum(selection.weights.values()) - 1.0) < 1e-9
    assert selection.evidence["momentum"]["bandit_weight"] is not None
    # BanditPriorAdapter is pure: policy state must be identical.
    assert recorder.policy.to_state() == policy_before


def test_shadow_portfolio_to_reward_feedback_updates_scorecard() -> None:
    ledger = _FakeLedger()
    for rec in _paper_records():
        ledger.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    recorder = _recorder(ledger)
    loop = AlphaFeedbackLoop(
        ledger,
        scorecard=recorder.scorecard,
    )
    result = loop.run(
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
        family_arm_map={"momentum": "school_momentum"},
    )
    assert result["observation_only"] is True
    snapshot = result["scorecard_snapshot"]
    assert snapshot["school_momentum"]["samples"] == 1
    # Reward observation recorded, evaluation record written for next round.
    assert len(ledger.by_kind("bandit_outcome_reward")) == 1
    assert len(ledger.by_kind("shadow_alpha")) == 1


def test_policy_unchanged_across_full_loop() -> None:
    ledger = _FakeLedger()
    for rec in _paper_records():
        ledger.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    recorder = _recorder(ledger)
    policy_before = recorder.policy.to_state()
    loop = AlphaFeedbackLoop(ledger, scorecard=recorder.scorecard)
    loop.run(
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
        family_arm_map={"momentum": "school_momentum"},
    )
    assert recorder.policy.to_state() == policy_before


def test_no_execution_side_effects() -> None:
    ledger = _FakeLedger()
    for rec in _paper_records():
        ledger.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    recorder = _recorder(ledger)
    loop = AlphaFeedbackLoop(ledger, scorecard=recorder.scorecard)
    loop.run(
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
        family_arm_map={"momentum": "school_momentum"},
    )
    written_kinds = {r["kind"] for r in ledger._records}
    assert "bandit_settled" not in written_kinds
    assert not (written_kinds & {"order", "trade", "fill", "execution"})


def test_fallback_behavior_without_data() -> None:
    from types import SimpleNamespace

    ledger = _FakeLedger()
    recorder = _recorder(ledger)
    app = SimpleNamespace(
        settings=SimpleNamespace(
            alpha=SimpleNamespace(
                decision=SimpleNamespace(
                    integration_mode="audit_only",
                    source_kinds=["shadow_alpha"],
                )
            )
        ),
        alpha_decision_service=None,
        evaluation_ledger=ledger,
        bandit_recorder=recorder,
    )
    # No service -> graceful skip (no raise), intent untouched.
    intent = SimpleNamespace(
        intent_type="open_long",
        strategy_source=None,
        model_copy=lambda **kw: intent,
    )
    result = run_alpha_decision(
        app, "BTC/USDT", None, {"regime": "trending"}, intent, "t-empty"
    )
    assert result["skipped"] is True
    assert result["error"] == "alpha_decision_service_missing"
    assert result["intent"] is intent


def test_analyze_path_validates_with_paper_alpha_source(tmp_path) -> None:
    from types import SimpleNamespace

    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
    from sigforge.layer7_evolution.alpha.decision_service import (
        AlphaDecisionService,
    )
    from sigforge.persistence.decision_ledger import DecisionLedger

    ledger = _FakeLedger()
    for rec in _paper_records():
        ledger.append(
            trace_id=rec["trace_id"],
            symbol=rec["symbol"],
            kind=rec["kind"],
            payload=rec["payload"],
        )
    decision_ledger = DecisionLedger(tmp_path / "decision.db")
    service = AlphaDecisionService(ledger=decision_ledger)
    app = SimpleNamespace(
        settings=SimpleNamespace(
            alpha=SimpleNamespace(
                decision=SimpleNamespace(
                    integration_mode="audit_only",
                    source_kinds=["paper_alpha"],
                )
            )
        ),
        alpha_decision_service=service,
        evaluation_ledger=ledger,
    )
    intent = TradeIntent(
        intent_id="council-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=0.02),
        exit=ExitSpec(stop_loss_pct=0.02, take_profit_pct=0.06),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="council",
        strategy_source={"hypothesis_id": "h1", "agent_id": "a1"},
    )
    result = run_alpha_decision(
        app, "BTC/USDT", None, {"regime": "trending"}, intent, "t-closed"
    )
    assert result["status"] == AlphaDecisionStatus.VALIDATED.value
    assert result["prior_weights"]  # bandit prior computed and returned
    assert result["intent"] is intent  # audit_only: untouched
