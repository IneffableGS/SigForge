"""Historical contextual-bandit records (evaluation ledger) and their replay.

The bandit no longer recommends or records (HG-EVOLVE-1103 D5, OI-45). What
remains reads, voids and replays ``bandit_*`` records already in ledgers: the arm
ids, the policy state model used by ``outcome_replay``, rewards and the scorecard.
"""
from .arms import ARM_IDS, N_ARMS, arm_index
from .context import CONTEXT_DIM
from .policy import DiscountedLinUCB
from .reward import RewardConfig, OutcomeRewardHook, counterfactual_reward
from .scorecard import StrategyScorecard

__all__ = [
    "ARM_IDS", "N_ARMS", "arm_index",
    "CONTEXT_DIM",
    "DiscountedLinUCB",
    "RewardConfig", "OutcomeRewardHook", "counterfactual_reward",
    "StrategyScorecard",
]
