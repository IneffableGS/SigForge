"""Timeseries orderbook factors (Sprint 3A Commit 3).

- ``ob_ofi_1m``: order flow imbalance from diffDepth events (top-of-book qty
  changes), windowed and normalized to [-1, 1].
- ``ob_depth_slope_trend``: trend of the snapshot depth-slope ratio
  (near-levels / total notional, same semantics as static ``ob_depth_slope``)
  over the window, scaled per-second drift to [-1, 1].

``ob_cvd_slope_1m`` is intentionally MISSING this sprint: CVD must come from
reliable trades/aggTrades direction data and no trades WS feed exists yet.
It is NOT fabricated from diffDepth (approved Sprint 3A constraint).
"""

from __future__ import annotations

from typing import Any

ORDERBOOK_TIMESERIES_FACTOR_IDS: list[str] = [
    "ob_ofi_1m",
    "ob_depth_slope_trend",
]

# Approved Sprint 3A constraint: CVD requires reliable trades/aggTrades data.
CVD_SLOPE_STATUS = "MISSING"

_NEAR_LEVELS = 5


def _top_qty(levels: tuple[tuple[float, float], ...]) -> float:
    if not levels:
        return 0.0
    try:
        return float(levels[0][1])
    except (TypeError, ValueError, IndexError):
        return 0.0


def _ofi_from_diffs(diffs: list[Any]) -> float | None:
    if not diffs:
        return None
    num = 0.0
    den = 0.0
    for diff in diffs:
        bid_delta = _top_qty(diff.bids)
        ask_delta = _top_qty(diff.asks)
        num += bid_delta - ask_delta
        den += abs(bid_delta) + abs(ask_delta)
    if den <= 0:
        return None
    return max(-1.0, min(1.0, num / den))


def _near_depth_ratio(snap: dict[str, Any]) -> float | None:
    levels = snap.get("levels") or {}
    bids = levels.get("bids") or []
    asks = levels.get("asks") or []

    def _notional(rows: list) -> float:
        total = 0.0
        for row in rows:
            try:
                total += float(row[0]) * float(row[1])
            except (TypeError, ValueError, IndexError):
                continue
        return total

    total = _notional(bids) + _notional(asks)
    if total <= 0:
        return None
    near = _notional(bids[:_NEAR_LEVELS]) + _notional(asks[:_NEAR_LEVELS])
    return near / total


def _depth_slope_trend(snaps: list[dict[str, Any]]) -> float | None:
    xs: list[float] = []
    ys: list[float] = []
    for snap in snaps:
        ratio = _near_depth_ratio(snap)
        if ratio is None:
            continue
        xs.append(float(snap["ts_ms"]) / 1000.0)
        ys.append(ratio)
    if len(xs) < 2:
        return None
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 0:
        return None
    slope = num / den  # ratio units per second
    return max(-1.0, min(1.0, slope * 100.0))


def compute_orderbook_timeseries(
    store: Any,
    symbol: str,
    *,
    window_sec: int = 60,
    now_ms: int | None = None,
) -> dict[str, float]:
    """Compute windowed timeseries orderbook factors from the store.

    Returns {} when there is insufficient data (never invents values).
    """
    out: dict[str, float] = {}
    diffs = store.recent_diffs(symbol, window_sec=window_sec, now_ms=now_ms)
    ofi = _ofi_from_diffs(diffs)
    if ofi is not None:
        out["ob_ofi_1m"] = ofi
    snaps = store.recent_snapshots(symbol, window_sec=window_sec, now_ms=now_ms)
    trend = _depth_slope_trend(snaps)
    if trend is not None:
        out["ob_depth_slope_trend"] = trend
    return out
