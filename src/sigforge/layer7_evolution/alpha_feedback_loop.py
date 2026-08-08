"""Alpha Feedback Closed Loop (production hardening unit).

Outcome/evaluation data -> portfolio metrics -> reward observation ->
StrategyScorecard statistics. Observation-only by design:

  - scorecard statistics and reward observations are allowed;
  - policy.update / bandit settle / arm weight changes / TradeIntent /
    execution are forbidden here.

The loop never runs automatically in analyze; it is an explicitly invoked
service (CLI / runbook). ``family_arm_map`` is an explicit caller-provided
mapping; when absent the loop records observations only (no scorecard update),
so no arm identity is ever guessed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sigforge.layer7_evolution.shadow_feedback import (
    ShadowRewardFeedback,
    ShadowRewardFeedbackConfig,
)
from sigforge.layer7_evolution.shadow_portfolio import (
    ShadowPortfolioConfig,
    ShadowPortfolioService,
)


@dataclass(frozen=True)
class AlphaFeedbackLoopConfig:
    source_kinds: tuple[str, ...] = (
        "paper_alpha",
        "ft_shadow_alpha",
        "shadow_alpha",
    )
    # Reward observations / evaluation records are written under this kind so
    # the next analyze round can consume them through ShadowEvaluationPipeline.
    reward_source_kind: str = "shadow_alpha"
    window_days: int = 30


class AlphaFeedbackLoop:
    """Explicitly invoked feedback loop: outcome -> scorecard observation."""

    def __init__(
        self,
        ledger: Any,
        *,
        scorecard: Any | None = None,
        config: AlphaFeedbackLoopConfig | None = None,
    ) -> None:
        self._ledger = ledger
        self._scorecard = scorecard
        self._config = config or AlphaFeedbackLoopConfig()

    def run(
        self,
        *,
        now: datetime | None = None,
        family_arm_map: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Aggregate outcomes and feed reward observations into the scorecard."""

        portfolio = ShadowPortfolioService(
            self._ledger,
            config=ShadowPortfolioConfig(
                window_days=self._config.window_days
            ),
            source_kinds=self._config.source_kinds,
        )
        metrics = portfolio.metrics(now=now)

        feedback = ShadowRewardFeedback(
            self._ledger,
            config=ShadowRewardFeedbackConfig(
                source_kind=self._config.reward_source_kind,
                write_settled=False,
            ),
        )
        result = feedback.feedback_from_metrics(
            metrics,
            family_arm_map=family_arm_map,
            scorecard=self._scorecard,
            now=now,
        )
        return {
            "metrics": metrics.to_dict(),
            "feedback": result,
            "scorecard_snapshot": (
                self._scorecard.snapshot()
                if self._scorecard is not None
                else None
            ),
            "observation_only": True,
        }
