from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from sigforge.persistence.signal_store import SignalStore


def _bias_sign(bias: str) -> int:
    if bias in {"bullish", "long"}:
        return 1
    if bias in {"bearish", "short"}:
        return -1
    return 0


def information_coefficient(signals) -> float | None:
    """Pearson correlation between directional sign and forward return."""
    xs: list[float] = []
    ys: list[float] = []
    for sig in signals:
        if sig.return_pct is None:
            continue
        sign = _bias_sign(sig.bias)
        if sign == 0:
            continue
        xs.append(float(sign))
        ys.append(float(sig.return_pct))

    n = len(xs)
    if n < 2:
        return None

    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mean_x) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - mean_y) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return None
    return num / (den_x * den_y)


def rolling_ic_stability(ics: list[float]) -> float | None:
    """Sign-consistency of rolling IC = max(pos_count, neg_count) / nonzero_count.
    Returns 1.0 when all same sign, 0.5 when evenly split. None if <2 nonzero samples.
    """
    signs = [1 if x > 0 else -1 for x in ics if x != 0]
    if len(signs) < 2:
        return None
    pos = sum(1 for s in signs if s > 0)
    neg = len(signs) - pos
    return max(pos, neg) / len(signs)


class AlphaDecayMonitor:
    """Rolling signal decay — hit_rate-0.5 or information coefficient."""

    def __init__(
        self,
        signal_store: SignalStore,
        *,
        window_days: int = 30,
        min_samples: int = 10,
        metric: str = "ic",
    ) -> None:
        self._store = signal_store
        self._window_days = window_days
        self._min_samples = min_samples
        self._metric = metric

    def _signals(self, symbol: str, regime: str):
        since = datetime.now(timezone.utc) - timedelta(days=self._window_days)
        return self._store.evaluated_in_window(
            symbol=symbol,
            regime=regime or None,
            since_iso=since.isoformat(),
        )

    def decay(self, regime: str, symbol: str) -> float:
        signals = self._signals(symbol, regime)
        if len(signals) < self._min_samples:
            return 0.0

        if self._metric == "hit_rate":
            correct = sum(1 for s in signals if s.outcome_correct)
            return correct / len(signals) - 0.5

        ic = information_coefficient(signals)
        return ic if ic is not None else 0.0

    def snapshot(self, symbol: str, regime: str = "") -> dict:
        signals = self._signals(symbol, regime)
        value = self.decay(regime, symbol)
        ic = information_coefficient(signals) if len(signals) >= 2 else None
        hit_rate = None
        if signals:
            correct = sum(1 for s in signals if s.outcome_correct)
            hit_rate = correct / len(signals)
        return {
            "symbol": symbol,
            "regime": regime or "all",
            "decay": value,
            "metric": self._metric,
            "ic": ic,
            "hit_rate": hit_rate,
            "sample_count": len(signals),
            "window_days": self._window_days,
            "min_samples": self._min_samples,
        }
