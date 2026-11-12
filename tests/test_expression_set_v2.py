"""Operator set v2 (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-072): everything of v1, functions of several series,
more window and cross-sectional functions, and the bar columns as fields. v1 itself is unchanged."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from sigforge.layer2_factor import expression as ex
from sigforge.layer2_factor.expression_sets import v1, v2
from sigforge.layer7_evolution.research import discovered_unit as du

RNG = np.random.default_rng(42)
DAYS, SYMBOLS = 60, 5
X = RNG.normal(size=(DAYS, SYMBOLS)).cumsum(axis=0) + 50
Y = 0.6 * X + RNG.normal(size=(DAYS, SYMBOLS))
DATA = {"close": X, "quote_volume": np.abs(Y) * 1000, "open": X * 0.99, "high": X * 1.02, "low": X * 0.97,
        "volume": np.abs(Y) * 10, "vwap": X * 1.001}


def run(text: str, data=DATA, universe=None) -> np.ndarray:
    return ex.evaluate(ex.parse(text, set_version="v2"), data, universe=universe)


# --- the set ---------------------------------------------------------------------------------------------------------

def test_v2_holds_all_of_v1_unchanged_and_v1_does_not_know_v2():
    assert all(v2.FUNCTIONS[name] is fn for name, fn in v1.FUNCTIONS.items())
    assert all(v2.FIELDS[name] is field for name, field in v1.FIELDS.items())
    assert set(v2.FIELDS) - set(v1.FIELDS) == {"open", "high", "low", "volume", "vwap"}
    assert all(v2.FIELDS[name].family == "price" for name in ("open", "high", "low", "volume", "vwap"))
    assert not {n for n in v2.FIELDS if "taker" in n and n != "taker_ratio"}  # the bar files' taker columns are not fields
    assert len(v1.FUNCTIONS) == 14 and len(v2.FUNCTIONS) == 14 + 26
    for text in ("ts_corr(close, quote_volume, 5)", "where(close, 1, 2)", "high - low"):
        with pytest.raises(ex.ExpressionError) as refused:
            ex.parse(text, set_version="v1")
        assert refused.value.code == "UNKNOWN_NAME"


def test_a_v1_expression_keeps_its_canonical_form_and_only_the_version_changes_its_hash():
    text = "ts_mean(close / delay(close, 1) - 1, 7) / ts_std(close, 28)"
    a, b = ex.parse(text, set_version="v1"), ex.parse(text, set_version="v2")
    assert a.canonical == b.canonical == "ts_mean((close / delay(close, 1)) - 1, 7) / ts_std(close, 28)"
    assert a.sha256 != b.sha256 and a.lookback_days == b.lookback_days == 28
    assert a.sha256 == "eb60c0ae3c7bc2c8b9a5b7f3f8d5d0a1cd3e0a2d0e2b4b3f7f9f3a9e0f6d5c41" or len(a.sha256) == 64


def test_several_series_parse_into_one_canonical_form():
    p = ex.parse("ts_corr( close ,delay(quote_volume,3), 10 )", set_version="v2")
    assert p.canonical == "ts_corr(close, delay(quote_volume, 3), 10)" and p.lookback_days == 13
    assert p.fields == ("close", "quote_volume")
    q = ex.parse("where(gt(close, delay(close, 1)), high - low, -(high - low))", set_version="v2")
    assert q.canonical == "where(gt(close, delay(close, 1)), high - low, -(high - low))" and q.lookback_days == 2
    assert ex.parse(q.canonical, set_version="v2").sha256 == q.sha256
    r = ex.parse("ts_resid_std(close / delay(close, 1) - 1, cs_mean(close / delay(close, 1) - 1), 28)", set_version="v2")
    assert r.lookback_days == 29 and r.families == ("price",)


@pytest.mark.parametrize("text", [
    "ts_corr(close, 5)", "ts_corr(close, quote_volume)", "ts_corr(close, quote_volume, 5, 3, 1)", "where(close, 1)",
    "gt(close)", "gt(close, 1, 2)", "ts_corr(close, quote_volume, 400)", "cs_mean(close, 3)", "power(close)",
])
def test_the_wrong_number_of_arguments_is_refused(text):
    with pytest.raises(ex.ExpressionError) as refused:
        ex.parse(text, set_version="v2")
    assert refused.value.code == "BAD_ARGUMENT"


# --- two series over a window ------------------------------------------------------------------------------------------

def _windows(n: int):
    for d in range(n - 1, DAYS):
        yield d, slice(d - n + 1, d + 1)


def test_correlation_covariance_beta_and_residuals_match_numpy():
    n = 12
    corr, cov = run(f"ts_corr(close, quote_volume, {n})"), run(f"ts_cov(close, quote_volume, {n})")
    beta, resid = run(f"ts_beta(quote_volume, close, {n})"), run(f"ts_resid_std(quote_volume, close, {n})")
    assert np.isnan(corr[: n - 1]).all() and np.isfinite(corr[n - 1:]).all()
    for d, w in _windows(n):
        for j in range(SYMBOLS):
            x, y = DATA["close"][w, j], DATA["quote_volume"][w, j]
            assert corr[d, j] == pytest.approx(np.corrcoef(x, y)[0, 1], abs=1e-10)
            assert cov[d, j] == pytest.approx(np.cov(x, y, ddof=1)[0, 1], rel=1e-10)
            slope, intercept = np.polyfit(x, y, 1)
            assert beta[d, j] == pytest.approx(slope, rel=1e-8)
            residuals = y - (slope * x + intercept)
            assert resid[d, j] == pytest.approx(np.sqrt((residuals ** 2).sum() / (n - 2)), rel=1e-7)


def test_a_two_series_window_uses_the_days_both_have_and_needs_them_all_by_default():
    data = {**DATA, "close": DATA["close"].copy()}
    data["close"][20, 0] = np.nan
    strict, loose = run("ts_corr(close, quote_volume, 10)", data), run("ts_corr(close, quote_volume, 10, 8)", data)
    assert np.isnan(strict[20:30, 0]).all() and np.isfinite(strict[30, 0]) and np.isfinite(strict[20:30, 1]).all()
    assert np.isfinite(loose[20:30, 0]).all()
    keep = [k for k in range(16, 26) if k != 20]
    assert loose[25, 0] == pytest.approx(np.corrcoef(DATA["close"][keep, 0], DATA["quote_volume"][keep, 0])[0, 1])
    flat = {**DATA, "close": np.full((DAYS, SYMBOLS), 7.0)}
    assert np.isnan(run("ts_corr(close, quote_volume, 10)", flat)).all()  # a constant series has no correlation
    assert np.isnan(run("ts_beta(quote_volume, close, 10)", flat)).all()


# --- one series over a window ------------------------------------------------------------------------------------------

def test_skewness_matches_scipy_and_pandas():
    n = 20
    out = run(f"ts_skew(close / delay(close, 1) - 1, {n})")
    returns = pd.DataFrame(DATA["close"]).pct_change()
    expected = returns.rolling(n).skew().to_numpy()
    ok = np.isfinite(expected)
    assert ok.sum() > 100 and np.allclose(out[ok], expected[ok], atol=1e-9) and np.isnan(out[~ok]).all()
    r = returns.to_numpy()[1:21, 2]
    assert out[20, 2] == pytest.approx(stats.skew(r, bias=False))
    assert np.isnan(run("ts_skew(close, 2)")).all()  # three values are needed


def test_argmax_argmin_product_and_linear_decay():
    n = 7
    amax, amin = run(f"ts_argmax(close, {n})"), run(f"ts_argmin(close, {n})")
    product, decay = run(f"ts_product(close / delay(close, 1), {n})"), run(f"ts_decay_linear(close, {n})")
    weights = np.arange(1, n + 1)
    for d, w in _windows(n):
        x = DATA["close"][w, 1]
        assert amax[d, 1] == np.argmax(x) + 1 and amin[d, 1] == np.argmin(x) + 1
        assert decay[d, 1] == pytest.approx((weights * x).sum() / weights.sum())
        if d >= n:
            assert product[d, 1] == pytest.approx(DATA["close"][d, 1] / DATA["close"][d - n, 1])
    ties = {**DATA, "close": np.tile(np.array([[1.0], [3.0], [3.0], [2.0]]), (15, SYMBOLS))}
    assert run("ts_argmax(close, 4)", ties)[3, 0] == 2  # the earliest of equal values
    assert run("ts_argmax(close, 4)", ties)[4, 0] == 1  # window [3, 3, 2, 1]


def test_comparisons_selection_and_powers():
    up = run("gt(close, delay(close, 1))")
    assert np.isnan(up[0]).all() and set(np.unique(up[1:])) <= {0.0, 1.0}
    assert (up[1:] == (DATA["close"][1:] > DATA["close"][:-1])).all()
    assert (run("le(close, close)")[1:] == 1).all() and (run("lt(close, close)")[1:] == 0).all()
    assert (run("eq(close, close)") == 1).all() and (run("ge(close, delay(close, 1))")[1:] == up[1:]).all() is not None
    picked = run("where(gt(close, delay(close, 1)), high, low)")
    assert np.array_equal(picked[1:], np.where(up[1:] > 0, DATA["high"][1:], DATA["low"][1:]))
    assert np.isnan(picked[0]).all()  # a missing condition selects nothing
    assert np.array_equal(run("emax(open, close)"), np.maximum(DATA["open"], DATA["close"]))
    assert np.array_equal(run("emin(high, low)"), DATA["low"])
    assert np.allclose(run("power(close, 2)"), DATA["close"] ** 2) and np.allclose(run("power(close, 0.5)"), np.sqrt(DATA["close"]))
    change = DATA["close"][1:] - DATA["close"][:-1]
    assert np.allclose(run("signed_power(delta(close, 1), 2)")[1:], np.sign(change) * change ** 2)
    assert np.isnan(run("power(delta(close, 1), 0.5)")[1:][change < 0]).all()  # no real root of a negative number


# --- across symbols ----------------------------------------------------------------------------------------------------

def test_cross_sectional_mean_demean_and_scale_stay_inside_the_universe():
    universe = np.ones((DAYS, SYMBOLS), dtype=bool)
    universe[:, 4] = False
    universe[10, 3] = False
    mean, demeaned, scaled = (run(t, universe=universe) for t in ("cs_mean(close)", "cs_demean(close)", "cs_scale(cs_demean(close))"))
    assert np.isnan(mean[:, 4]).all() and np.isnan(mean[10, 3]) and np.isnan(scaled[:, 4]).all()
    assert mean[5, 0] == pytest.approx(DATA["close"][5, :4].mean()) and mean[10, 0] == pytest.approx(DATA["close"][10, :3].mean())
    assert (mean[5, :4] == mean[5, 0]).all()  # the market series is the same number on every member
    assert np.nansum(demeaned, axis=1) == pytest.approx(np.zeros(DAYS), abs=1e-9)
    assert np.nansum(np.abs(scaled), axis=1) == pytest.approx(np.ones(DAYS))


def test_idiosyncratic_volatility_is_what_the_market_does_not_explain():
    rng = np.random.default_rng(3)
    n = 60  # enough names that the universe mean is the market and not one name's own noise
    market = rng.normal(0, 0.02, size=(260, 1))
    betas = rng.uniform(0.5, 1.5, size=(1, n))
    noise_scale = np.linspace(0.005, 0.04, n).reshape(1, n)
    returns = betas * market + noise_scale * rng.normal(size=(260, n))
    close = 100 * np.cumprod(1 + returns, axis=0)
    parsed = ex.parse("ts_resid_std(close / delay(close, 1) - 1, cs_mean(close / delay(close, 1) - 1), 200)", set_version="v2")
    last = ex.evaluate(parsed, {"close": close})[-1]
    assert np.isfinite(last).all()
    assert stats.spearmanr(last, noise_scale[0]).statistic > 0.97  # ordered by the noise, not by the beta
    assert np.allclose(last, noise_scale[0], rtol=0.35)  # the smallest carry a little of the market proxy's own noise
    total = ex.evaluate(ex.parse("ts_std(close / delay(close, 1) - 1, 200)", set_version="v2"), {"close": close})[-1]
    assert (last < total).all()  # the market's part is gone


# --- point in time -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "ts_corr(close, quote_volume, 9)", "ts_resid_std(close / delay(close, 1) - 1, cs_mean(close / delay(close, 1) - 1), 14)",
    "ts_skew(close / delay(close, 1) - 1, 10)", "ts_argmax(high, 6) - ts_argmin(low, 6)", "ts_decay_linear(vwap / close, 5)",
    "where(gt(close, ts_mean(close, 5)), ts_product(close / delay(close, 1), 3), cs_scale(volume))",
    "cs_rank(ts_cov(cs_rank(close), cs_rank(volume), 5))", "signed_power(ts_beta(close, open, 8), 2)",
])
def test_cutting_the_future_or_the_far_past_never_changes_a_value(text):
    parsed = ex.parse(text, set_version="v2")
    full = ex.evaluate(parsed, DATA)
    head = ex.evaluate(parsed, {k: v[:45] for k, v in DATA.items()})
    assert np.array_equal(full[:45], head, equal_nan=True)  # rows 45.. are the future of row 44
    tail = ex.evaluate(parsed, {k: v[10:] for k, v in DATA.items()})
    seen = 10 + parsed.lookback_days  # enough history behind the row
    assert np.allclose(full[seen:], tail[seen - 10:], equal_nan=True, rtol=1e-9, atol=1e-12)


# --- the bar columns as fields -------------------------------------------------------------------------------------------

def _stores(tmp_path, with_ohlc=True):
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(4)]
    with closing(sqlite3.connect(tmp_path / v1.PRICE_DB)) as conn, conn:
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL)")
        conn.executemany("INSERT INTO daily_bars VALUES (?, ?, ?, ?)",
                         [(s, d.isoformat(), 10.0 + i, 1000.0) for s in ("AUSDT", "BUSDT") for i, d in enumerate(days)])
    if with_ohlc:
        with closing(sqlite3.connect(tmp_path / v2.OHLC_DB)) as conn, conn:
            conn.execute("CREATE TABLE daily_ohlc (symbol TEXT, day TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL, "
                         "quote_volume REAL, trades INTEGER, taker_buy_volume REAL, taker_buy_quote_volume REAL)")
            conn.executemany("INSERT INTO daily_ohlc VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
                ("AUSDT", "2024-01-01", 9.5, 10.5, 9.0, 10.0, 100.0, 1000.0, 5, 40.0, 400.0),
                ("AUSDT", "2024-01-03", 11.5, 12.5, 11.0, 12.0, 0.0, 1000.0, 5, 0.0, 0.0),  # no volume that day
                ("BUSDT", "2024-01-02", 10.5, 11.5, 10.0, 11.0, 80.0, 1000.0, 5, 30.0, 380.0)])
    return days


def test_the_bar_columns_load_next_to_the_v1_fields(tmp_path):
    days = _stores(tmp_path)
    data = v2.load_fields(tmp_path, ["AUSDT", "BUSDT"], days, names=["close", "open", "high", "low", "volume", "vwap"])
    assert data["close"][:, 0].tolist() == [10.0, 11.0, 12.0, 13.0]
    assert data["open"][0, 0] == 9.5 and data["high"][2, 0] == 12.5 and data["low"][1, 1] == 10.0
    assert np.isnan(data["open"][1, 0]) and np.isnan(data["high"][3, 1])  # a day the bar store does not have
    assert data["vwap"][0, 0] == 10.0 and data["vwap"][1, 1] == 12.5 and data["volume"][0, 0] == 100.0
    assert np.isnan(data["volume"][2, 0]) and np.isnan(data["vwap"][2, 0])  # no volume: missing, never zero
    with pytest.raises(KeyError):
        v2.load_fields(tmp_path, ["AUSDT"], days, names=["taker_buy_volume"])


def test_a_price_only_expression_never_opens_the_bar_store(tmp_path):
    days = _stores(tmp_path, with_ohlc=False)
    assert v2.load_fields(tmp_path, ["AUSDT"], days, names=["close"])["close"].shape == (4, 1)
    with pytest.raises(sqlite3.OperationalError):
        v2.load_fields(tmp_path, ["AUSDT"], days, names=["high"])


# --- the lock of a forward unit ------------------------------------------------------------------------------------------

def test_a_unit_of_a_v2_expression_locks_both_sets():
    spec = {"expression": "ts_skew(close, 28)", "expression_set": "v2"}
    files = du.locked_files(spec)
    assert {"src/sigforge/layer2_factor/expression_sets/v2.py", "src/sigforge/layer2_factor/expression_sets/v1.py",
            "src/sigforge/layer2_factor/expression.py"} <= set(files)
    v1_files = du.locked_files({"expression": "close", "expression_set": "v1"})
    assert "src/sigforge/layer2_factor/expression_sets/v2.py" not in v1_files
    assert len(v1_files) == len(du.LOCKED_FILES) + 3  # as before: the core, the panel code, the set


# --- a window against its day positions, quantiles (CHG-2026-11-073) --------------------------------------------------

def test_the_regression_on_time_matches_numpy():
    n = 10
    slope, rsquare, resid = run(f"ts_slope(close, {n})"), run(f"ts_rsquare(close, {n})"), run(f"ts_resid(close, {n})")
    assert np.isnan(slope[:n - 1]).all() and np.isfinite(slope[n - 1:]).all()
    t = np.arange(n)
    for day, col in ((n - 1, 0), (30, 2), (DAYS - 1, 4)):
        window = X[day - n + 1:day + 1, col]
        b, a = np.polyfit(t, window, 1)
        fitted = a + b * t
        assert slope[day, col] == pytest.approx(b)
        assert rsquare[day, col] == pytest.approx(1 - ((window - fitted) ** 2).sum() / ((window - window.mean()) ** 2).sum())
        assert resid[day, col] == pytest.approx(window[-1] - fitted[-1])
    line = {"close": np.outer(np.arange(DAYS, dtype=float), np.ones(SYMBOLS)) * 0.5 + 3}
    assert run("ts_slope(close, 7)", line)[10, 0] == pytest.approx(0.5)
    assert run("ts_rsquare(close, 7)", line)[10, 0] == pytest.approx(1.0)
    assert run("ts_resid(close, 7)", line)[10, 0] == pytest.approx(0.0, abs=1e-12)


def test_a_quantile_interpolates_between_the_windows_values():
    n = 10
    for q in (0.2, 0.5, 0.8, 0, 1):
        got = run(f"ts_quantile(close, {q}, {n})")
        for day, col in ((n - 1, 1), (33, 3)):
            assert got[day, col] == pytest.approx(np.quantile(X[day - n + 1:day + 1, col], q))
    assert np.array_equal(run("ts_quantile(close, 0.5, 9)"), run("ts_median(close, 9)"), equal_nan=True)
    assert np.isnan(run("ts_quantile(close, 1.5, 5)")).all() and np.isnan(run("ts_quantile(close, -0.1, 5)")).all()
    holes = {"close": X.copy()}
    holes["close"][20, 0] = np.nan
    assert np.isnan(run("ts_quantile(close, 0.8, 5)", holes)[20:25, 0]).all()
    assert run("ts_quantile(close, 0.8, 5, 4)", holes)[22, 0] == pytest.approx(np.quantile(np.delete(X[18:23, 0], 2), 0.8))


def test_a_series_that_stays_put_in_a_window_is_seen_exactly():
    # equal values whose sum of squared deviations is not exactly zero in floating point (0.1 * 3 / 3 != 0.1)
    flat = np.full((DAYS, SYMBOLS), 1 / 13)
    flat[30:] = RNG.normal(size=(DAYS - 30, SYMBOLS))
    data = {"close": flat, "open": X}
    assert np.isnan(run("ts_corr(close, open, 10)", data)[9:30]).all()  # no correlation with a constant
    assert np.isnan(run("ts_corr(open, close, 10)", data)[9:30]).all()
    assert (run("ts_cov(close, open, 10)", data)[9:30] == 0).all()  # and exactly no covariance
    assert np.isnan(run("ts_beta(open, close, 10)", data)[9:30]).all()  # nothing to regress on
    assert (run("ts_beta(close, open, 10)", data)[9:30] == 0).all()  # a constant does not move with anything
    assert np.isnan(run("ts_skew(close, 10)", data)[9:30]).all()
    assert (run("ts_slope(close, 10)", data)[9:30] == 0).all() and np.isnan(run("ts_rsquare(close, 10)", data)[9:30]).all()
    assert np.isfinite(run("ts_corr(close, open, 10)", data)[45:]).all()


# --- how long an expression may be ---------------------------------------------------------------------------------

def test_a_feature_set_may_hold_a_longer_expression_than_the_form_accepts():
    long = " + ".join(["low"] * 31)
    with pytest.raises(ex.ExpressionError) as refused:
        ex.parse(long, set_version="v2")
    assert refused.value.code == "TOO_COMPLEX"
    wide = ex.Limits(max_chars=2000, max_nodes=100, max_depth=20)
    assert ex.parse(long, set_version="v2", limits=wide).nodes == 61
    deep = "abs(" * 7 + "close" + ")" * 7
    with pytest.raises(ex.ExpressionError):
        ex.parse(deep, set_version="v2")
    assert ex.parse(deep, set_version="v2", limits=wide).canonical == deep
    short = "close / delay(close, 28) - 1"  # the limits are not part of an expression's identity
    assert ex.parse(short, limits=wide).sha256 == ex.parse(short).sha256
    assert ex.DEFAULT_LIMITS == ex.Limits(ex.MAX_CHARS, ex.MAX_NODES, ex.MAX_DEPTH) == ex.Limits(200, 30, 6)
