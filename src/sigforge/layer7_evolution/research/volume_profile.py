"""Fixed UTC value areas on caller-supplied observations, without I/O.

For [k*tick,(k+1)*tick) POC denotes the lower edge of the winning bin.
The previous day is sealed at midnight plus a declared publication delay. Late data can block a day, never
repopulate it. Current and rolling windows end at the last closed 15m bar.
A TRADE_VP requires observed trade times and independent completeness counts.
APPROX_VP is a separate experiment using typical prices of complete 1m bars.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import TYPE_CHECKING

import numpy as np

from sigforge.core.canonical_json import canonical_json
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
    symbol: str = ""
    source_version: str = ""
    data_sha256: str = ""

    def available_for(self, symbol: str, decision_ms: int) -> bool:
        return bool(
            self.status == "AVAILABLE" and self.symbol == symbol and symbol.strip()
            and self.source in ("TRADE_VP", "APPROX_VP") and self.measure in ("base", "quote")
            and self.source_version.strip() and re.fullmatch("[0-9a-f]{64}", self.data_sha256)
            and type(self.available_at_ms) is int and self.end_ms <= self.available_at_ms <= decision_ms
            and self.vah is not None and self.val is not None and 0 <= self.val < self.vah < math.inf
            and 0 < self.tick_size < math.inf
        )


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


def _windows(decision_ms: int, tick_size: float, measure: str, publication_delay_ms: int):
    if (type(decision_ms) is not int or decision_ms < 0 or not math.isfinite(tick_size) or tick_size <= 0
            or type(publication_delay_ms) is not int or not 0 <= publication_delay_ms < BAR_MS):
        raise ValueError("INVALID_CLOCK_OR_TICK")
    if measure not in ("quote", "base"):
        raise ValueError("INVALID_MEASURE")
    midnight = decision_ms // DAY_MS * DAY_MS
    end = decision_ms // BAR_MS * BAR_MS
    return (
        (midnight - DAY_MS, midnight, midnight + publication_delay_ms),
        (midnight, end, decision_ms),
        (end - DAY_MS, end, decision_ms),
    )


def _area(profile: VolumeProfile, weights, cutoff: int, observations: str) -> VolumeProfile:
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
    d = Decimal(str(profile.tick_size))
    identity = (profile.symbol, profile.source, profile.source_version, profile.start_ms, profile.end_ms,
                cutoff, profile.measure, profile.tick_size, observations)
    return replace(profile, status="AVAILABLE", val=float(bins[i]*d), vah=float((bins[j]+1)*d),
                   poc=float(poc*d), total=float(total), covered=float(covered), available_at_ms=cutoff,
                   data_sha256=hashlib.sha256(canonical_json(identity).encode()).hexdigest())


def profiles_from_minutes(
    source: ClosedBars, *, decision_ms: int, tick_size: float, measure: str = "quote",
    sealed_previous: VolumeProfile | None = None, publication_delay_ms: int = 0,
) -> ProfileSet:
    """Use reported volume in the chosen unit. Never infer quote from base.

    For revised minute histories cache the same instrument's midnight result
    (including BLOCKED). Later snapshots only contain the latest revisions
    and cannot reconstruct the value that was known at midnight.
    """
    bars = source.bars
    if bars.timeframe_minutes != 1 or source.available_at_ms.shape != bars.ts.shape:
        raise ValueError("EXPECTED_MINUTE_SNAPSHOT")
    if not source.symbol.strip() or not source.source_version.strip():
        raise ValueError("MISSING_PROFILE_SOURCE")
    windows = _windows(decision_ms, tick_size, measure, publication_delay_ms)
    amount = bars.quote_volume if measure == "quote" else bars.volume
    denominator = Decimal(str(tick_size)) * 3

    def compute(start: int, end: int, cutoff: int) -> VolumeProfile:
        profile = VolumeProfile(start, end, "APPROX_VP", tick_size, measure, symbol=source.symbol,
                                source_version=source.source_version)

        def blocked(reason):
            return replace(profile, reason=reason)

        if cutoff > decision_ms:
            return blocked("NOT_YET_AVAILABLE")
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
        # Only hash this window. Later same-day bars cannot change a prior seal.
        digest = hashlib.sha256()
        for values in (ts, times, *cols):
            dtype = "<i8" if values is ts or values is times else "<f8"
            digest.update(np.asarray(values, dtype=dtype).tobytes())
        return _area(profile, weights, cutoff, digest.hexdigest())

    previous = sealed_previous or compute(*windows[0])
    if ((previous.start_ms, previous.end_ms) != windows[0][:2]
            or previous.source != "APPROX_VP" or previous.measure != measure
            or previous.tick_size != tick_size or previous.symbol != source.symbol
            or previous.source_version != source.source_version
            or previous.status not in ("BLOCKED", "AVAILABLE")
            or (previous.status == "AVAILABLE" and (previous.available_at_ms != windows[0][2]
                or not previous.available_for(source.symbol, decision_ms)))):
        raise ValueError("INVALID_DAY_SEAL")
    return ProfileSet(previous, compute(*windows[1]), compute(*windows[2]))


def profiles_from_trades(
    rows: Sequence[PublishedTrade], coverage: Sequence[TradeBucket], *,
    symbol: str, decision_ms: int, tick_size: float, measure: str = "quote", publication_delay_ms: int = 0,
) -> ProfileSet:
    """Require one count attestation and positive trade flow per full bucket.

    Supply one instrument and feed (trades OR aggTrades) per experiment.
    Repeated identical IDs are idempotent. Conflicting visible versions block.
    """
    windows = _windows(decision_ms, tick_size, measure, publication_delay_ms)
    if not symbol.strip():
        raise ValueError("MISSING_SYMBOL")
    tick = Decimal(str(tick_size))

    def compute(start: int, end: int, cutoff: int) -> VolumeProfile:
        profile = VolumeProfile(start, end, "TRADE_VP", tick_size, measure, symbol=symbol)

        def blocked(reason):
            return replace(profile, reason=reason)

        if cutoff > decision_ms:
            return blocked("NOT_YET_AVAILABLE")
        if end - start < 4 * BAR_MS:
            return blocked("WARMUP")
        expected, attestations = {}, {}
        version = None
        for item in coverage:
            if not start <= item.open_ms < end or item.available_at_ms > cutoff:
                continue
            if (type(item.open_ms) is not int or type(item.available_at_ms) is not int
                    or item.symbol != symbol or not item.version.strip() or item.open_ms % BAR_MS
                    or (version is not None and version != item.version)
                    or item.available_at_ms < item.open_ms + BAR_MS
                    or type(item.count) is not int or item.count <= 0 or item.open_ms in expected):
                return blocked("INVALID_COVERAGE")
            expected[item.open_ms] = item.count
            attestations[item.open_ms] = (item.count, item.available_at_ms)
            version = item.version
        if len(expected) != (end - start) // BAR_MS:
            return blocked("MISSING_COVERAGE")
        seen, receipts = {}, {}
        weights = defaultdict(Decimal)
        for item in rows:
            if not start <= item.trade_ms < end or item.available_at_ms > cutoff:
                continue
            trade = item.tick
            if (any(type(t) is not int for t in (item.trade_ms, trade.ts_ms, item.available_at_ms))
                    or trade.symbol != symbol or not item.trade_ms <= trade.ts_ms <= item.available_at_ms
                    or type(trade.agg_trade_id) is not int or trade.agg_trade_id < 0
                    or not all(math.isfinite(x) and x > 0 for x in (trade.qty, trade.price))):
                return blocked("INVALID_TRADE")
            key = trade.agg_trade_id
            value = (item.trade_ms, trade.price, trade.qty, trade.is_buyer_maker)
            receipt = (item.available_at_ms, trade.ts_ms)
            if key in seen:
                if seen[key] != value:
                    return blocked("CONFLICTING_TRADE")
                receipts[key] = min(receipt, receipts[key])
                continue
            seen[key] = value
            receipts[key] = receipt
            expected[item.trade_ms // BAR_MS * BAR_MS] -= 1
            price, qty = Decimal(str(trade.price)), Decimal(str(trade.qty))
            weights[int(price // tick)] += price * qty if measure == "quote" else qty
        if any(expected.values()):
            return blocked("INCOMPLETE_BUCKET")
        digest = hashlib.sha256(canonical_json((attestations, seen, receipts)).encode()).hexdigest()
        return _area(replace(profile, source_version=version), weights, cutoff, digest)

    return ProfileSet(*(compute(*window) for window in windows))
