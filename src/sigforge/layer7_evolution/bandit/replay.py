from __future__ import annotations

import numpy as np

from .policy import BanditPolicy
from .reward import RewardConfig, counterfactual_reward
from .scorecard import StrategyScorecard


def replay_from_records(records, *, policy: BanditPolicy,
                        scorecard: StrategyScorecard, reward_config: RewardConfig) -> dict:
    """Offline replay for backtest / cold-start. Deterministic given records."""
    for rec in records:
        context = np.array(rec["context"], dtype=float)
        recommendation = policy.recommend(context)
        arm = recommendation.arm
        ret = (rec["price_after"] - rec["price_at_signal"]) / rec["price_at_signal"]
        reward = counterfactual_reward(
            ret=ret, drawdown=rec["drawdown"], volatility=rec["volatility"],
            execution_cost=rec["execution_cost"], config=reward_config,
        )
        policy.update(arm, context, reward)
        scorecard.update(arm, reward)
    return scorecard.snapshot()