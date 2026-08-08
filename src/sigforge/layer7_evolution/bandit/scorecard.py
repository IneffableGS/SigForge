from __future__ import annotations

import math
from collections.abc import Callable


class _ArmStat:
    __slots__ = ("samples", "hits", "reward_sum", "reward_sq", "reward_ewma")

    def __init__(self) -> None:
        self.samples = 0
        self.hits = 0
        self.reward_sum = 0.0
        self.reward_sq = 0.0
        self.reward_ewma = 0.0


class StrategyScorecard:
    """Per-arm strategy scorecard with optional custom metric registration."""

    def __init__(self, decay: float = 0.9) -> None:
        self.decay = float(decay)
        self._stats: dict[str, _ArmStat] = {}
        self._metrics: dict[str, Callable[[str, _ArmStat], float]] = {}

    def update(self, arm: str, reward: float) -> None:
        st = self._stats.setdefault(arm, _ArmStat())
        if st.samples == 0:
            st.reward_ewma = reward
        else:
            st.reward_ewma = self.decay * st.reward_ewma + (1.0 - self.decay) * reward
        st.samples += 1
        st.hits += 1 if reward > 0 else 0
        st.reward_sum += reward
        st.reward_sq += reward * reward

    def snapshot(self) -> dict:
        out: dict[str, dict] = {}
        for arm, st in self._stats.items():
            mean = st.reward_sum / st.samples
            var = max(st.reward_sq / st.samples - mean * mean, 0.0)
            std = math.sqrt(var)
            out[arm] = {
                "samples": st.samples,
                "hit_rate": st.hits / st.samples,
                "reward_mean": mean,
                "reward_ewma": st.reward_ewma,
                "risk_adjusted": mean / std if std > 1e-12 else 0.0,
            }
        if self._metrics:
            metric_section = {mname: {} for mname in self._metrics}
            for arm, st in self._stats.items():
                for mname, fn in self._metrics.items():
                    try:
                        metric_section[mname][arm] = float(fn(arm, st))
                    except Exception:  # noqa: BLE001 - a metric must not break snapshots
                        metric_section[mname][arm] = None
            out["metrics"] = metric_section
        return out

    def register_metric(
        self,
        name: str,
        fn: Callable[[str, _ArmStat], float],
    ) -> None:
        """Register a custom per-arm metric computed from the arm stats.

        ``fn(arm, stat)`` returns a float; results appear under
        ``snapshot()['metrics'][name][arm]``. Re-registering a name raises.
        """

        if not callable(fn):
            raise TypeError("metric fn must be callable")
        if name in self._metrics:
            raise ValueError(f"metric already registered: {name}")
        self._metrics[name] = fn
