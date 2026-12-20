"""Research-only CS-MAPT-INTRA timing from closed, single-symbol 15m bars.

The caller supplies the aligned ATR14, direction and portfolio checks. A
candidate is never a fill. The execution study must recheck gaps and risk
at the next executable event. Signed internal coordinates let both sides
share the same transitions. Public prices always use market coordinates.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import asdict, dataclass, field

import numpy as np

from sigforge.core.canonical_json import canonical_json
from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.structure import (
    WavePhase, _is_valid_body_candle,
)
from sigforge.layer7_evolution.research.market_snapshot import ClosedBars
from sigforge.layer7_evolution.research.volume_profile import BAR_MS, VolumeProfile


@dataclass(frozen=True)
class TimingSignal:
    signal_id: str
    setup_id: str
    symbol: str
    decision_ms: int
    side: int
    entry: float  # estimate only
    stop: float
    target: float | None
    frozen_extreme: float
    exit_mode: str
    risk_valid: bool
    leg_count: int
    momentum_ratio: float | None
    volume_contracted: bool
    snapshot_sha256: str = ""
    authorizes_orders: bool = field(default=False, init=False)

    @property
    def exhausted(self) -> bool:
        return _exhausted(self.leg_count, self.momentum_ratio)


@dataclass(frozen=True)
class FirstExit:
    """Optional control. Only actual fills from the same setup qualify."""

    signal_id: str
    entry_ms: int
    exit_ms: int
    available_at_ms: int
    net_pnl: float
    actual_fill: bool
    frozen_target_touched: bool


@dataclass(frozen=True)
class TimingResult:
    state: WavePhase
    status: str
    signal: TimingSignal | None = None
    setup_id: str | None = None
    breakout_level: float | None = None
    breakout_time: int | None = None
    structure_floor: float | None = None
    impulse_origin: float | None = None
    extreme: float | None = None
    last_completed_gain: float | None = None
    prior_completed_gain: float | None = None
    pullback_extreme: float | None = None
    frozen_prior_high: float | None = None
    leg_count: int = 0
    momentum_ratio: float | None = None
    touched: bool = False
    target_at_entry: float | None = None

    @property
    def signal_validity(self) -> bool:
        return self.signal is not None and self.signal.risk_valid

    @property
    def exhausted(self) -> bool:
        return _exhausted(self.leg_count, self.momentum_ratio)


def _exhausted(leg_count: int, ratio: float | None) -> bool:
    return leg_count >= 3 or (leg_count >= 2 and ratio is not None and ratio < 0.7)


@dataclass
class _Setup:
    setup_id: str
    level: float
    start_ms: int
    floor: float
    origin: float
    peak: float
    start_atr: float
    profile: VolumeProfile
    bar_source_version: str
    phase: WavePhase = WavePhase.IMPULSE
    legs: int = 1
    gain: float | None = None
    prior_gain: float | None = None
    ratio: float | None = None
    pullback: float | None = None
    frozen: float | None = None
    touched: bool = False
    first: TimingSignal | None = None
    target_at_entry: float | None = None
    renewed: bool = False
    reached_first_extreme: bool = False


def _anchor(b: OHLCVSeries, i: int, side: int) -> float | None:
    """Nearest qualified body, including all intervening lows. No fallback."""
    floor = math.inf
    for j in range(i - 1, max(-1, i - 21), -1):
        if b.ts[j + 1] - b.ts[j] != BAR_MS:
            break
        low = b.low[j] if side == 1 else -b.high[j]
        floor = min(floor, float(low))
        if _is_valid_body_candle(b.open[j], b.high[j], b.low[j], b.close[j],
                                 want_bearish=side == 1):
            return floor
    return None


def trail_stop(*, side: int, stop: float, closed_price: float, atr: float, multiple: float) -> float:
    """Independent ATR control. Apply to subsequent events, never retroactively."""
    if side not in (-1, 1) or not all(math.isfinite(x) and x > 0
                                     for x in (stop, closed_price, atr, multiple)):
        raise ValueError("INVALID_TRAIL")
    return side * max(side * stop, side * closed_price - multiple * atr)


class StructureTiming:
    """One instance per instrument, side and experimental variant."""

    def __init__(self, symbol: str, side: int = 1, *, exit_mode: str = "FIXED_2R",
                 require_contraction: bool = False, allow_reentry: bool = False,
                 rolling: bool = False, profile_publication_delay_ms: int = 0):
        if not symbol.strip() or type(side) is not int or side not in (-1, 1):
            raise ValueError("INVALID_INSTRUMENT")
        if exit_mode not in {"FIXED_2R", "STRUCTURE", "ATR_TRAIL"}:
            raise ValueError("INVALID_EXIT_MODE")
        if type(profile_publication_delay_ms) is not int or not 0 <= profile_publication_delay_ms < BAR_MS:
            raise ValueError("INVALID_PROFILE_DELAY")
        self.symbol = symbol
        self.side = side
        self.exit_mode = exit_mode
        self.require_contraction = require_contraction
        self.allow_reentry = allow_reentry
        self.rolling = rolling
        self.profile_publication_delay_ms = profile_publication_delay_ms
        self._setup: _Setup | None = None
        self._last_end: int | None = None

    def _reset(self, reason: str) -> TimingResult:
        self._setup = None
        return TimingResult(WavePhase.IDLE, reason)

    def _result(self, status: str, signal: TimingSignal | None = None) -> TimingResult:
        a = self._setup
        assert a is not None
        s = self.side
        return TimingResult(
            state=a.phase, status=status, signal=signal, setup_id=a.setup_id,
            breakout_level=s * a.level, breakout_time=a.start_ms, structure_floor=s * a.floor,
            impulse_origin=s * a.origin, extreme=s * a.peak, last_completed_gain=a.gain,
            prior_completed_gain=a.prior_gain,
            pullback_extreme=None if a.pullback is None else s * a.pullback,
            frozen_prior_high=None if a.frozen is None else s * a.frozen,
            leg_count=a.legs, momentum_ratio=a.ratio, touched=a.touched,
            target_at_entry=a.target_at_entry,
        )

    def _renewable(self, a: _Setup, t: int, evidence: FirstExit | None) -> bool:
        return bool(self.allow_reentry and a.first and a.first.risk_valid
                    and not a.renewed and not a.reached_first_extreme and evidence
                    and evidence.signal_id == a.first.signal_id and evidence.actual_fill is True
                    and a.first.decision_ms < evidence.entry_ms <= evidence.exit_ms
                    <= evidence.available_at_ms <= t
                    and math.isfinite(evidence.net_pnl) and evidence.net_pnl > 0
                    and evidence.frozen_target_touched is False)

    def _candidate(self, a: _Setup, t: int, entry: float, low: float, atr: float,
                   cost: float, risk: bool, contracted: bool, snapshot: str) -> tuple[str, TimingSignal | None]:
        s = self.side
        assert a.frozen is not None
        px = s * entry
        if not (math.isfinite(px) and entry > 0 and px > low and math.isfinite(cost) and cost >= 0):
            return "INVALID_ENTRY", None
        stop = min(low, px - 0.5 * atr)
        target = None
        if self.exit_mode == "FIXED_2R":
            target = px + 2 * (px - stop)
        elif self.exit_mode == "STRUCTURE":
            if a.frozen - px <= cost:
                return "INVALID_STRUCTURE_TARGET", None
            target = a.frozen
        if s * stop <= 0 or (target is not None and (not math.isfinite(target) or s * target <= 0)):
            return "INVALID_PRICE", None
        signal = TimingSignal(
            signal_id=f"STRUCTURE:{self.symbol}:{t}:{snapshot}", setup_id=a.setup_id, symbol=self.symbol,
            decision_ms=t, side=s, entry=entry, stop=s * stop,
            target=s * target if target is not None else None, frozen_extreme=s * a.frozen,
            exit_mode=self.exit_mode, risk_valid=risk, leg_count=a.legs, momentum_ratio=a.ratio,
            volume_contracted=contracted, snapshot_sha256=snapshot,
        )
        a.target_at_entry = signal.target
        if a.first is None:
            a.first = signal
        else:
            a.renewed = True
        return ("SIGNAL" if risk else "RISK_REJECTED"), signal

    def update(self, bars: ClosedBars, *, decision_ms: int, previous: VolumeProfile, atr: float,
               direction_allowed: bool, risk_valid: bool, estimated_entry: float | None = None,
               cost_per_unit: float = 0.0, first_exit: FirstExit | None = None,
               selection_sha256: str | None = None) -> TimingResult:
        """Consume each new closed bar once. A skipped interval cancels open setups."""
        b, s = bars.bars, self.side
        if type(decision_ms) is not int or decision_ms < 0 or b.timeframe_minutes != 15:
            raise ValueError("INVALID_CLOCK")
        if selection_sha256 is not None and not re.fullmatch("[0-9a-f]{64}", selection_sha256):
            raise ValueError("INVALID_SELECTION_FINGERPRINT")
        if type(direction_allowed) is not bool or type(risk_valid) is not bool:
            raise ValueError("INVALID_PERMISSION")
        end = decision_ms // BAR_MS * BAR_MS
        if self._last_end is not None and end <= self._last_end:
            raise ValueError("NON_INCREASING_CLOCK")
        last, self._last_end = self._last_end, end
        if last is not None and end - last != BAR_MS:
            return self._reset("GAP")
        if last is not None and last // DAY_MS != end // DAY_MS:
            self._setup = None
        i = int(np.searchsorted(b.ts, end)) - 1
        if (i < 1 or b.ts[i] != end - BAR_MS or b.ts[i - 1] != end - 2 * BAR_MS
                or not math.isfinite(atr) or atr <= 0):
            return self._reset("MISSING_BAR_OR_ATR")
        window = slice(max(i - 20, 0), i + 1)
        receipts = bars.available_at_ms[window]
        if (receipts.shape != b.ts[window].shape or receipts.dtype.kind not in "iu"
                or np.any(receipts > decision_ms) or np.any(receipts < b.ts[window] + BAR_MS)):
            return self._reset("INVALID_RECEIPT")
        if any(np.any(~np.isfinite(x[window]) | (x[window] <= 0))
               for x in (b.open, b.high, b.low, b.close, b.volume)):
            return self._reset("INVALID_BAR")
        expected = end if self.rolling else end // DAY_MS * DAY_MS
        if (bars.symbol != self.symbol or not previous.available_for(self.symbol, decision_ms)
                or previous.end_ms != expected
                or previous.start_ms != expected - DAY_MS
                or (not self.rolling and previous.available_at_ms != expected + self.profile_publication_delay_ms)
                or (previous.source == "APPROX_VP" and previous.source_version != bars.source_version)):
            return self._reset("MISSING_PROFILE")
        level = previous.vah if s == 1 else -previous.val
        high = float(b.high[i] if s == 1 else -b.low[i])
        low = float(b.low[i] if s == 1 else -b.high[i])
        close = s * float(b.close[i])
        buffer = 0.15 * atr
        a = self._setup
        if a is None:
            if s * b.close[i - 1] > level or close <= level + buffer:
                return self._reset("NO_BREAKOUT")
            anchor = _anchor(b, i, s)
            if anchor is None:
                return self._reset("NO_ANCHOR")
            setup_id = (f"{self.symbol}/{s}/{decision_ms}/{previous.source}/{previous.measure}/"
                        f"{previous.tick_size}/{self.rolling}/{self.exit_mode}/"
                         f"{self.require_contraction}/{self.allow_reentry}/{previous.data_sha256}/{bars.fingerprint}")
            self._setup = _Setup(setup_id, level, decision_ms, anchor, anchor, high, atr, previous, bars.source_version)
            return self._result("BREAKOUT")

        if decision_ms - a.start_ms >= DAY_MS:
            return self._reset("EXPIRED")
        if (bars.source_version != a.bar_source_version or (not self.rolling and previous != a.profile)
                or (previous.source, previous.source_version, previous.measure, previous.tick_size)
                != (a.profile.source, a.profile.source_version, a.profile.measure, a.profile.tick_size)):
            return self._reset("PROFILE_CHANGED")
        if close < a.floor:
            return self._reset("INVALIDATED")
        if a.first and high >= s * a.first.frozen_extreme:
            a.reached_first_extreme = True
        if a.phase == WavePhase.IMPULSE:
            a.peak = max(a.peak, high)
            if a.peak - close < 2 * atr:
                return self._result("IMPULSE")
            a.prior_gain, a.gain = a.gain, (a.peak - a.origin) / a.start_atr
            a.ratio = a.gain / a.prior_gain if a.prior_gain and a.prior_gain > 0 else None
            a.frozen, a.pullback, a.touched = a.peak, low, low <= a.level
            a.phase = WavePhase.PULLBACK
            return self._result("LEG_COMPLETED")

        # A previously closed bar must have touched. A newly observed wick
        # cannot justify a signal on this same bar. Freeze before next-leg updates.
        assert a.pullback is not None and a.frozen is not None
        touched_before = a.touched
        a.pullback = min(a.pullback, low)
        a.touched |= low <= a.level
        prev_high = b.high[i - 1] if s == 1 else -b.low[i - 1]
        contracted = bool(b.volume[i] < b.volume[i - 1])
        status, signal = "PULLBACK", None
        if (touched_before and close > max(a.level, prev_high) + buffer
                and (contracted or not self.require_contraction)):
            if not direction_allowed:
                status = "DIRECTION_BLOCKED"
            elif a.first is not None and not self._renewable(a, decision_ms, first_exit):
                status = "REENTRY_BLOCKED"
            else:
                entry = s * close if estimated_entry is None else estimated_entry
                # Bind the contemporaneous selection, frozen setup, profile and
                # underlying candles. Only a proven renewal can use an exit receipt.
                identity = (asdict(a), bars.fingerprint, selection_sha256, previous.data_sha256,
                            decision_ms, entry, atr, cost_per_unit, risk_valid,
                            asdict(first_exit) if a.first is not None else None)
                snapshot = hashlib.sha256(canonical_json(identity).encode()).hexdigest()
                status, signal = self._candidate(a, decision_ms, entry, low, atr, cost_per_unit,
                                                 risk_valid, contracted, snapshot)
        if close > a.frozen:
            a.legs += 1
            a.floor, a.origin = max(a.floor, a.pullback), a.pullback
            a.peak, a.start_atr, a.ratio = high, atr, None
            a.phase, a.pullback, a.touched = WavePhase.IMPULSE, None, False
            if status == "PULLBACK":
                status = "NEXT_LEG"
        return self._result(status, signal)
