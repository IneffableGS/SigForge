"""Point-in-time views of caller-supplied research bars. No I/O or execution.

All times are UTC milliseconds. A history version identifies a source, not the
last clock in a file. Late revisions are distinct observations. A decision
made before a correction cannot see the correction or its fingerprint.
"""
from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from types import MappingProxyType

import numpy as np

from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.bar_integrity import check_open_times, strict_resample_ohlcv
from sigforge.indicators.series import DAY_MS, MINUTE_MS, OHLCVSeries
from sigforge.layer7_evolution.research.data_hygiene import (
    KNOWN_SYMBOL_REUSE_EXCLUSIONS, is_non_crypto_contract,
)
from sigforge.layer7_evolution.research.research_input_manifest import ohlcv_canonical_sha256


@dataclass(frozen=True)
class Revision:
    open_ms: int
    available_at_ms: int
    version: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    quote_volume: float | None = None
    taker_buy_volume: float | None = None


@dataclass(frozen=True)
class MarketHistory:
    bars: OHLCVSeries
    available_at_ms: np.ndarray
    version: str
    revisions: tuple[Revision, ...] = ()
    symbol: str = ""


@dataclass(frozen=True)
class ClosedBars:
    bars: OHLCVSeries
    available_at_ms: np.ndarray
    dropped: int
    fingerprint: str
    symbol: str
    source_version: str


@dataclass(frozen=True)
class ContractState:
    symbol: str
    effective_from_ms: int
    available_at_ms: int
    status: str
    version: str
    valid_until_ms: int | None = None
    member: bool = True
    contract_type: str = "PERPETUAL"
    underlying_type: str = "COIN"

    def __post_init__(self) -> None:
        until = self.valid_until_ms
        if (any(type(t) is not int or t < 0 for t in (self.effective_from_ms, self.available_at_ms))
                or (until is not None and (type(until) is not int or until <= self.effective_from_ms))
                or type(self.member) is not bool or not self.symbol.strip() or not self.version.strip()):
            raise ValueError("INVALID_CONTRACT_METADATA")


@dataclass(frozen=True)
class UniverseSnapshot:
    as_of_ms: int
    eligible: Mapping[str, OHLCVSeries]
    quote_24h: Mapping[str, float]
    excluded: Mapping[str, str]
    fingerprint: str
    trading_since_ms: Mapping[str, int]


