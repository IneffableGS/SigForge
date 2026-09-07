"""Frozen MA5/MA20 event-cross producer for Experiment 0.

Deterministic and certification-free. Never calls StrategyEngine or any
certification/authority/execution module.
"""

from __future__ import annotations

from statistics import fmean

from sigforge.experiments.contracts import (
    ExperimentalEvaluation,
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)
from sigforge.experiments.data_adapter import ExperimentalMarketDataSnapshot


def _simple_ma(closes: list[float], period: int, end: int) -> float | None:
    start = end - period + 1
    if start < 0:
        return None
    return fmean(closes[start : end + 1])


def evaluate_experiment_strategy(
    definition: ExperimentalStrategyDefinition,
    snapshot: ExperimentalMarketDataSnapshot,
) -> ExperimentalEvaluation:
    """Evaluate one closed-candle snapshot against the frozen cross rule."""
    if snapshot.quality_status != "READY":
        return ExperimentalEvaluation(
            action="NO_DECISION",
            reason=f"data not ready: {snapshot.quality_status}: {snapshot.reason}",
        )
    if snapshot.timeframe != definition.timeframe or (
        snapshot.symbol != definition.symbol
    ):
        return ExperimentalEvaluation(
            action="NO_DECISION",
            reason="snapshot symbol/timeframe mismatch",
        )
    closes = [float(bar["close"]) for bar in snapshot.closed_bars]
    t = len(closes) - 1
    if t < definition.ma_slow:
        return ExperimentalEvaluation(
            action="NO_DECISION",
            reason="insufficient bars for MA calculation",
        )

    prev_fast = _simple_ma(closes, definition.ma_fast, t - 1)
    prev_slow = _simple_ma(closes, definition.ma_slow, t - 1)
    cur_fast = _simple_ma(closes, definition.ma_fast, t)
    cur_slow = _simple_ma(closes, definition.ma_slow, t)
    if None in (prev_fast, prev_slow, cur_fast, cur_slow):
        return ExperimentalEvaluation(
            action="NO_DECISION",
            reason="MA history unavailable",
        )

    if prev_fast <= prev_slow and cur_fast > cur_slow:
        action: str = "LONG"
        reason = "golden cross (MA5 crossed above MA20)"
    elif prev_fast >= prev_slow and cur_fast < cur_slow:
        action = "SHORT"
        reason = "death cross (MA5 crossed below MA20)"
    else:
        return ExperimentalEvaluation(
            action="HOLD",
            reason="no new cross",
        )

    signal_open = int(snapshot.closed_bars[-1]["timestamp"])
    signal_close = int(snapshot.latest_closed_close_time or 0)
    decision = ExperimentalStrategyDecision(
        experiment_id=definition.experiment_id,
        strategy_id=definition.strategy_id,
        strategy_version=definition.strategy_version,
        strategy_fingerprint=definition.fingerprint(),
        market_data_fingerprint=snapshot.fingerprint,
        symbol=snapshot.symbol,
        timeframe=snapshot.timeframe,
        signal_candle_open_time=signal_open,
        signal_candle_close_time=signal_close,
        action=action,  # type: ignore[arg-type]
        ma_fast_period=definition.ma_fast,
        ma_slow_period=definition.ma_slow,
        previous_ma_fast=float(prev_fast),
        previous_ma_slow=float(prev_slow),
        current_ma_fast=float(cur_fast),
        current_ma_slow=float(cur_slow),
        reason=reason,
    )
    decision = ExperimentalStrategyDecision(
        **{
            **decision.__dict__,
            "signal_identity": decision._compute_signal_identity(),
            "decision_fingerprint": decision._compute_decision_fingerprint(),
        }
    )
    return ExperimentalEvaluation(
        action=action,  # type: ignore[arg-type]
        reason=reason,
        decision=decision,
    )
