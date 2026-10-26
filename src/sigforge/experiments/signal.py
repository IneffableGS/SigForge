"""Causal feature frame -> experimental signal (GATE-E1).

Reuses ``layer7_evolution.research.features`` (vectorized, strictly
backward-looking rolling/shift features) so the experiment chain has a real
Data layer -> Feature -> Signal stage instead of a hardcoded decision.

Experiment/research plane only: this module never imports execution,
certification, candidate or claim-plane modules, never reads unclosed candles
and never places orders.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from sigforge.experiments.contracts import (
    ExperimentalMarketDataSnapshot,
    canonical_fingerprint,
    sha256_hex,
)
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.features import (
    build_causal_frame,
    signal_columns,
)

FEATURE_VERSION = "causal-frame-v1"
SIGNAL_NAME = "MOM-1"
SIGNAL_VERSION = "mom-causal-v1"
# momentum_24 needs 24 lags; one extra bar makes the latest signal well defined.
MIN_FEATURE_BARS = 25

_FEATURE_COLUMNS = ("momentum_24", "momentum_20", "rsi_14", "volatility_20")


@dataclass(frozen=True)
class ExperimentalFeatureFrame:
    """One causal feature row computed from closed candles only."""

    symbol: str
    timeframe: str
    feature_version: str
    bar_count: int
    latest_closed_open_time: int
    latest_closed_close_time: int
    market_data_fingerprint: str
    feature_fingerprint: str
    momentum_24: float
    momentum_20: float
    rsi_14: float
    volatility_20: float
    regime: str


@dataclass(frozen=True)
class ExperimentalSignal:
    """One deterministic, causal signal bound to a closed-candle boundary."""

    signal_name: str
    signal_version: str
    feature_version: str
    symbol: str
    timeframe: str
    value: int
    momentum_24: float
    regime: str
    signal_candle_open_time: int
    signal_candle_close_time: int
    market_data_fingerprint: str
    feature_fingerprint: str
    signal_fingerprint: str
    reason: str


def _to_ohlcv(bars: tuple[dict[str, Any], ...]) -> list[OHLCVBar]:
    return [
        OHLCVBar(
            timestamp=int(bar["timestamp"]),
            open=float(bar["open"]),
            high=float(bar["high"]),
            low=float(bar["low"]),
            close=float(bar["close"]),
            volume=float(bar["volume"]),
        )
        for bar in bars
    ]


def _build_frame(
    snapshot: ExperimentalMarketDataSnapshot,
) -> tuple[ExperimentalFeatureFrame, Any] | None:
    """Return (typed frame, causal DataFrame) or None (fail-closed)."""
    if snapshot.quality_status != "READY":
        return None
    bars = snapshot.closed_bars
    if len(bars) < MIN_FEATURE_BARS:
        return None
    if (
        snapshot.latest_closed_open_time is None
        or snapshot.latest_closed_close_time is None
    ):
        return None

    raw_frame = build_causal_frame(_to_ohlcv(bars))
    row = raw_frame.iloc[-1]
    values = {column: float(row[column]) for column in _FEATURE_COLUMNS}
    if not all(math.isfinite(value) for value in values.values()):
        return None

    regime = str(row["regime"])
    feature_fingerprint = canonical_fingerprint(
        {
            "feature_version": FEATURE_VERSION,
            "symbol": snapshot.symbol,
            "timeframe": snapshot.timeframe,
            "bar_count": len(bars),
            "latest_closed_close_time": int(snapshot.latest_closed_close_time),
            "regime": regime,
            **values,
        }
    )
    typed = ExperimentalFeatureFrame(
        symbol=snapshot.symbol,
        timeframe=snapshot.timeframe,
        feature_version=FEATURE_VERSION,
        bar_count=len(bars),
        latest_closed_open_time=int(snapshot.latest_closed_open_time),
        latest_closed_close_time=int(snapshot.latest_closed_close_time),
        market_data_fingerprint=snapshot.fingerprint,
        feature_fingerprint=feature_fingerprint,
        momentum_24=values["momentum_24"],
        momentum_20=values["momentum_20"],
        rsi_14=values["rsi_14"],
        volatility_20=values["volatility_20"],
        regime=regime,
    )
    return typed, raw_frame


def build_feature_frame(
    snapshot: ExperimentalMarketDataSnapshot,
) -> ExperimentalFeatureFrame | None:
    """Causal feature row for one READY closed-candle snapshot, else None."""
    built = _build_frame(snapshot)
    return None if built is None else built[0]


def build_experimental_signal(
    snapshot: ExperimentalMarketDataSnapshot,
    *,
    signal_name: str = SIGNAL_NAME,
) -> ExperimentalSignal | None:
    """Build one signal from the latest closed candle; None when unavailable."""
    built = _build_frame(snapshot)
    if built is None:
        return None
    frame, raw_frame = built
    columns = signal_columns(raw_frame)
    if signal_name not in columns:
        return None
    value = int(columns[signal_name][-1])

    signal_fingerprint = sha256_hex(
        "|".join(
            [
                signal_name,
                SIGNAL_VERSION,
                frame.feature_fingerprint,
                frame.market_data_fingerprint,
                str(frame.latest_closed_close_time),
                str(value),
            ]
        )
    )
    reason = (
        f"{signal_name}={value:+d} "
        f"momentum_24={frame.momentum_24:.6f} regime={frame.regime}"
    )
    return ExperimentalSignal(
        signal_name=signal_name,
        signal_version=SIGNAL_VERSION,
        feature_version=frame.feature_version,
        symbol=frame.symbol,
        timeframe=frame.timeframe,
        value=value,
        momentum_24=frame.momentum_24,
        regime=frame.regime,
        signal_candle_open_time=frame.latest_closed_open_time,
        signal_candle_close_time=frame.latest_closed_close_time,
        market_data_fingerprint=frame.market_data_fingerprint,
        feature_fingerprint=frame.feature_fingerprint,
        signal_fingerprint=signal_fingerprint,
        reason=reason,
    )
