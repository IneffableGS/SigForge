"""Tests for TradingView-aligned technical indicators (`sigforge.indicators`)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from sigforge.indicators import (
    DAY_MS,
    INDICATOR_REGISTRY,
    MINUTE_MS,
    OHLCVSeries,
    align_higher_timeframe,
    atr,
    bb,
    catalog_view,
    cci,
    cmf,
    compute_bundle,
    compute_indicator,
    crossover,
    crossunder,
    dc,
    dema,
    detect_divergences,
    dmi,
    ema,
    fib_retracement,
    get_indicator,
    hma,
    ichimoku,
    infer_session_tags,
    is_in_opening_blackout,
    kc,
    macd,
    mfi,
    mom,
    obv,
    pivothigh,
    pivotlow,
    psar,
    resample_ohlcv,
    roc,
    rma,
    rsi,
    sma,
    stoch,
    stoch_rsi,
    supertrend,
    tema,
    true_range,
    volume_profile,
    vwap,
    vwma,
    willr,
    wma,
)


def _sample_series(n: int = 120, start_ts: int = 1_704_067_200_000, tf_min: int = 1) -> OHLCVSeries:
    rng = np.random.default_rng(42)
    ts = start_ts + np.arange(n, dtype=np.int64) * tf_min * MINUTE_MS
    steps = rng.normal(0.15, 0.8, size=n)
    close = 100.0 + np.cumsum(steps)
    open_ = np.r_[100.0, close[:-1]]
    high = np.maximum(open_, close) + rng.uniform(0.1, 0.6, size=n)
    low = np.minimum(open_, close) - rng.uniform(0.1, 0.6, size=n)
    volume = rng.uniform(50.0, 500.0, size=n)
    return OHLCVSeries(ts=ts, open=open_, high=high, low=low, close=close, volume=volume, timeframe_minutes=tf_min)


def test_sma_ema_rma_wma_tv_seeding():
    vals = np.array([10.0, 12.0, 11.0, 13.0, 15.0, 14.0, 16.0], dtype=np.float64)

    s = sma(vals, 3)
    assert np.all(np.isnan(s[:2]))
    assert s[2] == pytest.approx((10.0 + 12.0 + 11.0) / 3.0)
    assert s[-1] == pytest.approx((15.0 + 14.0 + 16.0) / 3.0)

    e = ema(vals, 3)
    assert np.all(np.isnan(e[:2]))
    seed = (10.0 + 12.0 + 11.0) / 3.0
    alpha = 2.0 / 4.0
    expected_3 = alpha * 13.0 + (1 - alpha) * seed
    expected_4 = alpha * 15.0 + (1 - alpha) * expected_3
    assert e[2] == pytest.approx(seed)
    assert e[3] == pytest.approx(expected_3)
    assert e[4] == pytest.approx(expected_4)

    r = rma(vals, 3)
    r_alpha = 1.0 / 3.0
    assert r[2] == pytest.approx(seed)
    assert r[3] == pytest.approx(r_alpha * 13.0 + (1 - r_alpha) * seed)

    w = wma(vals, 3)
    assert np.all(np.isnan(w[:2]))
    assert w[2] == pytest.approx((1 * 10.0 + 2 * 12.0 + 3 * 11.0) / 6.0)


def test_ma20_ma50_and_advanced_mas():
    series = _sample_series(120)
    ma20 = sma(series.close, 20)
    ma50 = sma(series.close, 50)
    ema20 = ema(series.close, 20)
    ema50 = ema(series.close, 50)
    assert np.all(np.isnan(ma20[:19]))
    assert np.all(np.isnan(ma50[:49]))
    assert np.isfinite(ma20[19])
    assert np.isfinite(ma50[49])
    assert ma50[49] == pytest.approx(np.mean(series.close[:50]))
    assert ema20[19] == pytest.approx(np.mean(series.close[:20]))
    assert ema50[49] == pytest.approx(np.mean(series.close[:50]))

    vw = vwma(series.close, series.volume, 10)
    assert vw[9] == pytest.approx(np.sum(series.close[:10] * series.volume[:10]) / np.sum(series.volume[:10]))

    d = dema(series.close, 10)
    t = tema(series.close, 10)
    h = hma(series.close, 16)
    assert np.isfinite(d[-1])
    assert np.isfinite(t[-1])
    assert np.isfinite(h[-1])


def test_macd_and_rsi_alignment():
    series = _sample_series(100)
    res = macd(series.close, fast=12, slow=26, signal_length=9)
    expected_line = ema(series.close, 12) - ema(series.close, 26)
    expected_sig = ema(expected_line, 9)
    # Slow EMA starts at index 25, then signal requires 9 values starting at 25 => index 33.
    assert np.all(np.isnan(res.macd[:25]))
    assert np.all(np.isnan(res.signal[:33]))
    assert np.isfinite(res.signal[33])
    np.testing.assert_allclose(res.macd[25:], expected_line[25:])
    np.testing.assert_allclose(res.signal[33:], expected_sig[33:])
    np.testing.assert_allclose(res.histogram[33:], (expected_line - expected_sig)[33:])

    # Monotonically rising prices -> RSI = 100
    rising = np.linspace(10.0, 40.0, 30)
    r_up = rsi(rising, 14)
    assert np.all(np.isnan(r_up[:14]))
    assert r_up[-1] == pytest.approx(100.0)

    # Monotonically falling prices -> RSI = 0
    falling = np.linspace(40.0, 10.0, 30)
    r_dn = rsi(falling, 14)
    assert r_dn[-1] == pytest.approx(0.0)


def test_oscillators_volatility_and_trend():
    s = _sample_series(100)
    st = stoch(s.high, s.low, s.close, 14, 1, 3)
    sr = stoch_rsi(s.close)
    c = cci(s.high, s.low, s.close, 20)
    w = willr(s.high, s.low, s.close, 14)
    m = mom(s.close, 10)
    r = roc(s.close, 10)
    mf = mfi(s.high, s.low, s.close, s.volume, 14)
    for arr in (st.k, st.d, sr.k, sr.d, c, w, m, r, mf):
        assert len(arr) == len(s)
        assert np.isfinite(arr[-1])
    assert 0.0 <= float(st.k[-1]) <= 100.0
    assert -100.0 <= float(w[-1]) <= 0.0
    assert 0.0 <= float(mf[-1]) <= 100.0

    # Bollinger Bands use population stdev (ddof=0)
    b = bb(s.close, length=20, mult=2.0)
    w20 = s.close[-20:]
    assert b.basis[-1] == pytest.approx(np.mean(w20))
    assert b.upper[-1] == pytest.approx(np.mean(w20) + 2.0 * np.std(w20, ddof=0))
    assert b.lower[-1] == pytest.approx(np.mean(w20) - 2.0 * np.std(w20, ddof=0))

    tr = true_range(s.high, s.low, s.close, handle_na=True)
    assert tr[0] == pytest.approx(s.high[0] - s.low[0])
    a = atr(s.high, s.low, s.close, 14)
    assert a[13] == pytest.approx(np.mean(tr[:14]))

    kch = kc(s.high, s.low, s.close, 20, 1.5)
    dch = dc(s.high, s.low, 20)
    sup = supertrend(s.high, s.low, s.close, 3.0, 10)
    dm = dmi(s.high, s.low, s.close, 14, 14)
    sar = psar(s.high, s.low)
    ichi = ichimoku(s.high, s.low, 9, 26, 52, 26)
    assert kch.upper[-1] > kch.lower[-1]
    assert dch.upper[-1] == pytest.approx(np.max(s.high[-20:]))
    assert dch.lower[-1] == pytest.approx(np.min(s.low[-20:]))
    assert sup.direction[-1] in (1.0, -1.0)
    assert 0.0 <= dm.adx[-1] <= 100.0
    assert np.isfinite(sar[-1])
    # Causal ichimoku cloud: senkou_a at index t equals senkou_a_raw at t - 26
    assert ichi.senkou_a[-1] == pytest.approx(ichi.senkou_a_raw[-1 - 26])
    assert ichi.senkou_b[-1] == pytest.approx(ichi.senkou_b_raw[-1 - 26])


def test_volume_profile_vwap_cross_pivots_fib_and_divergences():
    s = _sample_series(80)
    ov = obv(s.close, s.volume)
    cm = cmf(s.high, s.low, s.close, s.volume, 20)
    assert len(ov) == len(s) and np.isfinite(cm[-1])

    # VWAP day reset check
    day0 = 1_704_067_200_000
    ts_two_days = np.array([day0, day0 + 60_000, day0 + DAY_MS, day0 + DAY_MS + 60_000], dtype=np.int64)
    p = np.array([10.0, 20.0, 100.0, 200.0])
    v = np.array([1.0, 3.0, 2.0, 2.0])
    vw = vwap(p, p, p, v, ts_two_days, anchor="day")
    assert vw[1] == pytest.approx((10.0 * 1.0 + 20.0 * 3.0) / 4.0)
    assert vw[2] == pytest.approx(100.0)
    assert vw[3] == pytest.approx(150.0)

    vp = volume_profile(s.high, s.low, s.close, s.volume, bins=16)
    assert vp is not None
    assert vp.val <= vp.poc <= vp.vah
    assert len(vp.hvn_levels) >= 1

    a = np.array([1.0, 2.0, 3.0, 1.0])
    b = np.array([2.0, 2.0, 2.0, 2.0])
    assert crossover(a, b).tolist() == [False, False, True, False]
    assert crossunder(a, b).tolist() == [False, False, False, True]

    fib = fib_retracement(100.0, 200.0, (0.236, 0.382, 0.66))
    assert fib[0.236] == pytest.approx(200.0 - 23.6)
    assert fib[0.382] == pytest.approx(200.0 - 38.2)
    assert fib[0.66] == pytest.approx(200.0 - 66.0)

    fib_dn = fib_retracement(200.0, 100.0, (0.236, 0.382, 0.66))
    assert fib_dn[0.236] == pytest.approx(100.0 + 23.6)

    # Construct clear bearish and bullish divergences
    highs = np.array([10, 12, 14, 15, 13, 12, 11, 13, 15, 17, 14, 12, 11], dtype=np.float64)
    lows = highs - 1.5
    ind_bear = np.array([1, 2, 3, 8, 4, 2, 1, 2, 3, 5, 3, 2, 1], dtype=np.float64)
    ph = pivothigh(highs, left=2, right=2)
    assert ph.indices.tolist() == [3, 9]
    assert ph.confirmed_indices.tolist() == [5, 11]
    bear_divs = detect_divergences(highs, lows, ind_bear, side="bearish", left=2, right=2, min_bars_between=3, max_bars_between=20)
    assert len(bear_divs) == 1
    assert bear_divs[0].kind == "regular_bearish"
    assert bear_divs[0].prev_index == 3 and bear_divs[0].curr_index == 9 and bear_divs[0].confirmed_index == 11

    pl = pivotlow(lows, left=2, right=2)
    assert pl.indices.tolist() == [6]

    lows_bull = -highs
    highs_bull = lows_bull + 1.5
    ind_bull = np.array([-1, -2, -3, -8, -4, -2, -1, -2, -3, -5, -3, -2, -1], dtype=np.float64)
    bull_divs = detect_divergences(highs_bull, lows_bull, ind_bull, side="bullish", left=2, right=2, min_bars_between=3, max_bars_between=20)
    assert len(bull_divs) == 1
    assert bull_divs[0].kind == "regular_bullish"


def test_resample_causal_alignment_session_and_truncation_invariance():
    s = _sample_series(180, tf_min=1)
    s5 = resample_ohlcv(s, 5)
    assert len(s5) == 36
    assert s5.high[0] == pytest.approx(np.max(s.high[:5]))
    assert s5.low[0] == pytest.approx(np.min(s.low[:5]))
    assert s5.close[0] == pytest.approx(s.close[4])
    assert s5.volume[0] == pytest.approx(np.sum(s.volume[:5]))

    aligned = align_higher_timeframe(s.close_ts, s5.close_ts, s5.close)
    # First 4 1m bars close before the first 5m bar closes -> must be NaN (strict causality)
    assert np.all(np.isnan(aligned[:4]))
    assert aligned[4] == pytest.approx(s5.close[0])
    assert aligned[5] == pytest.approx(s5.close[0])
    assert aligned[9] == pytest.approx(s5.close[1])

    # Truncation invariance at bar 100
    cut = 100
    s_cut = s.slice(0, cut)
    np.testing.assert_allclose(macd(s_cut.close).macd, macd(s.close).macd[:cut], equal_nan=True)
    np.testing.assert_allclose(rsi(s_cut.close), rsi(s.close)[:cut], equal_nan=True)
    np.testing.assert_allclose(atr(s_cut.high, s_cut.low, s_cut.close), atr(s.high, s.low, s.close)[:cut], equal_nan=True)
    np.testing.assert_allclose(supertrend(s_cut.high, s_cut.low, s_cut.close).supertrend, supertrend(s.high, s.low, s.close).supertrend[:cut], equal_nan=True)
    np.testing.assert_allclose(dmi(s_cut.high, s_cut.low, s_cut.close).adx, dmi(s.high, s.low, s.close).adx[:cut], equal_nan=True)

    # Opening blackout & session tags
    day0 = 1_704_067_200_000  # 00:00 UTC
    # US futures regular session: 14:30 UTC (870m) to 21:00 UTC (1260m)
    t_open = day0 + 870 * MINUTE_MS
    assert is_in_opening_blackout(t_open + 5 * MINUTE_MS, session_open_utc_minutes=870, avoidance_minutes=15)
    assert not is_in_opening_blackout(t_open + 15 * MINUTE_MS, session_open_utc_minutes=870, avoidance_minutes=15)
    tags = infer_session_tags(
        np.array([day0 + 800 * MINUTE_MS, day0 + 900 * MINUTE_MS], dtype=np.int64),
        session_open_utc_minutes=870,
        session_close_utc_minutes=1260,
    )
    assert tags.tolist() == ["premarket", "regular"]


def test_catalog_registry_and_validation():
    assert len(INDICATOR_REGISTRY) >= 28
    cat = catalog_view()
    assert cat["count"] == len(INDICATOR_REGISTRY)
    assert cat["scope"] == "single_asset_time_series"
    assert "layer2_factor" in cat["distinction"]
    ids = {item["id"] for item in cat["indicators"]}
    assert {"sma", "ema", "macd", "rsi", "bb", "atr", "supertrend", "ichimoku", "vwap", "volume_profile", "pivot"} <= ids

    s = _sample_series(100)
    bundle = compute_bundle(
        s,
        [
            {"name": "sma", "params": {"length": 20}, "alias": "ma20"},
            {"name": "sma", "params": {"length": 50}, "alias": "ma50"},
            {"name": "macd", "params": {"fast": 12, "slow": 26, "signal": 9}},
            {"name": "rsi", "params": {"length": 14}},
        ],
    )
    assert len(bundle) == 4
    assert bundle[0]["alias"] == "ma20"
    assert bundle[1]["alias"] == "ma50"
    assert bundle[2]["latest"]["macd"] is not None
    assert math.isfinite(bundle[3]["latest"]["rsi"])

    vp_out = compute_indicator("volume_profile", s, lookback=60, bins=20)
    assert vp_out["poc"][-1] > 0

    with pytest.raises(KeyError):
        get_indicator("does_not_exist")
    with pytest.raises(ValueError):
        compute_indicator("sma", s, length=0)
    with pytest.raises(ValueError):
        compute_indicator("sma", s, unknown_param=1)
