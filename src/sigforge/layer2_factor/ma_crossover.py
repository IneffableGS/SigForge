"""Generic SMA / event-crossover capability (research/factor layer).

Pure, deterministic, side-effect free. No hypothesis, symbol, venue,
direction, or market concepts here: callers supply plain close series and
integer windows. PIT safety is structural — every function only sees closes
at or before the bar being evaluated, so future data cannot leak by
construction.

Frozen-contract mapping (H03 v1): SMA20/SMA50 + EVENT edge semantics
(prev_fast <= prev_slow and fast > slow for LONG, mirrored for SHORT).
This module does not know H03; it only implements the generic primitive.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CrossoverEvent:
    """One discrete MA crossover event at a signal-bar index."""

    index: int
    direction: int  # +1 LONG (upward cross), -1 SHORT (downward cross)
    prev_fast: float
    prev_slow: float
    fast: float
    slow: float


def sma(closes: list[float], window: int) -> float | None:
    """Simple moving average over the trailing ``window`` closes.

    Returns None when history is insufficient (explicit warm-up: no fake
    values). Raises on non-positive windows.
    """
    if not isinstance(window, int) or isinstance(window, bool) or window <= 0:
        raise ValueError(f"SMA window must be a positive int, got {window!r}")
    if len(closes) < window:
        return None
    total = 0.0
    for value in closes[-window:]:
        total += float(value)
    return total / window


def detect_crossover_events(
    closes: list[float],
    *,
    fast: int,
    slow: int,
) -> list[CrossoverEvent]:
    """Detect discrete MA crossover events (edge semantics, not state).

    LONG fires exactly where prev_fast <= prev_slow and fast > slow;
    SHORT fires exactly where prev_fast >= prev_slow and fast < slow.
    Flat equality never fires. A sustained state above/below fires once
    (re-cross required). Each event depends only on closes[:index+1].
    """
    for name, window in (("fast", fast), ("slow", slow)):
        if not isinstance(window, int) or isinstance(window, bool) or window <= 0:
            raise ValueError(f"{name} window must be a positive int, got {window!r}")
    if fast == slow:
        raise ValueError("fast and slow windows must differ")
    events: list[CrossoverEvent] = []
    lo = max(fast, slow)
    for index in range(lo, len(closes)):
        prev_fast = sma(closes[:index], fast)
        prev_slow = sma(closes[:index], slow)
        cur_fast = sma(closes[:index + 1], fast)
        cur_slow = sma(closes[:index + 1], slow)
        if prev_fast is None or prev_slow is None:
            continue
        if cur_fast is None or cur_slow is None:  # pragma: no cover - guarded by lo
            continue
        if prev_fast <= prev_slow and cur_fast > cur_slow:
            events.append(CrossoverEvent(
                index=index, direction=1,
                prev_fast=prev_fast, prev_slow=prev_slow,
                fast=cur_fast, slow=cur_slow,
            ))
        elif prev_fast >= prev_slow and cur_fast < cur_slow:
            events.append(CrossoverEvent(
                index=index, direction=-1,
                prev_fast=prev_fast, prev_slow=prev_slow,
                fast=cur_fast, slow=cur_slow,
            ))
    return events
