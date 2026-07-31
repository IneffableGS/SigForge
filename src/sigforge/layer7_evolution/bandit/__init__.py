"""Shadow contextual bandit (observe-only). Default OFF. Not wired to decisions/execution."""
from .arms import ARM_IDS, N_ARMS, arm_index
from .context import CONTEXT_DIM, ContextProvider, ContextV1Provider
from .policy import BanditPolicy, DiscountedLinUCB, Recommendation
from .reward import RewardConfig, OutcomeRewardHook, counterfactual_reward
from .scorecard import StrategyScorecard
from .recorder import BanditRecorder
from .replay import replay_from_records

__all__ = [
    "ARM_IDS", "N_ARMS", "arm_index",
    "CONTEXT_DIM", "ContextProvider", "ContextV1Provider",
    "BanditPolicy", "DiscountedLinUCB", "Recommendation",
    "RewardConfig", "OutcomeRewardHook", "counterfactual_reward",
    "StrategyScorecard", "BanditRecorder", "replay_from_records",
]