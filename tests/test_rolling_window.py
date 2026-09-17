"""Gate 1 / R1: rolling 1H-30D production research window tests."""

from __future__ import annotations

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.rolling_window import (
    DEFAULT_WINDOW_BARS,
    INTERVAL_MS,
    TIMEFRAME,
    RollingWindowError,
    build_rolling_window,
)

FIRST_OPEN_MS = 1_700_000_000_000
WINDOW = 72  # 3 days — small deterministic window for tests


def _bars(n: int, *, first_open_ms: int = FIRST_OPEN_MS, interval: int = INTERVAL_MS):
    bars = []
    for i in range(n):
        close = 100.0 + (i % 11) * 0.25
        bars.append(
            OHLCVBar(
                timestamp=first_open_ms + i * interval,
                open=close - 0.1,
                high=close + 0.2,
                low=close - 0.3,
                close=close,
                volume=1.0 + (i % 5) * 0.1,
            )
        )
    return bars


def _as_of(bars) -> int:
    return int(bars[-1].timestamp) + INTERVAL_MS


def test_builds_exact_window_with_provenance() -> None:
    bars = _bars(WINDOW + 10)
    window = build_rolling_window(
        bars,
        symbol="BTCUSDT",
        as_of_ms=_as_of(bars),
        source="market-data-hub",
        source_identity="binance:usdm-futures",
        window_bars=WINDOW,
    )
    assert window.timeframe == TIMEFRAME
    assert window.bar_count == WINDOW
    assert window.bars == tuple(bars[-WINDOW:])
    assert window.window_end_ms == window.latest_closed_close_time_ms == _as_of(bars)
    assert window.latest_closed_open_time_ms == int(bars[-1].timestamp)
    assert window.window_start_ms == int(bars[-WINDOW].timestamp)
    assert window.window_start_ms == window.latest_closed_open_time_ms - (WINDOW - 1) * INTERVAL_MS
    assert window.dropped_unclosed_bars == 0
    assert len(window.fingerprint) == 64
    assert DEFAULT_WINDOW_BARS == 720


def test_unclosed_in_progress_bar_is_dropped_not_used() -> None:
    bars = _bars(WINDOW)
    as_of = _as_of(bars)
    in_progress = OHLCVBar(
        timestamp=int(bars[-1].timestamp) + INTERVAL_MS,
        open=100.0,
        high=999.0,
        low=1.0,
        close=999.0,
        volume=1.0,
    )
    window = build_rolling_window(
        [*bars, in_progress],
        symbol="BTCUSDT",
        as_of_ms=as_of,
        source="market-data-hub",
        window_bars=WINDOW,
    )
    assert window.dropped_unclosed_bars == 1
    assert window.window_end_ms == as_of
    assert window.bars[-1].close != 999.0


def test_gap_is_rejected_and_never_filled() -> None:
    bars = _bars(WINDOW + 2)
    del bars[5]  # drop one hour -> 2-interval hole (never silently filled)
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            bars,
            symbol="BTCUSDT",
            as_of_ms=_as_of(bars),
            source="market-data-hub",
            window_bars=WINDOW,
        )
    assert exc.value.reason == "WRONG_TIMEFRAME_OR_GAP"


def test_duplicate_timestamp_is_rejected() -> None:
    bars = _bars(WINDOW + 1)
    bars[3] = bars[3].model_copy(update={"timestamp": int(bars[2].timestamp)})
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            bars,
            symbol="BTCUSDT",
            as_of_ms=_as_of(bars),
            source="market-data-hub",
            window_bars=WINDOW,
        )
    assert exc.value.reason == "DUPLICATE_OR_OUT_OF_ORDER_TIMESTAMP"


def test_out_of_order_is_rejected() -> None:
    bars = _bars(WINDOW + 1)
    bars[1], bars[2] = bars[2], bars[1]
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            bars,
            symbol="BTCUSDT",
            as_of_ms=_as_of(bars),
            source="market-data-hub",
            window_bars=WINDOW,
        )
    assert exc.value.reason == "DUPLICATE_OR_OUT_OF_ORDER_TIMESTAMP"


def test_wrong_timeframe_is_rejected() -> None:
    bars = _bars(WINDOW + 1, interval=300_000)  # 5m series is not a 1H window
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            bars,
            symbol="BTCUSDT",
            as_of_ms=_as_of(bars),
            source="market-data-hub",
            window_bars=WINDOW,
        )
    assert exc.value.reason == "WRONG_TIMEFRAME_OR_GAP"


def test_insufficient_bars_is_rejected() -> None:
    bars = _bars(WINDOW - 1)
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            bars,
            symbol="BTCUSDT",
            as_of_ms=_as_of(bars),
            source="market-data-hub",
            window_bars=WINDOW,
        )
    assert exc.value.reason == "INSUFFICIENT_BARS"


def test_stale_window_is_rejected() -> None:
    bars = _bars(WINDOW)
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            bars,
            symbol="BTCUSDT",
            as_of_ms=_as_of(bars) + 2 * INTERVAL_MS,
            source="market-data-hub",
            window_bars=WINDOW,
        )
    assert exc.value.reason == "STALE_DATA"


def test_strict_freshness_requires_as_of_at_close() -> None:
    bars = _bars(WINDOW)
    # one interval old is allowed by default, rejected when max_staleness_ms=0
    build_rolling_window(
        bars,
        symbol="BTCUSDT",
        as_of_ms=_as_of(bars) + INTERVAL_MS,
        source="market-data-hub",
        window_bars=WINDOW,
    )
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            bars,
            symbol="BTCUSDT",
            as_of_ms=_as_of(bars) + INTERVAL_MS,
            source="market-data-hub",
            window_bars=WINDOW,
            max_staleness_ms=0,
        )
    assert exc.value.reason == "STALE_DATA"


def test_empty_and_no_closed_bar_are_rejected() -> None:
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            [], symbol="BTCUSDT", as_of_ms=1, source="market-data-hub", window_bars=WINDOW
        )
    assert exc.value.reason == "NO_BARS"

    bars = _bars(3)
    with pytest.raises(RollingWindowError) as exc:
        build_rolling_window(
            bars,
            symbol="BTCUSDT",
            as_of_ms=int(bars[0].timestamp) + 1,
            source="market-data-hub",
            window_bars=WINDOW,
        )
    assert exc.value.reason == "NO_CLOSED_BAR"


def test_fingerprint_is_deterministic_and_content_bound() -> None:
    bars = _bars(WINDOW)
    one = build_rolling_window(
        bars, symbol="BTCUSDT", as_of_ms=_as_of(bars), source="market-data-hub", window_bars=WINDOW
    )
    two = build_rolling_window(
        bars, symbol="BTCUSDT", as_of_ms=_as_of(bars), source="market-data-hub", window_bars=WINDOW
    )
    assert one.fingerprint == two.fingerprint

    changed = list(bars)
    changed[-1] = changed[-1].model_copy(update={"close": float(changed[-1].close) + 1.0})
    three = build_rolling_window(
        changed, symbol="BTCUSDT", as_of_ms=_as_of(changed), source="market-data-hub", window_bars=WINDOW
    )
    assert three.fingerprint != one.fingerprint
    assert one.manifest()["bar_count"] == WINDOW
