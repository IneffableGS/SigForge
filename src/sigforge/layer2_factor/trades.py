"""Trades-based orderbook factors (Sprint 3C Commit 3).

``ob_cvd_slope_1m`` is the linear slope of the rolling CVD series (buy_vol -
sell_vol) computed ONLY from the reliable aggTrade ``m`` direction flag.
It is never derived from orderbook diffs; empty stores yield {} (no invented
values).
"""

from __future__ import annotations

from typing import Any

TRADES_FACTOR_IDS: list[str] = ["ob_cvd_slope_1m"]


def _linear_slope(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 0:
        return None
    return num / den


def compute_cvd_slope(
    store: Any,
    symbol: str,
    *,
    window_sec: int = 60,
    now_ms: int | None = None,
) -> dict[str, float]:
    """CVD slope over the window from the real trades store ([-1, 1])."""
    series = store.cvd_series(symbol, window_sec=window_sec, now_ms=now_ms)
    if len(series) < 2:
        return {}
    xs = [float(point["ts_ms"]) / 1000.0 for point in series]
    ys = [float(point["cvd"]) for point in series]
    slope = _linear_slope(xs, ys)
    if slope is None:
        return {}
    return {"ob_cvd_slope_1m": max(-1.0, min(1.0, slope * 10.0))}
