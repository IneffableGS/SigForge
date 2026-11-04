"""HG-AUDIT-1025-09: the unwired school arms keep their ids (ledger replay updates
their state); the bandit no longer recommends any arm (OI-45)."""

import numpy as np

from sigforge.layer7_evolution.bandit.arms import ARM_IDS, RESERVED_ARM_IDS
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB


def test_reserved_arms_are_the_unwired_schools():
    assert set(RESERVED_ARM_IDS) == {"school_turtle", "school_mean_reversion"}
    assert set(RESERVED_ARM_IDS) <= set(ARM_IDS)


def test_replayed_outcomes_still_update_a_reserved_arm():
    policy = DiscountedLinUCB(arms=ARM_IDS, dim=2, alpha=0.0, gamma=1.0)
    x = np.array([1.0, 0.0])
    for _ in range(20):
        policy.update("school_turtle", x, reward=1.0)
    assert policy.theta("school_turtle")[0] > 0.9
    restored = DiscountedLinUCB.from_state(policy.to_state())
    assert restored.to_state() == policy.to_state()
