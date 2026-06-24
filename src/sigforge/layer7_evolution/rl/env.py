from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np


class ForecastPositionEnv:
    """Offline position-sizing environment built from evaluated forecast history."""

    SIZE_BUCKETS = (0.0, 0.05, 0.10, 0.15, 0.20)

    def __init__(self, records: list[tuple[float, float]]) -> None:
        self._records = records
        self._idx = 0
        self.observation_space = _Space(shape=(3,))
        self.action_space = _Space(n=len(self.SIZE_BUCKETS))

    def reset(self, *, seed: int | None = None, options=None):
        del seed, options
        self._idx = 0
        return self._obs(), {}

    def step(self, action: int):
        prob, actual_ret = self._records[self._idx]
        size = self.SIZE_BUCKETS[int(action)]
        signed = actual_ret if prob >= 0.5 else -actual_ret
        reward = size * signed - 0.0004 * size
        self._idx += 1
        terminated = self._idx >= len(self._records)
        return self._obs(), float(reward), terminated, False, {}

    def _obs(self) -> np.ndarray:
        if self._idx >= len(self._records):
            return np.zeros(3, dtype=np.float32)
        prob, actual_ret = self._records[self._idx]
        return np.array([prob, actual_ret, abs(prob - 0.5)], dtype=np.float32)


class _Space:
    def __init__(self, shape: tuple[int, ...] | None = None, n: int | None = None) -> None:
        self.shape = shape
        self.n = n


def load_forecast_position_records(db_path: str | Path) -> list[tuple[float, float]]:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT direction_prob, actual_return_pct
            FROM forecast_records
            WHERE outcome_checked = 1
              AND direction_prob IS NOT NULL
              AND actual_return_pct IS NOT NULL
            ORDER BY id
            """
        ).fetchall()
    return [(float(p), float(r) / 100.0) for p, r in rows]
