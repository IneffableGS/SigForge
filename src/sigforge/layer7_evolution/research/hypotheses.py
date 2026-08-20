"""Pre-registered falsifiable alpha hypotheses (PHASE 10B-3).

Every signal is a pure causal function ``(bars, aux, index) -> {-1, 0, 1}``. It
may only read ``bars[:index+1]`` (and ``aux`` series up to ``index``). Parameters
are fixed a-priori; the evaluator never tunes them to pass certification.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Sequence

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.evaluator import SignalFn, causal_regime
from sigforge.layer7_evolution.research.strategy_hypothesis import (
    StrategyHypothesis,
    StrategyHypothesisRegistry,
)


def _closes(bars: Sequence[OHLCVBar]) -> list[float]:
    return [b.close for b in bars]


def compute_rsi(closes: Sequence[float], period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    segment = closes[-(period + 1) :]
    gains = 0.0
    losses = 0.0
    for i in range(1, len(segment)):
        delta = segment[i] - segment[i - 1]
        if delta >= 0:
            gains += delta
        else:
            losses -= delta
    if losses == 0:
        return 100.0 if gains > 0 else 50.0
    rs = gains / losses
    return 100.0 * rs / (1.0 + rs)


def momentum_signal(
    bars: Sequence[OHLCVBar],
    aux: dict[str, Sequence[float] | None],
    index: int,
    *,
    lookback: int = 24,
    threshold: float = 0.005,
) -> int:
    window = bars[: index + 1]
    if len(window) < lookback + 1:
        return 0
    closes = _closes(window)
    base = closes[-1 - lookback]
    if base <= 0:
        return 0
    ret = closes[-1] / base - 1
    if ret > threshold:
        return 1
    if ret < -threshold:
        return -1
    return 0


def mean_reversion_signal(
    bars: Sequence[OHLCVBar],
    aux: dict[str, Sequence[float] | None],
    index: int,
    *,
    period: int = 14,
    oversold: float = 30.0,
    overbought: float = 70.0,
) -> int:
    window = bars[: index + 1]
    rsi = compute_rsi(_closes(window), period)
    if rsi is None:
        return 0
    if rsi < oversold:
        return 1
    if rsi > overbought:
        return -1
    return 0


def volatility_breakout_signal(
    bars: Sequence[OHLCVBar],
    aux: dict[str, Sequence[float] | None],
    index: int,
    *,
    lookback: int = 20,
) -> int:
    window = bars[: index + 1]
    if len(window) < lookback + 1:
        return 0
    prior = window[-lookback - 1 : -1]
    prev_high = max(b.high for b in prior)
    prev_low = min(b.low for b in prior)
    close = window[-1].close
    if close > prev_high:
        return 1
    if close < prev_low:
        return -1
    return 0


def regime_momentum_signal(
    bars: Sequence[OHLCVBar],
    aux: dict[str, Sequence[float] | None],
    index: int,
    *,
    lookback: int = 24,
    threshold: float = 0.005,
) -> int:
    if causal_regime(bars, index) != "trending":
        return 0
    return momentum_signal(bars, aux, index, lookback=lookback, threshold=threshold)


def funding_contrarian_signal(
    bars: Sequence[OHLCVBar],
    aux: dict[str, Sequence[float] | None],
    index: int,
    *,
    long_threshold: float = -0.0005,
    short_threshold: float = 0.0005,
) -> int:
    funding = aux.get("funding")
    if funding is None or index >= len(funding):
        return 0
    rate = funding[index]
    if rate is None or not math.isfinite(rate):
        return 0
    if rate < long_threshold:
        return 1
    if rate > short_threshold:
        return -1
    return 0


def _hypothesis(hypothesis_id: str, name: str, direction_scope: str, entry_rule: str, rationale: str) -> StrategyHypothesis:
    return StrategyHypothesis(
        hypothesis_id=hypothesis_id,
        market="crypto_perp",
        symbol_scope=("SOL/USDT",),
        direction_scope=direction_scope,
        feature_set="ohlcv",
        label_definition="close-to-close forward return; entry at next-bar open",
        prediction_horizon=12,
        intended_holding_period=12,
        entry_rule=entry_rule,
        exit_rule="fixed horizon close",
        expected_edge_definition="mean net bps per round-trip trade",
        cost_model_version="canonical-v1",
        regime_scope=("all",),
        evidence_version="",
        model_version="",
        feature_version="",
        research_window="2020-09-14/2026-08-16",
        validation_protocol="purged non-overlapping walk-forward + bootstrap CI",
        economic_rationale=rationale,
    )


def builtin_hypotheses() -> list[tuple[StrategyHypothesis, SignalFn]]:
    """Return the pre-registered PHASE 10B hypothesis catalog (fixed parameters)."""
    return [
        (
            _hypothesis(
                "MOM-1",
                "Time-series momentum",
                "both",
                "24-bar return sign beyond 0.5%",
                "Persistent trend autocorrelation: winners keep winning and losers keep losing "
                "over a 12h horizon; capturing the sign of the trailing 24h drift is a "
                "falsifiable directional claim.",
            ),
            momentum_signal,
        ),
        (
            _hypothesis(
                "MR-1",
                "RSI mean reversion",
                "both",
                "RSI(14) < 30 long / > 70 short",
                "Extreme RSI marks short-term overreaction; mean-reverting pressure should "
                "produce a positive expected return over the next 12h when entering counter "
                "to the extreme.",
            ),
            mean_reversion_signal,
        ),
        (
            _hypothesis(
                "VOLB-1",
                "Donchian volatility breakout",
                "both",
                "close breaks prior 20-bar high/low",
                "A close beyond the prior 20-bar range signals a volatility expansion that "
                "tends to continue directionally over the following 12h.",
            ),
            volatility_breakout_signal,
        ),
        (
            _hypothesis(
                "RGMOM-1",
                "Regime-conditioned momentum",
                "both",
                "trending regime only; 24-bar return sign",
                "Momentum is theoretically regime-dependent: it should carry in trending "
                "markets and mean-revert in ranging markets. Conditioning on a causal "
                "trending label isolates the state where momentum has a mechanism.",
            ),
            regime_momentum_signal,
        ),
        (
            _hypothesis(
                "FUND-1",
                "Funding-rate contrarian carry",
                "both",
                "funding < -0.05% long / > +0.05% short",
                "Extreme funding reflects crowded leverage. Taking the opposite side earns "
                "the funding payment and a potential crowding unwind over the holding period.",
            ),
            funding_contrarian_signal,
        ),
    ]


def build_builtin_registry() -> StrategyHypothesisRegistry:
    registry = StrategyHypothesisRegistry()
    for hypothesis, _ in builtin_hypotheses():
        registry.register(hypothesis)
    return registry


def builtin_hypotheses_for_horizon(
    horizon: int,
) -> list[tuple[StrategyHypothesis, SignalFn]]:
    """Clone the pre-registered catalog at a different fixed horizon."""
    return [
        (
            replace(
                hypothesis,
                prediction_horizon=horizon,
                intended_holding_period=horizon,
            ),
            signal_fn,
        )
        for hypothesis, signal_fn in builtin_hypotheses()
    ]
