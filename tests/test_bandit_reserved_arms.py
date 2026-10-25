"""HG-AUDIT-1025-09: unwired school arms stay in the policy (ledger replay) but are
never recommended."""

import numpy as np
import pytest

from sigforge.layer7_evolution.bandit.arms import ARM_IDS, RESERVED_ARM_IDS, SELECTABLE_ARM_IDS
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB


def test_reserved_arms_are_the_unwired_schools():
    assert set(RESERVED_ARM_IDS) == {"school_turtle", "school_mean_reversion"}
    assert set(SELECTABLE_ARM_IDS) | set(RESERVED_ARM_IDS) == set(ARM_IDS)


def test_a_reserved_arm_is_never_recommended_even_when_it_scores_best():
    policy = DiscountedLinUCB(arms=ARM_IDS, dim=2, alpha=0.0, gamma=1.0)
    x = np.array([1.0, 0.0])
    for _ in range(20):  # replayed ledger outcomes still update the reserved arm
        policy.update("school_turtle", x, reward=1.0)
    assert policy.theta("school_turtle")[0] > 0.9
    rec = policy.recommend(x)
    assert rec.arm in SELECTABLE_ARM_IDS
    assert rec.arm_probabilities["school_turtle"] == 0.0
    assert rec.arm_probabilities["school_mean_reversion"] == 0.0
    assert sum(rec.arm_probabilities.values()) == pytest.approx(1.0)


def test_state_roundtrip_keeps_reserved_arms_unselectable():
    policy = DiscountedLinUCB.from_state(DiscountedLinUCB(arms=ARM_IDS, dim=2).to_state())
    assert policy.selectable == SELECTABLE_ARM_IDS


def test_all_reserved_arms_fail_closed():
    with pytest.raises(ValueError, match="no selectable arm"):
        DiscountedLinUCB(arms=RESERVED_ARM_IDS, dim=2)