def _sha(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def as_of(history: MarketHistory, decision_ms: int, *, minutes: int, not_before_ms: int = 0) -> ClosedBars:
    """Aggregate only complete, visible, valid UTC buckets, preserving gaps.

    A revision must refer to a source row and supersede its publication time.
    Missing optional data never becomes zero volume. The last received time
    in each complete bucket is its earliest possible availability.
    """
    b = history.bars
    step = b.timeframe_minutes * MINUTE_MS
    if type(minutes) is not int or minutes <= 0 or minutes % b.timeframe_minutes:
        raise ValueError("INVALID_RESOLUTION")
    if not history.version.strip():
        raise ValueError("MISSING_SOURCE_VERSION")
    if (type(decision_ms) is not int or type(not_before_ms) is not int
            or not 0 <= not_before_ms <= decision_ms or b.ts.dtype.kind not in "iu"):
        raise ValueError("INVALID_CLOCK")
    arrival = np.asarray(history.available_at_ms)
    if arrival.shape != b.ts.shape or arrival.dtype.kind not in "iu":
        raise ValueError("INVALID_AVAILABILITY")
    lo = int(np.searchsorted(b.ts, not_before_ms))
    hi = int(np.searchsorted(b.ts, decision_ms - step, side="right"))
    timestamps = b.ts[lo:hi].astype(np.int64, copy=True)
    receipts = arrival[lo:hi].astype(np.int64, copy=True)
    n = len(timestamps)
    if np.any(receipts < timestamps + step):
        raise ValueError("PREMATURE_AVAILABILITY")
    if np.any(timestamps % step):
        raise ValueError("MISALIGNED_BAR")
    cols = {name: np.asarray(getattr(b, name)[lo:hi], dtype=float).copy()
            for name in ("open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume")
            if getattr(b, name) is not None}
    revision_ids = {}
    for r in sorted((r for r in history.revisions
                     if r.available_at_ms <= decision_ms and r.open_ms >= not_before_ms),
                    key=lambda r: (r.available_at_ms, r.open_ms)):
        i = int(np.searchsorted(timestamps, r.open_ms))
        if i >= n or timestamps[i] != r.open_ms or not r.version.strip():
            raise ValueError("INVALID_REVISION")
        if receipts[i] >= r.available_at_ms:
            raise ValueError("AMBIGUOUS_REVISION")
        receipts[i] = r.available_at_ms
        revision_ids[r.open_ms] = r.version
        for name, v in cols.items():
            v[i] = getattr(r, name)  # None becomes missing, never zero

    visible = receipts <= decision_ms
    for field in ("open", "high", "low", "close", "volume"):
        visible &= np.isfinite(cols[field]) & (cols[field] > 0)
    visible &= cols["low"] <= np.minimum(cols["open"], cols["close"])
    visible &= cols["high"] >= np.maximum(cols["open"], cols["close"])
    if "taker_buy_volume" in cols:
        v = cols["taker_buy_volume"]
        v[(v < 0) | (v > cols["volume"]) | ~np.isfinite(v)] = np.nan
    if "quote_volume" in cols:
        v = cols["quote_volume"]
        v[(v <= 0) | ~np.isfinite(v)] = np.nan
    src = OHLCVSeries(ts=timestamps[visible], timeframe_minutes=b.timeframe_minutes,
                      **{k: v[visible] for k, v in cols.items()})
    width = minutes // b.timeframe_minutes
    if width == 1:
        check_open_times(src.ts, step)
        bars = src
    else:
        bars = strict_resample_ohlcv(src, minutes).series
    indexes = np.searchsorted(src.ts, bars.ts)
    # Only complete buckets survived strict_resample_ohlcv.
    valid_receipts = receipts[visible]
    if width == 1:
        latest = valid_receipts[indexes]
    elif len(indexes):
        # A strided view avoids a history-length by bucket-width temporary.
        groups = np.lib.stride_tricks.sliding_window_view(valid_receipts, width)
        latest = np.concatenate([groups[indexes[i:i + 2048]].max(axis=1)
                                 for i in range(0, len(indexes), 2048)])
    else:
        latest = np.empty(0, dtype=np.int64)
    fp = _sha({
        "version": history.version, "revisions": revision_ids, "minutes": minutes,
        "as_of": decision_ms, "symbol": history.symbol, "not_before_ms": not_before_ms,
        "bars": ohlcv_canonical_sha256(bars.ts, bars.open, bars.high, bars.low, bars.close, bars.volume),
        **{key: hashlib.sha256(np.asarray(value, dtype=dtype).tobytes()).hexdigest()
           for key, value, dtype in (("received", latest, "<i8"), ("quote", bars.quote_volume, "<f8"),
                                      ("taker", bars.taker_buy_volume, "<f8")) if value is not None},
    })
    for arr in (bars.ts, bars.open, bars.high, bars.low, bars.close, bars.volume,
                bars.quote_volume, bars.taker_buy_volume, latest):
        if arr is not None:
            arr.flags.writeable = False
    duration = minutes * MINUTE_MS
    first = (int(timestamps[0]) + duration - 1) // duration if n else decision_ms // duration
    expected = max(0, decision_ms // duration - first)
    return ClosedBars(bars, latest, expected - len(bars), fp, history.symbol, history.version)


def _trading_start(states: Mapping[int, ContractState]) -> int:
    """Contiguous trading interval ending at the latest known contract state."""
    ordered = sorted(states.values(), key=lambda row: row.effective_from_ms, reverse=True)
    last = ordered[0]
    start = last.effective_from_ms
    for row in ordered[1:]:
        if (row.status != "TRADING"
                or (row.valid_until_ms is not None and row.valid_until_ms < start)
                or (row.contract_type, row.underlying_type) != (last.contract_type, last.underlying_type)):
            break
        start = row.effective_from_ms
    return start


def eligible_universe(
    histories: Mapping[str, MarketHistory], states: Sequence[ContractState], decision_ms: int,
    *, min_quote_24h: float,
) -> UniverseSnapshot:
    """Hourly feature input at a decision, with a complete prior UTC day of liquidity.

    Later source rows cannot qualify an asset. Expiry of the latest state
    never restores an older TRADING state. Held names absent from eligible
    still require an explicit exit/valuation under the execution contract.
    """
    if type(decision_ms) is not int or decision_ms < 0:
        raise ValueError("INVALID_CLOCK")
    if not math.isfinite(min_quote_24h) or min_quote_24h <= 0:
        raise ValueError("INVALID_THRESHOLD")
    known: dict[str, dict[int, ContractState]] = {}
    seen = set()
    for row in states:
        if row.available_at_ms > decision_ms or row.effective_from_ms > decision_ms:
            continue
        key = row.effective_from_ms, row.available_at_ms
        if not row.version.strip() or (row.symbol, key) in seen:
            raise ValueError("AMBIGUOUS_STATE")
        seen.add((row.symbol, key))
        history = known.setdefault(row.symbol, {})
        prev = history.get(row.effective_from_ms)
        if prev is None or row.available_at_ms > prev.available_at_ms:
            history[row.effective_from_ms] = row

    allowed, quotes, excluded, hashes, starts = {}, {}, {}, {}, {}
    h = DAY_MS // 24
    end = decision_ms // h * h
    for symbol in sorted(set(histories) | set(known)):
        states_at_time = known.get(symbol, {})
        row = states_at_time[max(states_at_time)] if states_at_time else None
        if row is None or (row.valid_until_ms is not None and row.valid_until_ms <= decision_ms):
            excluded[symbol] = "NO_VISIBLE_STATE"
        elif not row.member:
            excluded[symbol] = "NOT_MEMBER"
        elif symbol in KNOWN_SYMBOL_REUSE_EXCLUSIONS or is_non_crypto_contract(
                symbol, contract_type=row.contract_type, underlying_type=row.underlying_type):
            excluded[symbol] = "REUSED_OR_NON_CRYPTO"
        elif row.status != "TRADING":
            excluded[symbol] = row.status or "UNKNOWN_STATUS"
        elif symbol not in histories:
            excluded[symbol] = "NO_HISTORY"
        else:
            history = histories[symbol]
            if history.symbol and history.symbol != symbol:
                raise ValueError("HISTORY_SYMBOL_MISMATCH")
            start = _trading_start(states_at_time)
            closed = as_of(history, decision_ms, minutes=60, not_before_ms=start)
            bars = closed.bars
            hashes[symbol] = closed.fingerprint
            if (len(bars) < 24 or bars.ts[-1] != end - h or bars.ts[-24] != end - DAY_MS
                    or bars.quote_volume is None):
                excluded[symbol] = "MISSING_24H"
                continue
            volume = float(np.sum(bars.quote_volume[-24:]))
            if not math.isfinite(volume) or volume < min_quote_24h:
                excluded[symbol] = "INSUFFICIENT_LIQUIDITY"
                continue
            allowed[symbol] = bars
            quotes[symbol] = volume
            starts[symbol] = start
    fp = _sha({"decision_ms": decision_ms, "min_quote_24h": min_quote_24h, "hashes": hashes,
               "states": [asdict(known[s][t]) for s in sorted(known) for t in sorted(known[s])]})
    return UniverseSnapshot(decision_ms, MappingProxyType(allowed), MappingProxyType(quotes),
                            MappingProxyType(excluded), fp, MappingProxyType(starts))
