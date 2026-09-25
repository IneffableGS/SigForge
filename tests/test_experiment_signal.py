"""GATE-E1: causal feature frame + experimental signal tests."""

from __future__ import annotations

import pytest

from sigforge.experiments.data_adapter import build_snapshot_from_raw
from sigforge.experiments.signal import (
    FEATURE_VERSION,
    MIN_FEATURE_BARS,
    SIGNAL_NAME,
    SIGNAL_VERSION,
    build_experimental_signal,
    build_feature_frame,
)

FIRST_OPEN_MS = 1_700_000_000_000
INTERVAL_MS = 300_000

UP_CLOSES = [100.0] * 25 + [101.0] * 5
DOWN_CLOSES = [100.0] * 25 + [99.0] * 5
FLAT_CLOSES = [100.0] * 30


def _bars(closes: list[float]) -> list[dict]:
    bars = []
    for i, close in enumerate(closes):
        bars.append(
            {
                "timestamp": FIRST_OPEN_MS + i * INTERVAL_MS,
                "open": close - 0.1,
                "high": close + 0.2,
                "low": close - 0.3,
                "close": close,
                "volume": 1.0,
            }
        )
    return bars


def _close_time(bars: list[dict], index: int = -1) -> int:
    return int(bars[index]["timestamp"]) + INTERVAL_MS


def _snapshot(closes: list[float], *, bars: list[dict] | None = None):
    bars = bars if bars is not None else _bars(closes)
    return build_snapshot_from_raw(
        symbol="SOLUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_close_time(bars),
    )


def test_feature_frame_is_built_from_closed_candles() -> None:
    bars = _bars(UP_CLOSES)
    snapshot = _snapshot(UP_CLOSES, bars=bars)
    assert snapshot.quality_status == "READY"

    frame = build_feature_frame(snapshot)
    assert frame is not None
    assert frame.feature_version == FEATURE_VERSION
    assert frame.symbol == "SOLUSDT"
    assert frame.timeframe == "5m"
    assert frame.bar_count == len(bars)
    assert frame.latest_closed_close_time == _close_time(bars)
    assert frame.market_data_fingerprint == snapshot.fingerprint
    assert frame.momentum_24 == pytest.approx(0.01, abs=1e-9)
    assert frame.regime in {"ranging", "trending", "high_volatility"}


def test_feature_frame_is_none_for_non_ready_snapshot() -> None:
    insufficient = build_snapshot_from_raw(
        symbol="SOLUSDT",
        timeframe="5m",
        bars=_bars([100.0] * 20),
        observed_at_ms=FIRST_OPEN_MS + 20 * INTERVAL_MS + 1000,
    )
    assert insufficient.quality_status == "INSUFFICIENT_HISTORY"
    assert build_feature_frame(insufficient) is None

    empty = build_snapshot_from_raw(
        symbol="SOLUSDT", timeframe="5m", bars=[], observed_at_ms=1
    )
    assert build_feature_frame(empty) is None


def test_feature_frame_requires_minimum_bars_for_momentum() -> None:
    short = build_snapshot_from_raw(
        symbol="SOLUSDT",
        timeframe="5m",
        bars=_bars([100.0] * (MIN_FEATURE_BARS - 1)),
        observed_at_ms=FIRST_OPEN_MS + MIN_FEATURE_BARS * INTERVAL_MS,
    )
    assert short.quality_status == "READY"
    assert build_feature_frame(short) is None
    assert build_experimental_signal(short) is None


def test_signal_is_long_on_positive_momentum() -> None:
    snapshot = _snapshot(UP_CLOSES)
    signal = build_experimental_signal(snapshot)
    assert signal is not None
    assert signal.value == 1
    assert signal.signal_name == SIGNAL_NAME
    assert signal.signal_version == SIGNAL_VERSION
    assert signal.feature_version == FEATURE_VERSION
    assert signal.momentum_24 == pytest.approx(0.01, abs=1e-9)
    assert signal.signal_candle_close_time == snapshot.latest_closed_close_time
    assert SIGNAL_NAME in signal.reason
    assert "momentum_24" in signal.reason


def test_signal_is_short_on_negative_momentum() -> None:
    signal = build_experimental_signal(_snapshot(DOWN_CLOSES))
    assert signal is not None
    assert signal.value == -1


def test_signal_is_flat_without_momentum() -> None:
    signal = build_experimental_signal(_snapshot(FLAT_CLOSES))
    assert signal is not None
    assert signal.value == 0
    assert signal.momentum_24 == pytest.approx(0.0, abs=1e-12)


def test_signal_binds_market_and_feature_fingerprints() -> None:
    snapshot = _snapshot(UP_CLOSES)
    frame = build_feature_frame(snapshot)
    signal = build_experimental_signal(snapshot)
    assert frame is not None and signal is not None
    assert signal.market_data_fingerprint == snapshot.fingerprint
    assert signal.feature_fingerprint == frame.feature_fingerprint
    assert len(signal.signal_fingerprint) == 64


def test_signal_is_deterministic() -> None:
    snapshot = _snapshot(UP_CLOSES)
    one = build_experimental_signal(snapshot)
    two = build_experimental_signal(snapshot)
    assert one is not None and two is not None
    assert one.signal_fingerprint == two.signal_fingerprint


def test_signal_fingerprint_binds_the_absolute_market_snapshot() -> None:
    """Relative features are scale-invariant; the market binding is not.

    100->101 and 50->50.5 give the same momentum/vol/rsi state, so the feature
    fingerprint legitimately coincides. The signal must still differ because it
    binds the market snapshot fingerprint.
    """
    other_closes = [50.0] * 25 + [50.5] * 5
    base = build_experimental_signal(_snapshot(UP_CLOSES))
    other = build_experimental_signal(_snapshot(other_closes))
    assert base is not None and other is not None
    assert base.value == other.value == 1
    assert base.feature_fingerprint == other.feature_fingerprint
    assert base.market_data_fingerprint != other.market_data_fingerprint
    assert base.signal_fingerprint != other.signal_fingerprint


def test_signal_is_none_for_unknown_signal_name() -> None:
    snapshot = _snapshot(UP_CLOSES)
    assert build_experimental_signal(snapshot, signal_name="NOT-A-SIGNAL") is None


def test_signal_uses_only_closed_candles() -> None:
    bars = _bars(UP_CLOSES)
    in_progress = {
        "timestamp": int(bars[-1]["timestamp"]) + INTERVAL_MS,
        "open": 100.0,
        "high": 999.0,
        "low": 1.0,
        "close": 999.0,
        "volume": 1.0,
    }
    snapshot = build_snapshot_from_raw(
        symbol="SOLUSDT",
        timeframe="5m",
        bars=[*bars, in_progress],
        observed_at_ms=_close_time(bars),
    )
    assert len(snapshot.closed_bars) == len(bars)

    signal = build_experimental_signal(snapshot)
    assert signal is not None
    assert signal.signal_candle_close_time == _close_time(bars)
    assert signal.signal_candle_close_time <= snapshot.observed_at


def test_signal_is_none_for_stale_snapshot() -> None:
    bars = _bars(UP_CLOSES)
    stale = build_snapshot_from_raw(
        symbol="SOLUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_close_time(bars) + 3 * INTERVAL_MS,
    )
    assert stale.quality_status == "STALE_DATA"
    assert build_feature_frame(stale) is None
    assert build_experimental_signal(stale) is None
