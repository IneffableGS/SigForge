from __future__ import annotations

import numpy as np


class DiscountedLinUCB:
    """Discounted LinUCB state model, kept so ``outcome_replay`` can rebuild the policy
    state from historical ledger records. It no longer recommends (OI-45)."""

    def __init__(self, arms, dim: int, alpha: float = 1.0, gamma: float = 0.98) -> None:
        self.arms = tuple(arms)
        self.dim = int(dim)
        self.alpha = float(alpha)
        self.gamma = float(gamma)
        self._A = {a: np.eye(dim) for a in self.arms}
        self._b = {a: np.zeros(dim) for a in self.arms}

    def theta(self, arm: str) -> np.ndarray:
        return np.linalg.solve(self._A[arm], self._b[arm])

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