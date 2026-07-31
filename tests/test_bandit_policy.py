import numpy as np
from sigforge.layer7_evolution.bandit.policy import DiscountedLinUCB


def test_recommend_returns_valid_arm_and_probabilities():
    arms = ("a", "b", "c")
    pol = DiscountedLinUCB(arms=arms, dim=2, alpha=1.0, gamma=0.98)
    rec = pol.recommend(np.array([1.0, 0.0]))
    assert rec.arm in arms
    assert 0.0 <= rec.probability <= 1.0
    assert abs(sum(rec.arm_probabilities.values()) - 1.0) < 1e-9


def test_rank_one_update_matches_closed_form():
    pol = DiscountedLinUCB(arms=("a",), dim=2, alpha=0.0, gamma=1.0)
    x = np.array([1.0, 2.0])
    pol.update("a", x, reward=3.0)
    A = np.eye(2) + np.outer(x, x)
    theta_expected = np.linalg.solve(A, 3.0 * x)
    np.testing.assert_allclose(pol.theta("a"), theta_expected, rtol=1e-9)


def test_gamma_discounts_prior_mass():
    pol = DiscountedLinUCB(arms=("a",), dim=1, alpha=0.0, gamma=0.5)
    x = np.array([1.0])
    pol.update("a", x, reward=1.0)
    np.testing.assert_allclose(pol.theta("a"), [0.5], rtol=1e-9)


def test_state_roundtrip():
    pol = DiscountedLinUCB(arms=("a", "b"), dim=2, alpha=1.0, gamma=0.9)
    pol.update("a", np.array([1.0, 1.0]), reward=2.0)
    restored = DiscountedLinUCB.from_state(pol.to_state())
    np.testing.assert_allclose(restored.theta("a"), pol.theta("a"))
    assert restored.gamma == pol.gamma