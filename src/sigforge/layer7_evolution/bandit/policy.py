from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np

from sigforge.layer7_evolution.bandit.arms import RESERVED_ARM_IDS


@dataclass(frozen=True)
class Recommendation:
    arm: str
    probability: float
    confidence: float
    expected_reward: float
    arm_probabilities: dict[str, float]


class BanditPolicy(Protocol):
    def recommend(self, context: np.ndarray) -> Recommendation: ...
    def update(self, arm: str, context: np.ndarray, reward: float) -> None: ...
    def to_state(self) -> dict: ...


class DiscountedLinUCB:
    def __init__(self, arms, dim: int, alpha: float = 1.0, gamma: float = 0.98) -> None:
        self.arms = tuple(arms)
        self.dim = int(dim)
        self.alpha = float(alpha)
        self.gamma = float(gamma)
        self._A = {a: np.eye(dim) for a in self.arms}
        self._b = {a: np.zeros(dim) for a in self.arms}
        # Reserved arms keep their state (ledger replay updates them) but are never
        # recommended; their probability is reported as 0.
        self.selectable = tuple(a for a in self.arms if a not in RESERVED_ARM_IDS)
        if not self.selectable:
            raise ValueError("bandit policy has no selectable arm (all arms are reserved)")

    def theta(self, arm: str) -> np.ndarray:
        return np.linalg.solve(self._A[arm], self._b[arm])

    def _score(self, arm: str, x: np.ndarray) -> float:
        A_inv = np.linalg.inv(self._A[arm])
        mean = float(self.theta(arm) @ x)
        bonus = self.alpha * float(np.sqrt(max(x @ A_inv @ x, 0.0)))
        return mean + bonus

    def recommend(self, context: np.ndarray) -> Recommendation:
        x = np.asarray(context, dtype=float)
        scores = {a: self._score(a, x) for a in self.selectable}
        means = {a: float(self.theta(a) @ x) for a in self.selectable}
        vals = np.array(list(scores.values()))
        shifted = vals - vals.max()
        probs = np.exp(shifted) / np.exp(shifted).sum()
        selectable_probs = dict(zip(self.selectable, (float(p) for p in probs)))
        arm_probs = {a: selectable_probs.get(a, 0.0) for a in self.arms}
        best = max(scores, key=scores.get)
        return Recommendation(
            arm=best,
            probability=arm_probs[best],
            confidence=float(vals.max() - np.partition(vals, -2)[-2]) if len(vals) > 1 else 1.0,
            expected_reward=means[best],
            arm_probabilities=arm_probs,
        )

    def update(self, arm: str, context: np.ndarray, reward: float) -> None:
        x = np.asarray(context, dtype=float)
        g = self.gamma
        self._A[arm] = g * self._A[arm] + (1.0 - g) * np.eye(self.dim) + np.outer(x, x)
        self._b[arm] = g * self._b[arm] + float(reward) * x

    def to_state(self) -> dict:
        return {
            "arms": list(self.arms),
            "dim": self.dim,
            "alpha": self.alpha,
            "gamma": self.gamma,
            "A": {a: self._A[a].tolist() for a in self.arms},
            "b": {a: self._b[a].tolist() for a in self.arms},
        }

    @classmethod
    def from_state(cls, state: dict) -> "DiscountedLinUCB":
        pol = cls(arms=state["arms"], dim=state["dim"], alpha=state["alpha"], gamma=state["gamma"])
        for a in pol.arms:
            pol._A[a] = np.array(state["A"][a], dtype=float)
            pol._b[a] = np.array(state["b"][a], dtype=float)
        return pol