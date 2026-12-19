"""Point-in-time tests use deterministic synthetic bars only."""

from dataclasses import replace

import numpy as np
import pytest

from sigforge.indicators.series import DAY_MS, MINUTE_MS, OHLCVSeries
from sigforge.layer7_evolution.research.market_snapshot import (
    ContractState, MarketHistory, Revision, as_of, eligible_universe,
)

T = DAY_MS * 100
H = 60 * MINUTE_MS


def history(count=3 * 1440, minutes=1):
    ts = T + np.arange(count) * minutes * MINUTE_MS
    p = 100 + np.arange(count) / 1000
    v = np.full(count, 10.)
    bars = OHLCVSeries(ts, p, p + 2, p - 1, p + 1, v, minutes,
                       quote_volume=p * v, taker_buy_volume=v * 0.4)
    return MarketHistory(bars, bars.close_ts + 500, "synthetic/1")


def state(symbol, **options):
    return replace(ContractState(symbol, T, T, "TRADING", "listing/1"), **options)


@pytest.mark.parametrize("minutes", [15, 60, 240, 1440])
def test_completed_available_utc_buckets_and_prefix_stability(minutes):
    src = history()
    stop = T + 2 * DAY_MS
    expected = as_of(src, stop + 500, minutes=minutes)
    assert len(expected.bars) == 2880 // minutes
    assert expected.bars.close_ts[-1] == stop
    assert expected.available_at_ms[-1] == stop + 500
    assert len(as_of(src, stop + 499, minutes=minutes).bars) == len(expected.bars) - 1
    assert expected.bars.quote_volume[-1] == pytest.approx(src.bars.quote_volume[2880-minutes:2880].sum())
    prefix = replace(src, bars=src.bars.slice(0, 2880), available_at_ms=src.available_at_ms[:2880])
    assert expected.fingerprint == as_of(prefix, stop + 500, minutes=minutes).fingerprint
    for field in ("close", "low", "volume", "taker_buy_volume"):
        getattr(src.bars, field)[2880:] = np.nan
    assert as_of(src, stop + 500, minutes=minutes).fingerprint == expected.fingerprint
    with pytest.raises(ValueError):
        expected.bars.close[0] = 0


def test_late_observation_bad_price_and_corrections_never_repaint():
    src = history()
    t = T + DAY_MS + 500
    src.available_at_ms[90] = t + 1
    delayed = as_of(src, t, minutes=60)
    assert len(delayed.bars) == 23 and delayed.dropped == 1
    assert len(as_of(src, t + 1, minutes=60).bars) == 24
    src.bars.low[121] = -1
    assert len(as_of(src, t + 2, minutes=60).bars) == 23
    rev = Revision(T + 121 * MINUTE_MS, t + 5, "corrected", 101, 105, 99, 102, 10, 1020, 6)
    corrected = replace(src, revisions=(rev,))
    assert as_of(src, t, minutes=60).fingerprint == as_of(corrected, t, minutes=60).fingerprint
    assert len(as_of(corrected, t + 5, minutes=60).bars) == 24
    assert as_of(corrected, t + 5, minutes=60).bars.high[2] == 105
    with pytest.raises(ValueError, match="AMBIGUOUS"):
        as_of(replace(src, revisions=(rev, rev)), t + 5, minutes=60)


def test_point_in_time_listing_gap_quote_liquidity_reuse_and_halt():
    t = T + 2 * DAY_MS + 500
    symbols = ["XYZ", "HALT", "DELISTED", "LATE", "GAP", "INELIGIBLE", "ANTUSDT", "THIN", "UNKNOWN"]
    states = [state(s) for s in symbols if s != "UNKNOWN"]
    states += [state("HALT", effective_from_ms=T+DAY_MS, status="HALTED"),
               state("DELISTED", effective_from_ms=T+DAY_MS, status="DELISTED"),
               state("LATE", effective_from_ms=T+DAY_MS, available_at_ms=t+1, status="HALTED"),
               state("INELIGIBLE", effective_from_ms=T+DAY_MS, member=False)]
    sources = {s: history(72, 60) for s in symbols}
    sources['THIN'].bars.quote_volume[:] = 1
    sources['GAP'].bars.volume[28] = 0
    snap = eligible_universe(sources, states, t, min_quote_24h=100)
    assert set(snap.eligible) == {"XYZ", "LATE"}
    assert snap.excluded == {"HALT": "HALTED", "DELISTED": "DELISTED", "INELIGIBLE": "NOT_MEMBER",
                             "ANTUSDT": "REUSED_OR_NON_CRYPTO", "THIN": "INSUFFICIENT_LIQUIDITY",
                             "GAP": "MISSING_24H", "UNKNOWN": "NO_VISIBLE_STATE"}
    assert snap.fingerprint == eligible_universe(dict(reversed(list(sources.items()))),
                                                states[::-1], t, min_quote_24h=100).fingerprint
    assert "LATE" not in eligible_universe(sources, states, t+1, min_quote_24h=100).eligible
    assert not eligible_universe({"XYZ": sources["XYZ"]}, [state("XYZ", valid_until_ms=t)],
                                 t, min_quote_24h=1).eligible


def test_invalid_availability_never_becomes_a_real_close():
    src = history()
    with pytest.raises(ValueError, match="AVAILABILITY"):
        as_of(replace(src, available_at_ms=src.bars.ts), T + DAY_MS, minutes=60)
    with pytest.raises(ValueError, match="RESOLUTION"):
        as_of(history(100, 60), T + DAY_MS, minutes=15)
    with pytest.raises(ValueError, match="VERSION"):
        as_of(replace(src, version=""), T + DAY_MS, minutes=15)
    with pytest.raises(ValueError, match="THRESHOLD"):
        eligible_universe({}, [], T, min_quote_24h=float('nan'))
