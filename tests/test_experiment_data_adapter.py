"""Commit A: ExperimentalStrategyDataAdapter closed-5m consumer tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sigforge.experiments.contracts import ExperimentalMarketDataSnapshot
from sigforge.experiments.data_adapter import (
    INTERVAL_MS_BY_TIMEFRAME,
    build_snapshot_from_hub,
    build_snapshot_from_raw,
)
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def _closed_bars(n: int, *, first_open_ms: int = 1_700_000_000_000) -> list[dict]:
    bars = []
    for i in range(n):
        open_ms = first_open_ms + i * INTERVAL_MS_BY_TIMEFRAME["5m"]
        close = 100.0 + (i % 7) * 0.1
        bars.append(
            {
                "timestamp": open_ms,
                "open": close - 0.1,
                "high": close + 0.2,
                "low": close - 0.3,
                "close": close,
                "volume": 1.0,
            }
        )
    return bars


def _observed_ms(bars: list[dict]) -> int:
    return bars[-1]["timestamp"] + INTERVAL_MS_BY_TIMEFRAME["5m"] + 1000


def test_ready_snapshot_from_21_closed_bars() -> None:
    bars = _closed_bars(21)
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "READY"
    assert snap.symbol == "BTCUSDT"
    assert snap.timeframe == "5m"
    assert len(snap.closed_bars) == 21
    assert snap.latest_closed_close_time == bars[-1]["timestamp"] + 300_000


def test_in_progress_bar_is_excluded_at_boundary() -> None:
    bars = _closed_bars(21)
    # Observed exactly at the last bar's close_time (approved boundary: <=).
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=bars[-1]["timestamp"] + 300_000,
    )
    assert snap.quality_status == "READY"
    assert snap.latest_closed_close_time == bars[-1]["timestamp"] + 300_000


def test_in_progress_future_bar_is_rejected() -> None:
    bars = _closed_bars(21)
    future = {
        "timestamp": bars[-1]["timestamp"] + 300_000,
        "open": 100.0,
        "high": 101.0,
        "low": 99.0,
        "close": 100.5,
        "volume": 1.0,
    }
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=[*bars, future],
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "READY"
    assert len(snap.closed_bars) == 21
    assert snap.latest_closed_close_time == bars[-1]["timestamp"] + 300_000


def test_insufficient_history_is_no_decision() -> None:
    bars = _closed_bars(20)
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "INSUFFICIENT_HISTORY"


def test_data_unavailable_when_empty() -> None:
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT", timeframe="5m", bars=[], observed_at_ms=1
    )
    assert snap.quality_status == "DATA_UNAVAILABLE"


def test_gap_is_invalid() -> None:
    bars = _closed_bars(21)
    bars[10]["timestamp"] += 300_000  # 10-minute gap
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "DATA_INVALID"


def test_duplicate_timestamp_is_invalid() -> None:
    bars = _closed_bars(21)
    bars[5] = dict(bars[4])
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "DATA_INVALID"


def test_out_of_order_is_invalid() -> None:
    bars = _closed_bars(21)
    bars[3], bars[4] = bars[4], bars[3]
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "DATA_INVALID"


def test_invalid_ohlc_is_invalid() -> None:
    bars = _closed_bars(21)
    bars[5]["high"] = 50.0  # below low/open/close
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "DATA_INVALID"


def test_wrong_timeframe_is_invalid() -> None:
    bars = _closed_bars(21, first_open_ms=1_700_000_000_000)
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="1h",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "DATA_INVALID"


def test_stale_data_is_stale() -> None:
    bars = _closed_bars(21)
    observed = bars[-1]["timestamp"] + 300_000 + 3 * 300_000
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=observed,
    )
    assert snap.quality_status == "STALE_DATA"


def test_deterministic_fingerprint_excludes_observed_at() -> None:
    bars = _closed_bars(21)
    one = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    two = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars) + 60_000,
    )
    assert one.fingerprint == two.fingerprint
    assert one.observed_at != two.observed_at


def test_fingerprint_changes_with_bars() -> None:
    bars = _closed_bars(21)
    one = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    bars2 = [dict(b) for b in bars]
    bars2[-1]["close"] += 0.5
    two = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars2,
        observed_at_ms=_observed_ms(bars2),
    )
    assert one.fingerprint != two.fingerprint


def test_single_observed_now_boundary_is_frozen() -> None:
    """All bars use one t0; none are judged against per-bar now values."""
    bars = _closed_bars(21)
    t0 = _observed_ms(bars)
    one = build_snapshot_from_raw(
        symbol="BTCUSDT", timeframe="5m", bars=bars, observed_at_ms=t0
    )
    assert one.observed_at == t0
    assert one.latest_closed_close_time <= t0


def test_hub_snapshot_wrong_symbol_is_invalid() -> None:
    bars = _closed_bars(21)
    hub_snap = MarketSnapshot(
        symbol="ETHUSDT",
        timeframe="5m",
        ohlcv=[OHLCVBar(**b) for b in bars],
    )
    snap = build_snapshot_from_hub(
        hub_snap,
        expected_symbol="BTCUSDT",
        expected_timeframe="5m",
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "DATA_INVALID"


def test_hub_snapshot_ready() -> None:
    bars = _closed_bars(21)
    hub_snap = MarketSnapshot(
        symbol="BTCUSDT",
        timeframe="5m",
        ohlcv=[OHLCVBar(**b) for b in bars],
    )
    snap = build_snapshot_from_hub(
        hub_snap,
        expected_symbol="BTCUSDT",
        expected_timeframe="5m",
        observed_at_ms=_observed_ms(bars),
    )
    assert snap.quality_status == "READY"


def test_snapshot_is_immutable_model() -> None:
    bars = _closed_bars(21)
    snap = build_snapshot_from_raw(
        symbol="BTCUSDT",
        timeframe="5m",
        bars=bars,
        observed_at_ms=_observed_ms(bars),
    )
    assert isinstance(snap, ExperimentalMarketDataSnapshot)
    with pytest.raises(Exception):
        snap.closed_bars = []  # type: ignore[misc]
