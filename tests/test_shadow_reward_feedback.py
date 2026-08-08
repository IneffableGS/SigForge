"""Phase AL-2 C: Shadow portfolio -> reward hook -> scorecard integration tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.layer7_evolution.bandit.reward import RewardConfig
from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard
from sigforge.layer7_evolution.shadow_feedback import ShadowRewardFeedback
from sigforge.layer7_evolution.shadow_portfolio import (
    ShadowPortfolioMetrics,
    ShadowSeriesStats,
)


class _FakeLedger:
    def __init__(self) -> None:
        self._records: list[dict] = []

    def append(self, *, trace_id, symbol, kind, payload) -> None:
        self._records.append(
            {
                "id": len(self._records) + 1,
                "trace_id": trace_id,
                "symbol": symbol,
                "kind": kind,
                "payload": payload,
                "created_at": payload.get("created_at", "2026-08-08T00:00:00+00:00"),
            }
        )

    def by_kind(self, kind: str) -> list[dict]:
        return [r for r in self._records if r["kind"] == kind]

    def by_trace(self, trace_id: str) -> list[dict]:
        return [r for r in self._records if r["trace_id"] == trace_id]


def _metrics(**strategies: ShadowSeriesStats) -> ShadowPortfolioMetrics:
    return ShadowPortfolioMetrics(
        total_pnl=sum(s.pnl for s in strategies.values()),
        records=sum(s.records for s in strategies.values()),
        days=1,
        window_days=30,
        portfolio=ShadowSeriesStats(),
        strategies=strategies,
        symbols={},
    )


def _stats(return_pct: float = 0.02) -> ShadowSeriesStats:
    return ShadowSeriesStats(
        records=2,
        pnl=3.0,
        return_pct=return_pct,
        volatility=0.05,
        max_drawdown=0.01,
    )


def test_feedback_writes_ledger_and_updates_scorecard() -> None:
    ledger = _FakeLedger()
    scorecard = StrategyScorecard()
    feedback = ShadowRewardFeedback(ledger)
    metrics = _metrics(momentum=_stats())

    result = feedback.feedback_from_metrics(
        metrics,
        family_arm_map={"momentum": "arm_momentum"},
        scorecard=scorecard,
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )

    assert len(result["applied"]) == 1
    assert result["applied"][0]["family"] == "momentum"
    assert result["applied"][0]["arm"] == "arm_momentum"
    # shadow_alpha outcome + bandit_outcome_reward + bandit_settled
    assert len(ledger.by_kind("shadow_alpha")) == 1
    assert len(ledger.by_kind("bandit_outcome_reward")) == 1
    settled = ledger.by_kind("bandit_settled")
    assert len(settled) == 1
    assert settled[0]["payload"]["applied"] is True
    snapshot = scorecard.snapshot()
    assert snapshot["arm_momentum"]["samples"] == 1


def test_reward_value_matches_reward_config() -> None:
    ledger = _FakeLedger()
    feedback = ShadowRewardFeedback(ledger)
    metrics = _metrics(momentum=_stats(return_pct=0.03))
    result = feedback.feedback_from_metrics(
        metrics,
        family_arm_map={"momentum": "arm_momentum"},
        scorecard=StrategyScorecard(),
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )
    # 1.0*0.03 - 0.5*0.01 - 0.3*0.05 - 0.2*0.0 = 0.01
    assert result["rewards"]["momentum"] == pytest.approx(0.01)


def test_idempotent_same_day_skipped() -> None:
    ledger = _FakeLedger()
    scorecard = StrategyScorecard()
    feedback = ShadowRewardFeedback(ledger)
    metrics = _metrics(momentum=_stats())
    now = datetime(2026, 8, 8, tzinfo=timezone.utc)

    first = feedback.feedback_from_metrics(
        metrics,
        family_arm_map={"momentum": "arm_momentum"},
        scorecard=scorecard,
        now=now,
    )
    second = feedback.feedback_from_metrics(
        metrics,
        family_arm_map={"momentum": "arm_momentum"},
        scorecard=scorecard,
        now=now,
    )
    assert len(second["applied"]) == 0
    assert second["skipped"] == ["momentum"]
    assert scorecard.snapshot()["arm_momentum"]["samples"] == 1
    assert len(ledger.by_kind("bandit_outcome_reward")) == 1


def test_missing_arm_is_observation_only() -> None:
    ledger = _FakeLedger()
    result = ShadowRewardFeedback(ledger).feedback_from_metrics(
        _metrics(momentum=_stats(return_pct=0.03)),
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )
    assert result["applied"] == []
    assert result["rewards"]["momentum"] == pytest.approx(0.01)
    assert ledger.by_kind("bandit_settled") == []


def test_verify_scorecard_link() -> None:
    ledger = _FakeLedger()
    scorecard = StrategyScorecard()
    feedback = ShadowRewardFeedback(ledger)
    metrics = _metrics(momentum=_stats(), carry=_stats(return_pct=0.01))
    family_map = {"momentum": "arm_momentum", "carry": "arm_carry"}
    feedback.feedback_from_metrics(
        metrics,
        family_arm_map=family_map,
        scorecard=scorecard,
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )
    verified = feedback.verify_scorecard_link(scorecard, family_map, metrics)
    assert verified["momentum"]["ok"] is True
    assert verified["carry"]["ok"] is True
    assert verified["momentum"]["samples"] == 1


def test_source_kind_configurable() -> None:
    ledger = _FakeLedger()
    feedback = ShadowRewardFeedback(
        ledger,
        reward_config=RewardConfig(),
        config=None,  # default source_kind shadow_alpha
    )
    feedback.feedback_from_metrics(
        _metrics(momentum=_stats()),
        family_arm_map={"momentum": "arm_momentum"},
        scorecard=StrategyScorecard(),
        now=datetime(2026, 8, 8, tzinfo=timezone.utc),
    )
    assert ledger.by_kind("shadow_alpha")[0]["payload"]["family"] == "momentum"
