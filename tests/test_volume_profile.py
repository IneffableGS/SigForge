"""Synthetic observations only. No venue or research-store access."""
from dataclasses import replace

import numpy as np
import pytest

from sigforge.indicators.series import DAY_MS, MINUTE_MS, OHLCVSeries
from sigforge.layer1_data.sources.trades.binance_ws import TradeTick
from sigforge.layer7_evolution.research.market_snapshot import MarketHistory, Revision, as_of
from sigforge.layer7_evolution.research.volume_profile import (
    BAR_MS, PublishedTrade, TradeBucket, profiles_from_minutes, profiles_from_trades,
)

T = 10 * DAY_MS
END = T + 4 * BAR_MS


def history():
    ts = T - DAY_MS + np.arange(1560) * MINUTE_MS
    p = np.where(ts < T, 2.0, 3.0)
    # HLC3 = p + 0.2, different from close
    bars = OHLCVSeries(ts, p, p + 0.9, p - 0.3, p, np.ones(len(p)), quote_volume=p + 0.2)
    return MarketHistory(bars, bars.close_ts, "fixture", symbol="X")


def approx(src, t=END, measure="quote"):
    return profiles_from_minutes(as_of(src, t, minutes=1), decision_ms=t, tick_size=0.1, measure=measure)


def test_minute_typical_price_exact_ticks_fixed_windows_and_prefix():
    src = history()
    before = approx(src, END - 1)
    result = approx(src)
    assert before.current.reason == "WARMUP"
    assert before.previous == result.previous
    assert result.previous.source == "APPROX_VP"
    assert (result.previous.val, result.previous.vah, result.previous.poc) == (2.2, 2.3, 2.2)
    assert result.current.status == "AVAILABLE"
    assert result.current.poc == 3.2
    assert result.current.total == 60 * 3.2
    assert result.rolling.total == pytest.approx(1380 * 2.2 + 60 * 3.2)
    assert result.rolling.start_ms == END - DAY_MS
    assert result.rolling.end_ms == END
    assert approx(src, measure="base").current.total == 60
    src.bars.high[1500:] = np.nan
    src.bars.quote_volume[1500:] = 1e12
    assert approx(src) == result
    assert approx(replace(src, bars=src.bars.slice(0, 1500),
                          available_at_ms=src.available_at_ms[:1500])) == result


def test_late_previous_day_and_missing_current_data_fail_closed():
    src = history()
    src.available_at_ms[1439] = T + 1
    assert approx(src, T).previous.reason == "INCOMPLETE_MINUTES"
    assert approx(src).previous.reason == "UNAVAILABLE_MINUTES"
    src.bars.quote_volume[1455] = np.nan
    assert approx(src).current.reason == "INVALID_MINUTES"
    assert approx(src, measure="base").current.status == "AVAILABLE"
    src.bars.low[1460] = 0
    assert approx(src).current.reason == "INCOMPLETE_MINUTES"
    with pytest.raises(ValueError, match="TICK"):
        profiles_from_minutes(as_of(src, END, minutes=1), decision_ms=END, tick_size=0)


def test_previous_day_cache_is_immutable_across_late_revisions():
    original = history()
    change = Revision(T - MINUTE_MS, T + 1, "corrected", 90, 91, 89, 90, 1e6, 90e6)
    revised = replace(original, revisions=(change,))
    sealed = approx(revised, T).previous
    assert sealed == approx(original, T).previous
    current = as_of(revised, END, minutes=1)
    assert approx(revised).previous.status == "BLOCKED"
    reused = profiles_from_minutes(current, decision_ms=END, tick_size=0.1, sealed_previous=sealed)
    assert reused.previous == sealed and reused.rolling.poc == 90
    with pytest.raises(ValueError, match="DAY_SEAL"):
        profiles_from_minutes(current, decision_ms=END, tick_size=1, sealed_previous=sealed)
    with pytest.raises(ValueError, match="DAY_SEAL"):
        profiles_from_minutes(current, decision_ms=END + DAY_MS, tick_size=0.1, sealed_previous=sealed)


def trades(prices, quantities):
    observations, coverage = [], []
    for i, (price, qty) in enumerate(zip(prices, quantities, strict=True)):
        t = T + BAR_MS * i
        tick = TradeTick("X", t + 1, price, qty, False, i)
        observations.append(PublishedTrade(tick, t, t + 2))
        coverage.append(TradeBucket("X", t, t + BAR_MS, 1, "fixture"))
    return observations, coverage


def real(rows, coverage, measure="base"):
    return profiles_from_trades(rows, coverage, symbol="X", decision_ms=END,
                                tick_size=1, measure=measure).current


@pytest.mark.parametrize("prices, quantities, expected", [
    ([1, 2, 3, 4], [3, 4, 3, 1], (1, 4, 2, 10)),
    ([1, 2, 3, 4], [3, 5, 3, 0.1], (1, 3, 2, 8)),
    ([1, 2, 3, 4], [4, 4, 1, 1], (1, 3, 1, 8)),
    ([1, 2, 3, 4], [1, 4, 3, 2], (2, 4, 2, 7)),
    ([1, 1e7, 1e7 + 2, 1e7 + 2], [3, 5, 1, 2], (1, 1e7 + 1, 1e7, 8)),
    ([1, 1e7, 1e7 + 1, 1e7 + 1], [3, 5, 1, 2], (1e7, 1e7 + 2, 1e7, 8)),
])
def test_adjacent_expansion_ties_70_percent_and_sparse_grid(prices, quantities, expected):
    rows, coverage = trades(prices, quantities)
    result = real(rows, coverage)
    assert result.source == "TRADE_VP"
    assert (result.val, result.vah, result.poc, result.covered) == expected
    assert result == real(rows[::-1] + [rows[0]], coverage[::-1])


def test_trade_quote_control_distinct_timestamps_duplicates_and_attestation():
    rows, coverage = trades([1, 2, 3, 4], [4, 3, 1, 2])
    assert real(rows, coverage).poc == 1
    assert real(rows, coverage, "quote").poc == 4
    assert real(rows, coverage, "quote").total == 21
    assert real(rows, coverage[:-1]).reason == "MISSING_COVERAGE"
    assert real(rows[:-1], coverage).reason == "INCOMPLETE_BUCKET"
    assert real(rows, coverage + [coverage[-1]]).reason == "INVALID_COVERAGE"
    bad = replace(rows[0], tick=replace(rows[0].tick, price=1e6))
    assert real(rows + [bad], coverage).reason == "CONFLICTING_TRADE"
    assert real(rows + [replace(bad, available_at_ms=END + 1)], coverage) == real(rows, coverage)
    assert real([replace(rows[0], available_at_ms=END + 1), *rows[1:]], coverage).status == "BLOCKED"
    assert real([replace(rows[0], available_at_ms=T), *rows[1:]], coverage).reason == "INVALID_TRADE"
