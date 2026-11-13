"""Bars, indicators and swing points of the intraday study (CHG-2026-11-076): each against a plain reference,
and none reading the future. Synthetic numbers only."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from sigforge.layer7_evolution.research import intraday_structure as ist

RNG = np.random.default_rng(7)
N = 3000
CLOSE = 100 * np.exp(np.cumsum(RNG.normal(0, 0.001, N)))
OPEN = np.r_[CLOSE[:1], CLOSE[:-1]]
HIGH = np.maximum(OPEN, CLOSE) * (1 + np.abs(RNG.normal(0, 0.0005, N)))
LOW = np.minimum(OPEN, CLOSE) * (1 - np.abs(RNG.normal(0, 0.0005, N)))
VOLUME = np.exp(RNG.normal(3, 0.5, N))
START = 1_700_000_040_000  # a minute boundary that is not a five-minute boundary
TS = START + np.arange(N) * ist.MINUTE_MS
M1 = ist.Bars(TS, OPEN, HIGH, LOW, CLOSE, VOLUME, 1)


def test_bars_of_five_minutes_and_of_a_day_are_built_from_the_minutes_in_them():
    five = ist.resample(M1, 5)
    frame = pd.DataFrame({"open": OPEN, "high": HIGH, "low": LOW, "close": CLOSE, "volume": VOLUME},
                         index=pd.to_datetime(TS, unit="ms", utc=True))
    want = frame.resample("5min").agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    assert np.array_equal(five.ts, np.asarray((want.index - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(milliseconds=1)))
    for name in ("open", "high", "low", "close", "volume"):
        assert np.allclose(getattr(five, name), want[name].to_numpy())
    assert five.minutes == 5 and np.array_equal(five.close_ts, five.ts + 300_000)
    assert (five.ts % 300_000 == 0).all() and five.ts[0] < TS[0]  # the first bucket started before the data did
    days = ist.resample(M1, 1440)
    assert (days.ts % ist.DAY_MS == 0).all() and days.high.max() == HIGH.max() and len(days) == 4
    gappy = ist.Bars(*(a[np.r_[0:7, 30:40]] for a in (TS, OPEN, HIGH, LOW, CLOSE, VOLUME)), 1)
    assert len(ist.resample(gappy, 5)) == 6  # three buckets before the gap, none inside it, three after
    assert len(ist.resample(ist.Bars(*(a[:0] for a in (TS, OPEN, HIGH, LOW, CLOSE, VOLUME)), 1), 5)) == 0


def test_the_moving_averages_match_the_usual_definitions():
    series = pd.Series(CLOSE)
    assert np.allclose(ist.ema(CLOSE, 12), series.ewm(span=12, adjust=False).mean().to_numpy())
    want = series.ewm(span=12, adjust=False).mean() - series.ewm(span=26, adjust=False).mean()
    assert np.allclose(ist.macd_line(CLOSE), want.to_numpy())
    assert ist.ema(np.full(50, 3.0), 9) == pytest.approx(np.full(50, 3.0))


def _wilder(values, period):
    """Wilder's smoothing, written out: the mean of the first ``period`` values, then the recursion."""
    out = [None] * len(values)
    for i in range(period - 1, len(values)):
        out[i] = sum(values[:period]) / period if i == period - 1 else (out[i - 1] * (period - 1) + values[i]) / period
    return out


def test_rsi_and_atr_are_wilders():
    change = [CLOSE[i] - CLOSE[i - 1] for i in range(1, 400)]
    gain, loss = _wilder([max(c, 0) for c in change], 14), _wilder([max(-c, 0) for c in change], 14)
    got = ist.rsi(CLOSE[:400], 14)
    assert np.isnan(got[:14]).all() and np.isfinite(got[14:]).all()
    for i in (14, 15, 100, 399):
        assert got[i] == pytest.approx(100 - 100 / (1 + gain[i - 1] / loss[i - 1]))
    assert (ist.rsi(np.arange(1.0, 40.0), 14)[14:] == 100).all()  # only gains
    ranges = [HIGH[0] - LOW[0]] + [max(HIGH[i] - LOW[i], abs(HIGH[i] - CLOSE[i - 1]), abs(LOW[i] - CLOSE[i - 1]))
                                    for i in range(1, 300)]
    want = _wilder(ranges, 14)
    got = ist.atr(HIGH[:300], LOW[:300], CLOSE[:300], 14)
    assert np.isnan(got[:13]).all()
    for i in (13, 14, 150, 299):
        assert got[i] == pytest.approx(want[i])


def test_a_swing_high_stands_above_its_neighbours_and_needs_the_bars_after_it():
    high = np.array([1, 2, 3, 2, 1, 1, 5, 5, 1, 1, 1, 4, 1, 1, 9.0])
    assert ist.swing_highs(high, 2).tolist() == [2, 6, 11]  # of the two equal fives the earlier one; 9 has no bars after
    assert ist.swing_highs(high, 3).tolist() == [6]  # with three bars each side, the 9 stands over bar 11
    assert ist.swing_highs(high[:13], 2).tolist() == [2, 6]  # bar 11 is a swing only once bar 13 exists
    assert ist.swing_highs(np.array([1.0, 2.0]), 2).tolist() == []
    assert ist.swing_highs(np.full(20, 3.0), 2).tolist() == []  # a flat line has no swing


def test_cutting_the_future_off_changes_nothing_in_the_past():
    k, cut = 3, 2000
    five, short = ist.resample(M1, 5), ist.resample(ist.Bars(*(a[:cut] for a in (TS, OPEN, HIGH, LOW, CLOSE, VOLUME)), 1), 5)
    done = len(short) - 1  # the last bucket of the cut data may be incomplete
    for name in ("open", "high", "low", "close", "volume"):
        assert np.array_equal(getattr(five, name)[:done], getattr(short, name)[:done])
    for function in (lambda b: ist.macd_line(b.close), lambda b: ist.rsi(b.close), lambda b: ist.atr(b.high, b.low, b.close)):
        assert np.array_equal(function(five)[:done], function(short)[:done], equal_nan=True)
    full, part = ist.swing_highs(five.high, k), ist.swing_highs(short.high[:done], k)
    assert part.tolist() == [i for i in full.tolist() if i + k < done]  # a swing is known k bars later, never sooner


def test_the_mirror_turns_lows_into_highs():
    mirrored = ist.mirror(M1)
    assert np.array_equal(mirrored.high, -LOW) and np.array_equal(mirrored.low, -HIGH)
    assert np.array_equal(mirrored.close, -CLOSE) and np.array_equal(mirrored.volume, VOLUME)
    assert (mirrored.low <= mirrored.high).all()
    five = ist.resample(M1, 5)
    lows = ist.swing_highs(ist.mirror(five).high, 3)  # the swing lows of the bars
    assert all(five.low[i] < five.low[i - 3:i].min() and five.low[i] <= five.low[i + 1:i + 4].min() for i in lows)
    assert np.allclose(ist.macd_line(mirrored.close), -ist.macd_line(CLOSE))
