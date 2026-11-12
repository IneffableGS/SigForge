"""Operator set v2 of the factor expression language (owner decision HG-RESEARCH-AUTHORING-1111; research only).

Everything of ``v1`` (the same fields, the same functions, the same implementations) plus:

- **fields** from the daily bar files' other columns (``perp_daily_ohlc.db``, written by
  ``scripts/research/download_daily_ohlc.py``; data family ``price``): ``open``, ``high``, ``low``, ``volume``
  (base asset) and ``vwap`` (quote volume / volume). The taker-buy columns of that store are **not** fields: order
  flow from the bar files has never been used by research and stays untouched until a preregistered plan uses it.
- **functions of two or three series**: ``ts_corr``, ``ts_cov``, ``ts_beta``, ``ts_resid_std``, the comparisons
  ``lt`` / ``le`` / ``gt`` / ``ge`` / ``eq`` (1 or 0), ``where``, ``emin`` / ``emax``, ``power`` / ``signed_power``;
- **window functions**: ``ts_skew``, ``ts_argmax`` / ``ts_argmin``, ``ts_product``, ``ts_decay_linear``; the
  regression of a window's values on their day positions (``ts_slope``, ``ts_rsquare``, ``ts_resid``: today's
  value minus the fitted one) and ``ts_quantile(x, q, n)``, the window's ``q`` quantile (linear interpolation);
- **cross-sectional functions**: ``cs_mean`` (the day's universe mean, on every member), ``cs_demean``,
  ``cs_scale``.

As in ``v1``: every function takes ``days x symbols`` matrices (NaN = missing) and returns one, row ``D`` reads
rows ``D`` and earlier only, window statistics come from each window's own values, and missing never becomes
zero. A two-series window uses the days on which both series have a value.

Do not edit this module once a library entry uses it: add ``v3.py`` instead. It imports ``v1``, so a forward unit
of a ``v2`` expression locks both (``DEPENDS_ON``).
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from contextlib import closing
from datetime import date
from pathlib import Path

import numpy as np

from sigforge.layer2_factor.expression import KIND_CROSS_SECTION, KIND_ELEMENTWISE, KIND_WINDOW, Field, Function
from sigforge.layer2_factor.expression_sets import v1
from sigforge.layer2_factor.expression_sets.v1 import _MEDIAN_CHUNK_VALUES, _enough, _in_universe, _offsets, _padded

VERSION = "v2"
OHLC_DB = "perp_daily_ohlc.db"
DEPENDS_ON = ("src/sigforge/layer2_factor/expression_sets/v1.py",)

_OHLC_FIELDS: Mapping[str, Field] = {
    "open": Field("price", "daily open of the USDT-M perpetual"),
    "high": Field("price", "daily high"),
    "low": Field("price", "daily low"),
    "volume": Field("price", "daily volume in the base asset; a non-positive volume is missing"),
    "vwap": Field("price", "daily volume-weighted average price: quote volume / volume"),
}
FIELDS: Mapping[str, Field] = {**v1.FIELDS, **_OHLC_FIELDS}


# --- two or three series, elementwise ------------------------------------------------------------------------------

def _both(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.isfinite(a) & np.isfinite(b)


def _compare(op):
    def impl(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return np.where(_both(a, b), op(a, b).astype(float), np.nan)
    return impl


def _where(condition: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """``a`` where the condition is above zero, ``b`` where it is zero or below; missing where it is missing."""
    return np.where(np.isfinite(condition), np.where(condition > 0, a, b), np.nan)


def _emin(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.where(_both(a, b), np.minimum(a, b), np.nan)


def _emax(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.where(_both(a, b), np.maximum(a, b), np.nan)


def _power(x: np.ndarray, p: np.ndarray) -> np.ndarray:
    return np.power(x, p)  # a negative base with a fractional exponent is NaN: missing


def _signed_power(x: np.ndarray, p: np.ndarray) -> np.ndarray:
    return np.sign(x) * np.power(np.abs(x), p)


# --- one series over a window ----------------------------------------------------------------------------------------

def _count_sum(x: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    count, total = np.zeros(x.shape), np.zeros(x.shape)
    for values in _offsets(x, n):
        ok = np.isfinite(values)
        count += ok
        total += np.where(ok, values, 0.0)
    return count, total


def _flat(x: np.ndarray, n: int) -> np.ndarray:
    """True where the window's values are all equal. Asked of the values themselves: a sum of squared deviations
    of equal values is not always exactly zero in floating point, and dividing by what is left is noise."""
    low, high = np.full(x.shape, np.nan), np.full(x.shape, np.nan)
    for values in _offsets(x, n):
        low, high = np.fmin(low, values), np.fmax(high, values)
    return low == high


def _ts_skew(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Sample skewness of the window's values (the adjusted Fisher-Pearson coefficient); needs three values and
    is missing when they are all equal."""
    count, total = _count_sum(x, n)
    mean = total / np.where(count > 0, count, np.nan)
    m2, m3 = np.zeros(x.shape), np.zeros(x.shape)
    for values in _offsets(x, n):
        d = np.where(np.isfinite(values), values - mean, 0.0)
        m2 += d ** 2
        m3 += d ** 3
    variance = m2 / np.where(count > 1, count - 1, np.nan)
    spread = np.sqrt(np.where((variance > 0) & ~_flat(x, n), variance, np.nan))
    out = count / np.where(count > 2, (count - 1) * (count - 2), np.nan) * m3 / spread ** 3
    return _enough(out, count, n, min_obs)


