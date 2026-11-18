"""Volume indicators, anchored VWAP, Volume Profile (POC/HVN), crossovers, fractal pivots, Fibonacci and divergence."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from sigforge.indicators.moving_averages import _validate_length, sma
from sigforge.indicators.series import DAY_MS


@dataclass(frozen=True)
class VolumeProfileResult:
    poc: float
    vah: float
    val: float
    hvn_levels: tuple[float, ...]
    bin_centers: np.ndarray
    bin_volumes: np.ndarray


@dataclass(frozen=True)
class PivotPoints:
    indices: np.ndarray  # index of the pivot bar
    confirmed_indices: np.ndarray  # causal index `indices + right` when pivot becomes known
    values: np.ndarray  # high/low value at the pivot bar


@dataclass(frozen=True)
class DivergenceEvent:
    kind: str  # "regular_bearish" | "regular_bullish" | "hidden_bearish" | "hidden_bullish"
    prev_index: int
    curr_index: int
    confirmed_index: int
    prev_price: float
    curr_price: float
    prev_indicator: float
    curr_indicator: float
    between_extreme: float


def obv(close: np.ndarray | list[float], volume: np.ndarray | list[float]) -> np.ndarray:
    """On-Balance Volume (``ta.obv``)."""
    c = np.asarray(close, dtype=np.float64)
    v = np.asarray(volume, dtype=np.float64)
    n = len(c)
    out = np.full(n, np.nan, dtype=np.float64)
    if n == 0:
        return out
    signed = np.zeros(n, dtype=np.float64)
    if n > 1:
        diff = c[1:] - c[:-1]
        signed[1:] = np.where(diff > 0, v[1:], np.where(diff < 0, -v[1:], 0.0))
    return np.cumsum(signed)


def cmf(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    volume: np.ndarray | list[float],
    length: int = 20,
) -> np.ndarray:
    """Chaikin Money Flow: ``sum(((close - low) - (high - close)) / (high - low) * volume, n) / sum(volume, n)``."""
    _validate_length(length)
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    v = np.asarray(volume, dtype=np.float64)
    hl = h - lo
    with np.errstate(divide="ignore", invalid="ignore"):
        mfm = np.where(hl > 0, ((c - lo) - (h - c)) / hl, 0.0)
    mfv = mfm * v
    num = sma(mfv, length) * length
    den = sma(v, length) * length
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0, num / den, np.nan)


def vwap(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    volume: np.ndarray | list[float],
    ts_ms: np.ndarray | list[int],
    *,
    anchor: str = "day",
) -> np.ndarray:
    """Anchored Volume-Weighted Average Price (default: UTC day anchor ``ta.vwap``)."""
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    v = np.asarray(volume, dtype=np.float64)
    ts = np.asarray(ts_ms, dtype=np.int64)
    n = len(c)
    out = np.full(n, np.nan, dtype=np.float64)
    if n == 0:
        return out
    tp = (h + lo + c) / 3.0
    if anchor == "day":
        buckets = ts // DAY_MS
    elif anchor == "week":
        # Unix epoch 1970-01-01 was a Thursday; shift by +3 days so Monday 00:00 UTC starts a week.
        buckets = (ts + 3 * DAY_MS) // (7 * DAY_MS)
    elif anchor == "session":
        buckets = np.zeros(n, dtype=np.int64)
    else:
        raise ValueError(f"unsupported vwap anchor {anchor!r}; expected 'day', 'week', or 'session'")

    cum_pv = 0.0
    cum_v = 0.0
    last_bucket = None
    for i in range(n):
        if buckets[i] != last_bucket:
            cum_pv = 0.0
            cum_v = 0.0
            last_bucket = buckets[i]
        vol = max(float(v[i]), 0.0) if np.isfinite(v[i]) else 0.0
        if np.isfinite(tp[i]) and vol > 0:
            cum_pv += float(tp[i]) * vol
            cum_v += vol
        out[i] = cum_pv / cum_v if cum_v > 0 else np.nan
    return out


def volume_profile(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    volume: np.ndarray | list[float],
    *,
    bins: int = 24,
    value_area_pct: float = 0.70,
    hvn_quantile: float = 0.75,
) -> VolumeProfileResult | None:
    """Compute Point of Control (POC), Value Area High/Low, and High Volume Nodes (HVN) over a historical slice.

    Uses bar typical price weighted distribution across ``bins`` uniform price buckets spanning
    ``[min(low), max(high)]``. Returns ``None`` when input is empty or zero volume.
    """
    if bins < 3:
        raise ValueError(f"bins must be >= 3, got {bins}")
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    v = np.asarray(volume, dtype=np.float64)
    valid = np.isfinite(h) & np.isfinite(lo) & np.isfinite(c) & np.isfinite(v) & (v > 0)
    if not valid.any():
        return None
    p_min = float(np.min(lo[valid]))
    p_max = float(np.max(h[valid]))
    if not np.isfinite(p_min) or not np.isfinite(p_max):
        return None
    if p_max <= p_min:
        center = np.array([p_min], dtype=np.float64)
        vol_arr = np.array([float(np.sum(v[valid]))], dtype=np.float64)
        return VolumeProfileResult(poc=p_min, vah=p_min, val=p_min, hvn_levels=(p_min,), bin_centers=center, bin_volumes=vol_arr)

    edges = np.linspace(p_min, p_max, bins + 1)
    centers = 0.5 * (edges[:-1] + edges[1:])
    tp = (h[valid] + lo[valid] + c[valid]) / 3.0
    vols = v[valid]
    idx = np.clip(np.searchsorted(edges, tp, side="right") - 1, 0, bins - 1)
    bin_vols = np.bincount(idx, weights=vols, minlength=bins).astype(np.float64)
    total_vol = float(bin_vols.sum())
    if total_vol <= 0:
        return None

    poc_idx = int(np.argmax(bin_vols))
    poc = float(centers[poc_idx])

    # Expand outward from POC until `value_area_pct` of total volume is captured.
    target_vol = total_vol * float(value_area_pct)
    acc = float(bin_vols[poc_idx])
    left = right = poc_idx
    while acc < target_vol and (left > 0 or right < bins - 1):
        left_vol = float(bin_vols[left - 1]) if left > 0 else -1.0
        right_vol = float(bin_vols[right + 1]) if right < bins - 1 else -1.0
        if right_vol > left_vol:
            right += 1
            acc += right_vol
        elif left > 0:
            left -= 1
            acc += left_vol
        else:
            break
    val = float(edges[left])
    vah = float(edges[right + 1])

    # High Volume Nodes: local maxima (or POC) exceeding `hvn_quantile` of non-zero bin volumes.
    nz = bin_vols[bin_vols > 0]
    threshold = float(np.quantile(nz, hvn_quantile)) if len(nz) else 0.0
    hvn: list[float] = []
    for k in range(bins):
        if bin_vols[k] < threshold or bin_vols[k] <= 0:
            continue
        left_ok = k == 0 or bin_vols[k] >= bin_vols[k - 1]
        right_ok = k == bins - 1 or bin_vols[k] >= bin_vols[k + 1]
        if left_ok and right_ok:
            hvn.append(float(centers[k]))
    if poc not in hvn:
        hvn.append(poc)
        hvn.sort()
    return VolumeProfileResult(poc=poc, vah=vah, val=val, hvn_levels=tuple(hvn), bin_centers=centers, bin_volumes=bin_vols)


def crossover(a: np.ndarray | list[float], b: np.ndarray | list[float] | float) -> np.ndarray:
    """TradingView ``ta.crossover(a, b)``: True on bar ``i`` where ``a[i-1] <= b[i-1]`` and ``a[i] > b[i]``."""
    xa = np.asarray(a, dtype=np.float64)
    xb = np.broadcast_to(np.asarray(b, dtype=np.float64), xa.shape)
    out = np.zeros(len(xa), dtype=bool)
    if len(xa) > 1:
        finite = np.isfinite(xa[:-1]) & np.isfinite(xb[:-1]) & np.isfinite(xa[1:]) & np.isfinite(xb[1:])
        out[1:] = finite & (xa[:-1] <= xb[:-1]) & (xa[1:] > xb[1:])
    return out


def crossunder(a: np.ndarray | list[float], b: np.ndarray | list[float] | float) -> np.ndarray:
    """TradingView ``ta.crossunder(a, b)``: True on bar ``i`` where ``a[i-1] >= b[i-1]`` and ``a[i] < b[i]``."""
    xa = np.asarray(a, dtype=np.float64)
    xb = np.broadcast_to(np.asarray(b, dtype=np.float64), xa.shape)
    out = np.zeros(len(xa), dtype=bool)
    if len(xa) > 1:
        finite = np.isfinite(xa[:-1]) & np.isfinite(xb[:-1]) & np.isfinite(xa[1:]) & np.isfinite(xb[1:])
        out[1:] = finite & (xa[:-1] >= xb[:-1]) & (xa[1:] < xb[1:])
    return out


def pivothigh(high: np.ndarray | list[float], left: int = 3, right: int = 3) -> PivotPoints:
    """Causal fractal pivot highs (``ta.pivothigh(high, left, right)``):
    strictly above ``left`` prior bars and ``>=`` ``right`` subsequent bars; confirmed at ``index + right``.
    """
    _validate_length(left, "left")
    _validate_length(right, "right")
    h = np.asarray(high, dtype=np.float64)
    n = len(h)
    width = left + right + 1
    if n < width:
        empty_i = np.array([], dtype=np.int64)
        return PivotPoints(empty_i, empty_i, np.array([], dtype=np.float64))
    windows = np.lib.stride_tricks.sliding_window_view(h, width)
    centre = windows[:, left]
    left_win = windows[:, :left]
    right_win = windows[:, left + 1 :]
    valid = np.all(np.isfinite(windows), axis=1)
    is_pivot = valid & (centre > np.max(left_win, axis=1)) & (centre >= np.max(right_win, axis=1))
    idx = np.flatnonzero(is_pivot) + left
    return PivotPoints(indices=idx, confirmed_indices=idx + right, values=h[idx])


def pivotlow(low: np.ndarray | list[float], left: int = 3, right: int = 3) -> PivotPoints:
    """Causal fractal pivot lows (``ta.pivotlow(low, left, right)``):
    strictly below ``left`` prior bars and ``<=`` ``right`` subsequent bars; confirmed at ``index + right``.
    """
    _validate_length(left, "left")
    _validate_length(right, "right")
    lo = np.asarray(low, dtype=np.float64)
    n = len(lo)
    width = left + right + 1
    if n < width:
        empty_i = np.array([], dtype=np.int64)
        return PivotPoints(empty_i, empty_i, np.array([], dtype=np.float64))
    windows = np.lib.stride_tricks.sliding_window_view(lo, width)
    centre = windows[:, left]
    left_win = windows[:, :left]
    right_win = windows[:, left + 1 :]
    valid = np.all(np.isfinite(windows), axis=1)
    is_pivot = valid & (centre < np.min(left_win, axis=1)) & (centre <= np.min(right_win, axis=1))
    idx = np.flatnonzero(is_pivot) + left
    return PivotPoints(indices=idx, confirmed_indices=idx + right, values=lo[idx])


def fib_retracement(
    anchor_start: float,
    anchor_end: float,
    ratios: tuple[float, ...] = (0.236, 0.382, 0.5, 0.618, 0.66, 0.786),
) -> dict[float, float]:
    """Fibonacci retracement levels from ``anchor_start`` to ``anchor_end``.

    For an upward leg ``L -> H2``, retracement ``r`` gives ``H2 - r * (H2 - L)``.
    For a downward leg ``H -> L2``, retracement ``r`` gives ``L2 + r * (H - L2)``.
    Both follow ``anchor_end - r * (anchor_end - anchor_start)``.
    """
    span = float(anchor_end) - float(anchor_start)
    return {float(r): float(anchor_end) - float(r) * span for r in ratios}


def detect_divergences(
    high: np.ndarray,
    low: np.ndarray,
    indicator: np.ndarray,
    *,
    side: str = "bearish",
    left: int = 3,
    right: int = 3,
    min_bars_between: int = 6,
    max_bars_between: int = 48,
    ts: np.ndarray | None = None,
    max_duration_ms: int | None = None,
    hidden: bool = False,
) -> list[DivergenceEvent]:
    """Detect causal price-vs-indicator divergences over consecutive confirmed swing pivots.

    - ``side="bearish"``: compares consecutive pivot highs (regular: ``P2 > P1 and I2 < I1``;
      hidden: ``P2 < P1 and I2 > I1``). ``between_extreme`` is ``min(low[P1:P2+1])``.
    - ``side="bullish"``: compares consecutive pivot lows (regular: ``P2 < P1 and I2 > I1``;
      hidden: ``P2 > P1 and I2 < I1``). ``between_extreme`` is ``max(high[P1:P2+1])``.
    """
    if side not in ("bearish", "bullish"):
        raise ValueError(f"side must be 'bearish' or 'bullish', got {side!r}")
    pivots = pivothigh(high, left=left, right=right) if side == "bearish" else pivotlow(low, left=left, right=right)
    ind = np.asarray(indicator, dtype=np.float64)
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    out: list[DivergenceEvent] = []
    for k in range(1, len(pivots.indices)):
        i1, i2 = int(pivots.indices[k - 1]), int(pivots.indices[k])
        c2 = int(pivots.confirmed_indices[k])
        gap = i2 - i1
        if not (min_bars_between <= gap <= max_bars_between):
            continue
        if ts is not None and max_duration_ms is not None and int(ts[i2] - ts[i1]) > max_duration_ms:
            continue
        ind1, ind2 = float(ind[i1]), float(ind[i2])
        if not (np.isfinite(ind1) and np.isfinite(ind2)):
            continue
        p1, p2 = float(pivots.values[k - 1]), float(pivots.values[k])
        if side == "bearish":
            ok = (p2 < p1 and ind2 > ind1) if hidden else (p2 > p1 and ind2 < ind1)
            between = float(np.min(lo[i1 : i2 + 1]))
            kind = "hidden_bearish" if hidden else "regular_bearish"
        else:
            ok = (p2 > p1 and ind2 < ind1) if hidden else (p2 < p1 and ind2 > ind1)
            between = float(np.max(h[i1 : i2 + 1]))
            kind = "hidden_bullish" if hidden else "regular_bullish"
        if ok:
            out.append(
                DivergenceEvent(
                    kind=kind,
                    prev_index=i1,
                    curr_index=i2,
                    confirmed_index=c2,
                    prev_price=p1,
                    curr_price=p2,
                    prev_indicator=ind1,
                    curr_indicator=ind2,
                    between_extreme=between,
                )
            )
    return out
