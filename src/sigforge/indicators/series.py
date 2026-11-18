"""OHLCV time-series container, resampling, session tagging and point-in-time multi-timeframe alignment.

Technical indicators in ``sigforge.indicators`` operate on single-asset OHLCV time series (unlike
cross-sectional panel factors in ``sigforge.layer2_factor``). Every resampling and alignment helper
here is causal by construction: a higher-timeframe bar becomes visible to a lower-timeframe bar only
once its ``close_ts`` is at or before the lower-timeframe bar's ``close_ts``.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

MINUTE_MS = 60_000
DAY_MS = 86_400_000


@dataclass(frozen=True)
class OHLCVSeries:
    """Contiguous, time-ordered OHLCV series for one symbol and timeframe."""

    ts: np.ndarray  # int64 open timestamps in UTC ms
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    timeframe_minutes: int = 1
    quote_volume: np.ndarray | None = None
    taker_buy_volume: np.ndarray | None = None
    session: np.ndarray | None = None  # optional string/object tags e.g. "regular", "premarket"
    spread: np.ndarray | None = None  # optional bar spread in price units

    def __post_init__(self) -> None:
        if self.timeframe_minutes <= 0:
            raise ValueError(f"timeframe_minutes must be positive, got {self.timeframe_minutes}")
        n = len(self.ts)
        for name in ("open", "high", "low", "close", "volume"):
            if len(getattr(self, name)) != n:
                raise ValueError(f"OHLCVSeries length mismatch for {name}: {len(getattr(self, name))} != {n}")
        for name in ("quote_volume", "taker_buy_volume", "session", "spread"):
            arr = getattr(self, name)
            if arr is not None and len(arr) != n:
                raise ValueError(f"OHLCVSeries length mismatch for {name}: {len(arr)} != {n}")
        if n > 1 and np.any(np.diff(self.ts) <= 0):
            raise ValueError("OHLCVSeries timestamps must be strictly increasing")

    def __len__(self) -> int:
        return len(self.ts)

    @property
    def close_ts(self) -> np.ndarray:
        """Causal completion timestamp (ms) of each bar."""
        return self.ts + self.timeframe_minutes * MINUTE_MS

    def slice(self, start: int = 0, end: int | None = None) -> OHLCVSeries:
        """Return a sub-series ``[start:end]`` preserving optional arrays."""
        s = slice(start, end)
        return OHLCVSeries(
            ts=self.ts[s],
            open=self.open[s],
            high=self.high[s],
            low=self.low[s],
            close=self.close[s],
            volume=self.volume[s],
            timeframe_minutes=self.timeframe_minutes,
            quote_volume=self.quote_volume[s] if self.quote_volume is not None else None,
            taker_buy_volume=self.taker_buy_volume[s] if self.taker_buy_volume is not None else None,
            session=self.session[s] if self.session is not None else None,
            spread=self.spread[s] if self.spread is not None else None,
        )

    def mirror(self) -> OHLCVSeries:
        """Price-inverted series (``-price``; highs and lows swap) for symmetric long/short checks."""
        return OHLCVSeries(
            ts=self.ts,
            open=-self.open,
            high=-self.low,
            low=-self.high,
            close=-self.close,
            volume=self.volume,
            timeframe_minutes=self.timeframe_minutes,
            quote_volume=self.quote_volume,
            taker_buy_volume=self.taker_buy_volume,
            session=self.session,
            spread=self.spread,
        )

    @classmethod
    def from_rows(cls, rows: Sequence[Mapping[str, object]], *, timeframe_minutes: int = 1) -> OHLCVSeries:
        """Build from sequence of dicts with ``ts`` (or ``timestamp``/``time``), ``open``, ``high``, ``low``,
        ``close``, ``volume`` and optional ``quote_volume``, ``taker_buy_volume``, ``session``, ``spread``."""
        if not rows:
            empty_i = np.array([], dtype=np.int64)
            empty_f = np.array([], dtype=np.float64)
            return cls(empty_i, empty_f, empty_f, empty_f, empty_f, empty_f, timeframe_minutes=timeframe_minutes)
        ordered = sorted(rows, key=lambda r: int(r.get("ts") if r.get("ts") is not None else (r.get("timestamp") if r.get("timestamp") is not None else r["time"])))
        ts = np.array(
            [int(r.get("ts") if r.get("ts") is not None else (r.get("timestamp") if r.get("timestamp") is not None else r["time"])) for r in ordered],
            dtype=np.int64,
        )
        open_ = np.array([float(r["open"]) for r in ordered], dtype=np.float64)
        high = np.array([float(r["high"]) for r in ordered], dtype=np.float64)
        low = np.array([float(r["low"]) for r in ordered], dtype=np.float64)
        close = np.array([float(r["close"]) for r in ordered], dtype=np.float64)
        volume = np.array([float(r.get("volume", 0.0)) for r in ordered], dtype=np.float64)
        qv = (
            np.array([float(r["quote_volume"]) if r.get("quote_volume") is not None else np.nan for r in ordered], dtype=np.float64)
            if any(r.get("quote_volume") is not None for r in ordered)
            else None
        )
        tbv = (
            np.array([float(r["taker_buy_volume"]) if r.get("taker_buy_volume") is not None else np.nan for r in ordered], dtype=np.float64)
            if any(r.get("taker_buy_volume") is not None for r in ordered)
            else None
        )
        sess = (
            np.array([str(r.get("session") or "regular") for r in ordered], dtype=object)
            if any(r.get("session") is not None for r in ordered)
            else None
        )
        spr = (
            np.array([float(r["spread"]) if r.get("spread") is not None else np.nan for r in ordered], dtype=np.float64)
            if any(r.get("spread") is not None for r in ordered)
            else None
        )
        return cls(
            ts=ts,
            open=open_,
            high=high,
            low=low,
            close=close,
            volume=volume,
            timeframe_minutes=timeframe_minutes,
            quote_volume=qv,
            taker_buy_volume=tbv,
            session=sess,
            spread=spr,
        )


def resample_ohlcv(series: OHLCVSeries, minutes: int) -> OHLCVSeries:
    """Epoch-aligned OHLCV resampling to ``minutes`` (e.g. 5, 60, 1440 for UTC day).

    Raises ValueError if ``minutes < series.timeframe_minutes``. The final bucket may be incomplete;
    callers enforcing causal higher-timeframe reads should compare against ``close_ts``.
    """
    if minutes <= 0:
        raise ValueError(f"target timeframe must be positive, got {minutes}")
    if minutes < series.timeframe_minutes:
        raise ValueError(f"cannot downsample {series.timeframe_minutes}m to shorter {minutes}m")
    if len(series) == 0:
        empty_i = np.array([], dtype=np.int64)
        empty_f = np.array([], dtype=np.float64)
        return OHLCVSeries(empty_i, empty_f, empty_f, empty_f, empty_f, empty_f, timeframe_minutes=minutes)
    if minutes == series.timeframe_minutes:
        return series
    bucket = series.ts // (minutes * MINUTE_MS)
    starts = np.flatnonzero(np.r_[True, bucket[1:] != bucket[:-1]])
    ends = np.r_[starts[1:], len(bucket)]
    qv = np.add.reduceat(np.nan_to_num(series.quote_volume, nan=0.0), starts) if series.quote_volume is not None else None
    tbv = np.add.reduceat(np.nan_to_num(series.taker_buy_volume, nan=0.0), starts) if series.taker_buy_volume is not None else None
    sess = None
    if series.session is not None:
        tags = []
        for a, b in zip(starts, ends):
            chunk = set(series.session[a:b].tolist())
            tags.append("regular" if "regular" in chunk else str(series.session[b - 1]))
        sess = np.array(tags, dtype=object)
    spr = np.maximum.reduceat(np.nan_to_num(series.spread, nan=0.0), starts) if series.spread is not None else None
    return OHLCVSeries(
        ts=bucket[starts] * minutes * MINUTE_MS,
        open=series.open[starts],
        high=np.maximum.reduceat(series.high, starts),
        low=np.minimum.reduceat(series.low, starts),
        close=series.close[ends - 1],
        volume=np.add.reduceat(series.volume, starts),
        timeframe_minutes=minutes,
        quote_volume=qv,
        taker_buy_volume=tbv,
        session=sess,
        spread=spr,
    )


def align_higher_timeframe(base_close_ts: np.ndarray, higher_close_ts: np.ndarray, higher_values: np.ndarray) -> np.ndarray:
    """Point-in-time higher-timeframe alignment: for each base bar ``i``, return the value of the most
    recent higher-timeframe bar that has already closed (``higher_close_ts <= base_close_ts[i]``),
    or ``NaN`` if no higher bar has closed yet.
    """
    out = np.full(len(base_close_ts), np.nan, dtype=np.float64)
    if len(base_close_ts) == 0 or len(higher_close_ts) == 0:
        return out
    idx = np.searchsorted(higher_close_ts, base_close_ts, side="right") - 1
    valid = idx >= 0
    out[valid] = np.asarray(higher_values, dtype=np.float64)[idx[valid]]
    return out


def utc_minute_of_day(ts_ms: np.ndarray) -> np.ndarray:
    """Minutes since 00:00 UTC [0..1439] for each bar open timestamp."""
    return ((np.asarray(ts_ms, dtype=np.int64) % DAY_MS) // MINUTE_MS).astype(np.int64)


def is_in_opening_blackout(ts_ms: int, *, session_open_utc_minutes: int | None, avoidance_minutes: int) -> bool:
    """Whether ``ts_ms`` falls within ``[session_open, session_open + avoidance_minutes)`` UTC."""
    if session_open_utc_minutes is None or avoidance_minutes <= 0:
        return False
    minute = int((ts_ms % DAY_MS) // MINUTE_MS)
    elapsed = (minute - session_open_utc_minutes) % 1440
    return 0 <= elapsed < avoidance_minutes


def infer_session_tags(
    ts_ms: np.ndarray,
    *,
    session_open_utc_minutes: int | None,
    session_close_utc_minutes: int | None,
) -> np.ndarray:
    """Tag each bar as ``'regular'`` if inside ``[open, close)`` UTC, else ``'premarket'``."""
    if session_open_utc_minutes is None or session_close_utc_minutes is None:
        return np.full(len(ts_ms), "regular", dtype=object)
    mods = utc_minute_of_day(ts_ms)
    if session_open_utc_minutes < session_close_utc_minutes:
        inside = (mods >= session_open_utc_minutes) & (mods < session_close_utc_minutes)
    else:
        inside = (mods >= session_open_utc_minutes) | (mods < session_close_utc_minutes)
    return np.where(inside, "regular", "premarket").astype(object)