def _arg(x: np.ndarray, n: int, min_obs: int | None, better) -> np.ndarray:
    count = np.zeros(x.shape)
    best, position = np.full(x.shape, np.nan), np.full(x.shape, np.nan)
    for k, values in enumerate(_offsets(x, n)):  # oldest day first
        ok = np.isfinite(values)
        count += ok
        take = ok & (np.isnan(best) | better(values, best))  # strictly better: the earliest extreme is kept
        position = np.where(take, k + 1.0, position)
        best = np.where(take, values, best)
    return _enough(position, count, n, min_obs)


def _ts_argmax(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Where the window's highest value sits: 1 = the oldest day, n = today (the earliest of equal values)."""
    return _arg(x, n, min_obs, np.greater)


def _ts_argmin(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    return _arg(x, n, min_obs, np.less)


def _ts_product(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    count, product = np.zeros(x.shape), np.ones(x.shape)
    for values in _offsets(x, n):
        ok = np.isfinite(values)
        count += ok
        product *= np.where(ok, values, 1.0)
    return _enough(product, count, n, min_obs)


def _ts_decay_linear(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Weighted mean with weights 1 (oldest day) to n (today), over the days that have a value."""
    count, total, weight = np.zeros(x.shape), np.zeros(x.shape), np.zeros(x.shape)
    for k, values in enumerate(_offsets(x, n)):
        ok = np.isfinite(values)
        count += ok
        total += np.where(ok, (k + 1.0) * values, 0.0)
        weight += np.where(ok, k + 1.0, 0.0)
    return _enough(total / np.where(weight > 0, weight, np.nan), count, n, min_obs)


# --- two series over a window ----------------------------------------------------------------------------------------

def _moments(x: np.ndarray, y: np.ndarray, n: int) -> tuple[np.ndarray, ...]:
    """(count, sxx, syy, sxy, x is flat, y is flat) over the window's days on which both series have a value: sums
    of centred products, and whether a series is constant on those days (then its sum of squares is zero by
    definition, whatever floating point left)."""
    count, sum_x, sum_y = np.zeros(x.shape), np.zeros(x.shape), np.zeros(x.shape)
    for a, b in zip(_offsets(x, n), _offsets(y, n)):
        ok = _both(a, b)
        count += ok
        sum_x += np.where(ok, a, 0.0)
        sum_y += np.where(ok, b, 0.0)
    safe = np.where(count > 0, count, np.nan)
    mean_x, mean_y = sum_x / safe, sum_y / safe
    sxx, syy, sxy = np.zeros(x.shape), np.zeros(x.shape), np.zeros(x.shape)
    for a, b in zip(_offsets(x, n), _offsets(y, n)):
        ok = _both(a, b)
        da, db = np.where(ok, a - mean_x, 0.0), np.where(ok, b - mean_y, 0.0)
        sxx += da ** 2
        syy += db ** 2
        sxy += da * db
    paired = _both(x, y)
    flat_x, flat_y = _flat(np.where(paired, x, np.nan), n), _flat(np.where(paired, y, np.nan), n)
    flat = flat_x | flat_y
    return count, np.where(flat_x, 0.0, sxx), np.where(flat_y, 0.0, syy), np.where(flat, 0.0, sxy), flat_x, flat_y


def _ts_cov(x: np.ndarray, y: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    count, _, _, sxy, _, _ = _moments(x, y, n)
    return _enough(sxy / np.where(count > 1, count - 1, np.nan), count, n, min_obs)


def _ts_corr(x: np.ndarray, y: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Pearson correlation of the window's paired values; missing when either series is constant there."""
    count, sxx, syy, sxy, _, _ = _moments(x, y, n)
    scale = np.sqrt(sxx * syy)
    out = np.clip(sxy / np.where(scale > 0, scale, np.nan), -1.0, 1.0)
    return _enough(np.where(count > 1, out, np.nan), count, n, min_obs)


def _ts_beta(y: np.ndarray, x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Slope of ``y`` regressed on ``x`` (with an intercept) over the window's paired values."""
    count, sxx, _, sxy, _, _ = _moments(x, y, n)
    return _enough(np.where(count > 1, sxy / np.where(sxx > 0, sxx, np.nan), np.nan), count, n, min_obs)


def _ts_resid_std(y: np.ndarray, x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Standard deviation of the residuals of ``y`` regressed on ``x`` with an intercept (n - 2 degrees of freedom)."""
    count, sxx, syy, sxy, _, _ = _moments(x, y, n)
    residual = syy - sxy ** 2 / np.where(sxx > 0, sxx, np.nan)
    out = np.sqrt(np.maximum(residual, 0.0) / np.where(count > 2, count - 2, np.nan))
    return _enough(out, count, n, min_obs)


# --- a window against its own day positions ----------------------------------------------------------------------------

def _time_fit(x: np.ndarray, n: int) -> tuple[np.ndarray, ...]:
    """(count, mean position, mean value, stt, syy, sty): centred sums of the window's values against their
    positions 0 (oldest day) .. n - 1 (today), over the days that have a value."""
    count, sum_t, sum_y = np.zeros(x.shape), np.zeros(x.shape), np.zeros(x.shape)
    for k, values in enumerate(_offsets(x, n)):
        ok = np.isfinite(values)
        count += ok
        sum_t += np.where(ok, float(k), 0.0)
        sum_y += np.where(ok, values, 0.0)
    safe = np.where(count > 0, count, np.nan)
    mean_t, mean_y = sum_t / safe, sum_y / safe
    stt, syy, sty = np.zeros(x.shape), np.zeros(x.shape), np.zeros(x.shape)
    for k, values in enumerate(_offsets(x, n)):
        ok = np.isfinite(values)
        dt, dy = np.where(ok, k - mean_t, 0.0), np.where(ok, values - mean_y, 0.0)
        stt += dt ** 2
        syy += dy ** 2
        sty += dt * dy
    flat = _flat(x, n)  # equal values: no slope and no spread, exactly
    return count, mean_t, mean_y, stt, np.where(flat, 0.0, syy), np.where(flat, 0.0, sty)


def _ts_slope(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Slope per day of the window's values regressed (with an intercept) on their day positions."""
    count, _, _, stt, _, sty = _time_fit(x, n)
    return _enough(np.where(count > 1, sty / np.where(stt > 0, stt, np.nan), np.nan), count, n, min_obs)


def _ts_rsquare(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """R-squared of that regression: 1 for a straight line, missing when the values are all equal."""
    count, _, _, stt, syy, sty = _time_fit(x, n)
    scale = stt * syy
    out = np.clip(sty ** 2 / np.where(scale > 0, scale, np.nan), 0.0, 1.0)
    return _enough(np.where(count > 2, out, np.nan), count, n, min_obs)


def _ts_resid(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Today's value minus the regression's fitted value for today; missing when today's value is."""
    count, mean_t, mean_y, stt, _, sty = _time_fit(x, n)
    slope = sty / np.where(stt > 0, stt, np.nan)
    out = x - (mean_y + slope * ((n - 1) - mean_t))
    return _enough(np.where(count > 1, out, np.nan), count, n, min_obs)


def _ts_quantile(x: np.ndarray, q: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """The ``q`` quantile (0 to 1) of the window's values, interpolated linearly between the two nearest ones
    (0.5 is the median); missing where ``q`` is outside 0..1."""
    windows = np.lib.stride_tricks.sliding_window_view(_padded(x, n), n, axis=0)  # days x symbols x n
    out, count = np.full(x.shape, np.nan), np.zeros(x.shape)
    step = max(1, _MEDIAN_CHUNK_VALUES // max(1, x.shape[1] * n))
    for a in range(0, x.shape[0], step):
        ordered = np.sort(windows[a:a + step], axis=-1)  # missing values sort to the end
        c = np.isfinite(ordered).sum(axis=-1)
        level = q[a:a + step]
        position = np.where((level >= 0) & (level <= 1), level, np.nan) * np.maximum(c - 1, 0)
        low = np.floor(np.where(np.isfinite(position), position, 0.0)).astype(int)
        high = np.minimum(low + 1, np.maximum(c - 1, 0))
        below = np.take_along_axis(ordered, low[..., None], axis=-1)[..., 0]
        above = np.take_along_axis(ordered, high[..., None], axis=-1)[..., 0]
        out[a:a + step] = np.where(c > 0, below + (above - below) * (position - low), np.nan)
        count[a:a + step] = c
    return _enough(out, count, n, min_obs)


# --- across symbols ----------------------------------------------------------------------------------------------------

def _cs_mean(x: np.ndarray, *, universe: np.ndarray | None = None) -> np.ndarray:
    """The mean over the day's universe symbols that have a value, given to every universe symbol (the market
    series of a regression); missing on a day with no value."""
    members = np.ones(x.shape, dtype=bool) if universe is None else np.asarray(universe, dtype=bool)
    x = _in_universe(x, universe)
    ok = np.isfinite(x)
    count = ok.sum(axis=1, keepdims=True)
    mean = np.where(ok, x, 0.0).sum(axis=1, keepdims=True) / np.where(count > 0, count, np.nan)
    return np.where(members, np.broadcast_to(mean, x.shape), np.nan)


def _cs_demean(x: np.ndarray, *, universe: np.ndarray | None = None) -> np.ndarray:
    x = _in_universe(x, universe)
    ok = np.isfinite(x)
    count = ok.sum(axis=1, keepdims=True)
    return x - np.where(ok, x, 0.0).sum(axis=1, keepdims=True) / np.where(count > 0, count, np.nan)


def _cs_scale(x: np.ndarray, *, universe: np.ndarray | None = None) -> np.ndarray:
    """x divided by the day's sum of absolute values over the universe (the absolute values then sum to 1)."""
    x = _in_universe(x, universe)
    total = np.where(np.isfinite(x), np.abs(x), 0.0).sum(axis=1, keepdims=True)
    return x / np.where(total > 0, total, np.nan)


FUNCTIONS: Mapping[str, Function] = {
    **v1.FUNCTIONS,
    "lt": Function(KIND_ELEMENTWISE, _compare(np.less), "lt(a, b): 1 where a < b, else 0", series=2),
    "le": Function(KIND_ELEMENTWISE, _compare(np.less_equal), "le(a, b): 1 where a <= b, else 0", series=2),
    "gt": Function(KIND_ELEMENTWISE, _compare(np.greater), "gt(a, b): 1 where a > b, else 0", series=2),
    "ge": Function(KIND_ELEMENTWISE, _compare(np.greater_equal), "ge(a, b): 1 where a >= b, else 0", series=2),
    "eq": Function(KIND_ELEMENTWISE, _compare(np.equal), "eq(a, b): 1 where a equals b, else 0", series=2),
    "where": Function(KIND_ELEMENTWISE, _where, "where(c, a, b): a where c > 0, otherwise b", series=3),
    "emin": Function(KIND_ELEMENTWISE, _emin, "emin(a, b): the smaller of the two values", series=2),
    "emax": Function(KIND_ELEMENTWISE, _emax, "emax(a, b): the larger of the two values", series=2),
    "power": Function(KIND_ELEMENTWISE, _power, "power(x, p): x raised to p; missing where that is not a real number",
                      series=2),
    "signed_power": Function(KIND_ELEMENTWISE, _signed_power, "signed_power(x, p): sign(x) times |x| raised to p", series=2),
    "ts_skew": Function(KIND_WINDOW, _ts_skew, "ts_skew(x, n[, min_obs]): sample skewness over the last n days"),
    "ts_argmax": Function(KIND_WINDOW, _ts_argmax,
                          "ts_argmax(x, n[, min_obs]): position of the highest value in the window, 1 (oldest) to n (today)"),
    "ts_argmin": Function(KIND_WINDOW, _ts_argmin,
                          "ts_argmin(x, n[, min_obs]): position of the lowest value in the window, 1 (oldest) to n (today)"),
    "ts_product": Function(KIND_WINDOW, _ts_product, "ts_product(x, n[, min_obs]): product over the last n days"),
    "ts_decay_linear": Function(KIND_WINDOW, _ts_decay_linear,
                                "ts_decay_linear(x, n[, min_obs]): mean with weights rising linearly to today"),
    "ts_cov": Function(KIND_WINDOW, _ts_cov, "ts_cov(x, y, n[, min_obs]): sample covariance over the last n days", series=2),
    "ts_corr": Function(KIND_WINDOW, _ts_corr, "ts_corr(x, y, n[, min_obs]): correlation over the last n days", series=2),
    "ts_beta": Function(KIND_WINDOW, _ts_beta, "ts_beta(y, x, n[, min_obs]): slope of y regressed on x over the last n days",
                        series=2),
    "ts_resid_std": Function(KIND_WINDOW, _ts_resid_std,
                             "ts_resid_std(y, x, n[, min_obs]): standard deviation of the residuals of y regressed on x",
                             series=2),
    "ts_slope": Function(KIND_WINDOW, _ts_slope,
                         "ts_slope(x, n[, min_obs]): slope per day of the last n values regressed on their day positions"),
    "ts_rsquare": Function(KIND_WINDOW, _ts_rsquare, "ts_rsquare(x, n[, min_obs]): R-squared of that regression"),
    "ts_resid": Function(KIND_WINDOW, _ts_resid,
                         "ts_resid(x, n[, min_obs]): today's value minus that regression's fitted value for today"),
    "ts_quantile": Function(KIND_WINDOW, _ts_quantile,
                            "ts_quantile(x, q, n[, min_obs]): the q quantile (0 to 1) of the last n values", series=2),
    "cs_mean": Function(KIND_CROSS_SECTION, _cs_mean, "cs_mean(x): the day's mean over the universe, on every member"),
    "cs_demean": Function(KIND_CROSS_SECTION, _cs_demean, "cs_demean(x): x minus the day's mean over the universe"),
    "cs_scale": Function(KIND_CROSS_SECTION, _cs_scale, "cs_scale(x): x divided by the day's sum of absolute values"),
}


# --- data --------------------------------------------------------------------------------------------------------------

def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def load_fields(research_dir: Path | str, symbols: Sequence[str], days: Sequence[date], *,
                names: Sequence[str] | None = None) -> dict[str, np.ndarray]:
    """field -> ``days x symbols`` matrix (NaN = missing), read-only. The ``v1`` fields come from ``v1``'s loader;
    the bar columns from ``perp_daily_ohlc.db``, which is opened only when one of them is asked for."""
    wanted = tuple(FIELDS) if names is None else tuple(names)
    unknown = [n for n in wanted if n not in FIELDS]
    if unknown:
        raise KeyError(f"not fields of set {VERSION}: {unknown}")
    out = v1.load_fields(research_dir, symbols, days, names=[n for n in wanted if n in v1.FIELDS])
    bar_names = [n for n in wanted if n in _OHLC_FIELDS]
    if not bar_names:
        return out
    column = {s: i for i, s in enumerate(symbols)}
    row = {d.isoformat(): i for i, d in enumerate(days)}
    out.update({name: np.full((len(days), len(symbols)), np.nan) for name in bar_names})
    with closing(_ro(Path(research_dir) / OHLC_DB)) as conn:
        for sym, day, open_, high, low, volume, quote in conn.execute(
                "SELECT symbol, day, open, high, low, volume, quote_volume FROM daily_ohlc"):
            i, j = row.get(day), column.get(sym)
            if i is None or j is None:
                continue
            for name, value in (("open", open_), ("high", high), ("low", low)):
                if name in out and value is not None:
                    out[name][i, j] = value
            if volume is not None and volume > 0:
                if "volume" in out:
                    out["volume"][i, j] = volume
                if "vwap" in out and quote is not None and quote > 0:
                    out["vwap"][i, j] = quote / volume
    return out
