"""Fixed UTC value areas on caller-supplied observations, without I/O.

For [k*tick,(k+1)*tick) POC denotes the lower edge of the winning bin.
The previous day is sealed at midnight. Late data can block a day, never
repopulate it. Current and rolling windows end at the last closed 15m bar.
A TRADE_VP requires observed trade times and independent completeness counts.
APPROX_VP is a separate experiment using typical prices of complete 1m bars.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

import numpy as np

from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer7_evolution.research.market_snapshot import ClosedBars

if TYPE_CHECKING:
    from sigforge.layer1_data.sources.trades.binance_ws import TradeTick

BAR_MS = 15 * MINUTE_MS


@dataclass(frozen=True)
class VolumeProfile:
    start_ms: int
    end_ms: int
    source: str
    tick_size: float
    measure: str
    status: str = "BLOCKED"
    reason: str = ""
    val: float | None = None
    vah: float | None = None
    poc: float | None = None
    total: float | None = None
    covered: float | None = None
    available_at_ms: int | None = None


@dataclass(frozen=True)
class ProfileSet:
    previous: VolumeProfile
    current: VolumeProfile
    rolling: VolumeProfile


@dataclass(frozen=True)
class PublishedTrade:
    tick: TradeTick
    # TradeTick.ts_ms can represent publication E. Require explicit trade T.
    trade_ms: int
    available_at_ms: int


@dataclass(frozen=True)
class TradeBucket:
    """Independent complete count of unique IDs in [open, open + 15m)."""

    symbol: str
    open_ms: int
    available_at_ms: int
    count: int
    version: str


def _windows(decision_ms: int, tick_size: float, measure: str):
    if type(decision_ms) is not int or not math.isfinite(tick_size) or tick_size <= 0:
        raise ValueError("INVALID_CLOCK_OR_TICK")
    if measure not in ("quote", "base"):
        raise ValueError("INVALID_MEASURE")
    midnight = decision_ms // DAY_MS * DAY_MS
    end = decision_ms // BAR_MS * BAR_MS
    return (
        (midnight - DAY_MS, midnight, midnight),
        (midnight, end, decision_ms),
        (end - DAY_MS, end, decision_ms),
    )


def _area(start, end, source, tick, measure, weights, cutoff):
    """Expand over the fixed grid, skipping runs of empty bins in O(1)."""
    bins = sorted(weights)
    i = j = max(range(len(bins)), key=lambda k: weights[bins[k]])
    poc = bins[i]
    total = sum(weights.values())
    covered = weights[poc]
    while 10 * covered < 7 * total:
        # If both neighbours are empty the lower side repeatedly wins the
        # zero tie until it reaches its next occupied bin.
        left = weights.get(bins[i] - 1, 0)
        right = weights.get(bins[j] + 1, 0)
        if i and (j == len(bins) - 1 or left >= right):
            i -= 1
            covered += weights[bins[i]]
        else:
            j += 1
            covered += weights[bins[j]]
    d = Decimal(str(tick))
    return VolumeProfile(start, end, source, tick, measure, status="AVAILABLE",
                         val=float(bins[i] * d), vah=float((bins[j] + 1) * d),
                         poc=float(poc * d), total=float(total), covered=float(covered),
                         available_at_ms=cutoff)


def profiles_from_minutes(
    source: ClosedBars, *, decision_ms: int, tick_size: float, measure: str = "quote",
    sealed_previous: VolumeProfile | None = None,
) -> ProfileSet:
    """Use reported volume in the chosen unit. Never infer quote from base.

    For revised minute histories cache the same instrument's midnight result
    (including BLOCKED). Later snapshots only contain the latest revisions
    and cannot reconstruct the value that was known at midnight.
    """
    bars = source.bars
    if bars.timeframe_minutes != 1 or source.available_at_ms.shape != bars.ts.shape:
        raise ValueError("EXPECTED_MINUTE_SNAPSHOT")
    windows = _windows(decision_ms, tick_size, measure)
    amount = bars.quote_volume if measure == "quote" else bars.volume
    denominator = Decimal(str(tick_size)) * 3

    def compute(start: int, end: int, cutoff: int) -> VolumeProfile:
        def blocked(reason):
            return VolumeProfile(start, end, "APPROX_VP", tick_size, measure, reason=reason)

        if end - start < 4 * BAR_MS:
            return blocked("WARMUP")
        if amount is None:
            return blocked("MISSING_VOLUME")
        lo, hi = np.searchsorted(bars.ts, [start, end])
        ts = bars.ts[lo:hi]
        if (len(ts) != (end - start) // MINUTE_MS or ts[0] != start
                or np.any(np.diff(ts) != MINUTE_MS)):
            return blocked("INCOMPLETE_MINUTES")
        times = source.available_at_ms[lo:hi]
        if times.dtype.kind not in "iu" or np.any(times < ts + MINUTE_MS) or np.any(times > cutoff):
            return blocked("UNAVAILABLE_MINUTES")
        cols = [a[lo:hi] for a in (bars.high, bars.low, bars.close, amount)]
        if any(np.any(~np.isfinite(a) | (a <= 0)) for a in cols):
            return blocked("INVALID_MINUTES")
        weights = defaultdict(Decimal)
        for high, low, close, volume in zip(*cols, strict=True):
            # Decimal division before flooring avoids 0.3 / 0.1 falling in bin 2.
            numerator = Decimal(str(high)) + Decimal(str(low)) + Decimal(str(close))
            weights[int(numerator // denominator)] += Decimal(str(volume))
        return _area(start, end, "APPROX_VP", tick_size, measure, weights, cutoff)

    previous = sealed_previous or compute(*windows[0])
    if ((previous.start_ms, previous.end_ms) != windows[0][:2]
            or previous.source != "APPROX_VP" or previous.measure != measure
            or previous.tick_size != tick_size
            or (previous.status == "AVAILABLE" and previous.available_at_ms != previous.end_ms)):
        raise ValueError("INVALID_DAY_SEAL")
    return ProfileSet(previous, compute(*windows[1]), compute(*windows[2]))


def profiles_from_trades(
    rows: Sequence[PublishedTrade], coverage: Sequence[TradeBucket], *,
    symbol: str, decision_ms: int, tick_size: float, measure: str = "quote",
) -> ProfileSet:
    """Require one count attestation and positive trade flow per full bucket.

    Supply one instrument and feed (trades OR aggTrades) per experiment.
    Repeated identical IDs are idempotent. Conflicting visible versions block.
    """
    windows = _windows(decision_ms, tick_size, measure)
    if not symbol.strip():
        raise ValueError("MISSING_SYMBOL")
    tick = Decimal(str(tick_size))

    def compute(start: int, end: int, cutoff: int) -> VolumeProfile:
        def blocked(reason):
            return VolumeProfile(start, end, "TRADE_VP", tick_size, measure, reason=reason)

        if end - start < 4 * BAR_MS:
            return blocked("WARMUP")
        expected = {}
        for item in coverage:
            if not start <= item.open_ms < end or item.available_at_ms > cutoff:
                continue
            if (item.symbol != symbol or not item.version.strip() or item.open_ms % BAR_MS
                    or item.available_at_ms < item.open_ms + BAR_MS
                    or type(item.count) is not int or item.count <= 0 or item.open_ms in expected):
                return blocked("INVALID_COVERAGE")
            expected[item.open_ms] = item.count
        if len(expected) != (end - start) // BAR_MS:
            return blocked("MISSING_COVERAGE")
        seen = {}
        weights = defaultdict(Decimal)
        for item in rows:
            if not start <= item.trade_ms < end or item.available_at_ms > cutoff:
                continue
            trade = item.tick
            if (trade.symbol != symbol or not item.trade_ms <= trade.ts_ms <= item.available_at_ms
                    or type(trade.agg_trade_id) is not int or trade.agg_trade_id < 0
                    or not all(math.isfinite(x) and x > 0 for x in (trade.qty, trade.price))):
                return blocked("INVALID_TRADE")
            key = trade.agg_trade_id
            value = (item.trade_ms, trade.price, trade.qty, trade.is_buyer_maker)
            if key in seen:
                if seen[key] != value:
                    return blocked("CONFLICTING_TRADE")
                continue
            seen[key] = value
            expected[item.trade_ms // BAR_MS * BAR_MS] -= 1
            price, qty = Decimal(str(trade.price)), Decimal(str(trade.qty))
            weights[int(price // tick)] += price * qty if measure == "quote" else qty
        if any(expected.values()):
            return blocked("INCOMPLETE_BUCKET")
        return _area(start, end, "TRADE_VP", tick_size, measure, weights, cutoff)

    return ProfileSet(*(compute(*window) for window in windows))
