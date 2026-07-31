from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class RewardConfig:
    lambda_return: float = 1.0
    lambda_drawdown: float = 0.5
    lambda_volatility: float = 0.3
    lambda_cost: float = 0.2


def counterfactual_reward(
    *, ret: float, drawdown: float, volatility: float,
    execution_cost: float, config: RewardConfig,
) -> float:
    return (
        config.lambda_return * ret
        - config.lambda_drawdown * drawdown
        - config.lambda_volatility * volatility
        - config.lambda_cost * execution_cost
    )


class OutcomeRewardHook(Protocol):
    """Real-outcome reward calibration link (Batch 2: interface only, not implemented)."""

    def reward_from_outcome(self, trace_id: str) -> float | None: ...