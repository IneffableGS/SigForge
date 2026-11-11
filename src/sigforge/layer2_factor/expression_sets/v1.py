"""Operator set v1 of the factor expression language (owner decision HG-FACTOR-PROPOSAL-1111; research only).

Fields are the first scope approved on 2026-11-05 (HG-UNIVERSE-DISCOVERY-1105): daily price and quote volume,
funding, open interest, long / short ratios and taker flow of the research universe's perpetuals. No field is
a new data source.

Every function takes ``days x symbols`` matrices (NaN = missing) and returns one; row ``D`` of the result
reads rows ``D`` and earlier only. Window statistics are computed from each window's own values, never by a
running update, so a result does not depend on where the history starts; a window whose values are all equal
has a standard deviation of exactly zero.

Do not edit this module once a library entry uses it: add ``v2.py`` instead (see the package docstring).
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from sigforge.layer2_factor.expression import (
    KIND_CROSS_SECTION,
    KIND_ELEMENTWISE,
    KIND_LAG,
    KIND_WINDOW,
    Field,
    Function,
)

VERSION = "v1"
PRICE_DB = "perp_daily.db"
DERIVATIVES_DB = "derivatives.db"
_MEDIAN_CHUNK_VALUES = 8_000_000  # window values sorted at a time (64 MB of float64)

FIELDS: Mapping[str, Field] = {
    "close": Field("price", "daily close of the USDT-M perpetual"),
    "quote_volume": Field("price", "daily quote volume in USDT; a non-positive volume is missing"),
    "funding": Field("funding", "sum of the day's funding settlements; a day without a settlement is missing"),
    "oi_value": Field("derivative_metrics", "open interest value in USDT at the day's close"),
    "oi_value_mean": Field("derivative_metrics", "mean open interest value in USDT over the day"),
    "taker_ratio": Field("derivative_metrics", "day mean of the taker buy / sell volume ratio"),
    "long_short": Field("derivative_metrics", "day mean of the account long / short ratio"),
    "toptrader_ls": Field("derivative_metrics", "day mean of the top-trader position long / short ratio"),
}
_METRIC_COLUMNS = {"oi_value": "oi_value_close", "oi_value_mean": "oi_value_mean", "taker_ratio": "taker_ratio_mean",
                   "long_short": "long_short_mean", "toptrader_ls": "toptrader_ls_mean"}


# --- elementwise -------------------------------------------------------------------------------------------

def _log(x: np.ndarray) -> np.ndarray:
    return np.log(np.where(x > 0, x, np.nan))


# --- along time --------------------------------------------------------------------------------------------

def _delay(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape, np.nan)
    out[n:] = x[:-n]
    return out


def _delta(x: np.ndarray, n: int) -> np.ndarray:
    return x - _delay(x, n)


def _padded(x: np.ndarray, n: int) -> np.ndarray:
    return np.concatenate([np.full((n - 1, x.shape[1]), np.nan), x])


def _offsets(x: np.ndarray, n: int):
    """The ``n`` matrices of a window, oldest day first: element ``k`` holds, for row ``D``, row ``D - (n-1-k)``."""
    padded = _padded(x, n)
    days = x.shape[0]
    for k in range(n):
        yield padded[k:k + days]


def _count(x: np.ndarray, n: int) -> np.ndarray:
    count = np.zeros(x.shape)
    for values in _offsets(x, n):
        count += np.isfinite(values)
    return count


def _enough(out: np.ndarray, count: np.ndarray, n: int, min_obs: int | None) -> np.ndarray:
    return np.where(count >= (n if min_obs is None else min_obs), out, np.nan)


def _sum(x: np.ndarray, n: int) -> np.ndarray:
    total = np.zeros(x.shape)
    for values in _offsets(x, n):
        total += np.where(np.isfinite(values), values, 0.0)
    return total


def _ts_sum(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    return _enough(_sum(x, n), _count(x, n), n, min_obs)


def _ts_mean(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    count = _count(x, n)
    return _enough(_sum(x, n) / np.where(count > 0, count, np.nan), count, n, min_obs)


def _extreme(x: np.ndarray, n: int, pick) -> np.ndarray:
    out = np.full(x.shape, np.nan)
    for values in _offsets(x, n):
        out = pick(out, values)  # fmin / fmax ignore a missing side
    return out


def _ts_min(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    return _enough(_extreme(x, n, np.fmin), _count(x, n), n, min_obs)


def _ts_max(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    return _enough(_extreme(x, n, np.fmax), _count(x, n), n, min_obs)


def _ts_std(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Sample standard deviation (n - 1) of the window's values; exactly zero when they are all equal."""
    count = _count(x, n)
    mean = _sum(x, n) / np.where(count > 0, count, np.nan)
    squares = np.zeros(x.shape)
    for values in _offsets(x, n):
        squares += np.where(np.isfinite(values), (values - mean) ** 2, 0.0)
    out = np.sqrt(squares / np.where(count > 1, count - 1, np.nan))
    out = np.where(_extreme(x, n, np.fmax) == _extreme(x, n, np.fmin), 0.0, out)
    return _enough(np.where(count > 1, out, np.nan), count, n, min_obs)


def _ts_median(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    windows = np.lib.stride_tricks.sliding_window_view(_padded(x, n), n, axis=0)  # days x symbols x n
    out = np.full(x.shape, np.nan)
    count = np.zeros(x.shape)
    step = max(1, _MEDIAN_CHUNK_VALUES // max(1, x.shape[1] * n))
    for a in range(0, x.shape[0], step):
        ordered = np.sort(windows[a:a + step], axis=-1)  # missing values sort to the end
        c = np.isfinite(ordered).sum(axis=-1)
        low = np.take_along_axis(ordered, np.maximum(c - 1, 0)[..., None] // 2, axis=-1)[..., 0]
        high = np.take_along_axis(ordered, (c // 2)[..., None].clip(max=n - 1), axis=-1)[..., 0]
        out[a:a + step] = np.where(c > 0, (low + high) / 2, np.nan)
        count[a:a + step] = c
    return _enough(out, count, n, min_obs)


def _ts_rank(x: np.ndarray, n: int, min_obs: int | None = None) -> np.ndarray:
    """Where the current value stands among the window's values: its average rank / the number of values
    (1 = the highest of the window; ties share the mean of their ranks). Missing when the current value is."""
    below, equal = np.zeros(x.shape), np.zeros(x.shape)
    for values in _offsets(x, n):
        below += values < x
        equal += values == x
    count = _count(x, n)
    out = (below + (equal + 1) / 2) / np.where(count > 0, count, np.nan)
    return _enough(np.where(np.isfinite(x), out, np.nan), count, n, min_obs)


# --- across symbols ----------------------------------------------------------------------------------------

def _in_universe(x: np.ndarray, universe: np.ndarray | None) -> np.ndarray:
    return x if universe is None else np.where(universe, x, np.nan)


def _cs_rank(x: np.ndarray, *, universe: np.ndarray | None = None) -> np.ndarray:
    """Average rank among the day's universe symbols with a value, divided by their number (0 < rank <= 1)."""
    x = _in_universe(x, universe)
    out = np.full(x.shape, np.nan)
    for i, row in enumerate(x):
        ok = np.isfinite(row)
        if ok.any():
            _, inverse, counts = np.unique(row[ok], return_inverse=True, return_counts=True)
            last = np.cumsum(counts)  # the highest rank of each group of ties
            out[i, ok] = (last - (counts - 1) / 2)[inverse] / ok.sum()
    return out


def _cs_zscore(x: np.ndarray, *, universe: np.ndarray | None = None) -> np.ndarray:
    """(value - mean) / sample standard deviation over the day's universe symbols; missing when they are all equal."""
    x = _in_universe(x, universe)
    ok = np.isfinite(x)
    count = ok.sum(axis=1, keepdims=True)
    mean = np.where(ok, x, 0.0).sum(axis=1, keepdims=True) / np.where(count > 0, count, np.nan)
    spread = np.sqrt(np.where(ok, (x - mean) ** 2, 0.0).sum(axis=1, keepdims=True) / np.where(count > 1, count - 1, np.nan))
    return (x - mean) / np.where(spread > 0, spread, np.nan)


FUNCTIONS: Mapping[str, Function] = {
    "log": Function(KIND_ELEMENTWISE, _log, "natural logarithm; missing for a non-positive value"),
    "abs": Function(KIND_ELEMENTWISE, np.abs, "absolute value"),
    "sign": Function(KIND_ELEMENTWISE, np.sign, "-1, 0 or 1"),
    "delay": Function(KIND_LAG, _delay, "delay(x, n): the value n days earlier"),
    "delta": Function(KIND_LAG, _delta, "delta(x, n): x - delay(x, n)"),
    "ts_sum": Function(KIND_WINDOW, _ts_sum, "ts_sum(x, n[, min_obs]): sum over the last n days"),
    "ts_mean": Function(KIND_WINDOW, _ts_mean, "ts_mean(x, n[, min_obs]): mean over the last n days"),
    "ts_std": Function(KIND_WINDOW, _ts_std, "ts_std(x, n[, min_obs]): sample standard deviation over the last n days"),
    "ts_median": Function(KIND_WINDOW, _ts_median, "ts_median(x, n[, min_obs]): median over the last n days"),
    "ts_min": Function(KIND_WINDOW, _ts_min, "ts_min(x, n[, min_obs]): lowest value of the last n days"),
    "ts_max": Function(KIND_WINDOW, _ts_max, "ts_max(x, n[, min_obs]): highest value of the last n days"),
    "ts_rank": Function(KIND_WINDOW, _ts_rank,
                        "ts_rank(x, n[, min_obs]): where the current value stands among the last n days, 0 to 1"),
    "cs_rank": Function(KIND_CROSS_SECTION, _cs_rank,
                        "cs_rank(x): rank among the day's universe symbols, 0 to 1, ties share the mean rank"),
    "cs_zscore": Function(KIND_CROSS_SECTION, _cs_zscore, "cs_zscore(x): standard score among the day's universe symbols"),
}


# --- data --------------------------------------------------------------------------------------------------

def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def load_fields(research_dir: Path | str, symbols: Sequence[str], days: Sequence[date], *,
                names: Sequence[str] | None = None) -> dict[str, np.ndarray]:
    """field -> ``days x symbols`` matrix (NaN = missing) from the research universe's daily tables, read-only.

    ``days`` is a run of consecutive calendar days (UTC); ``names`` limits the fields (default: all), so a
    price-only expression never opens the derivatives file.
    """
    wanted = tuple(FIELDS) if names is None else tuple(names)
    unknown = [n for n in wanted if n not in FIELDS]
    if unknown:
        raise KeyError(f"not fields of set {VERSION}: {unknown}")
    root = Path(research_dir)
    column = {s: i for i, s in enumerate(symbols)}
    row = {d.isoformat(): i for i, d in enumerate(days)}
    out = {name: np.full((len(days), len(symbols)), np.nan) for name in wanted}
    if "close" in out or "quote_volume" in out:
        with closing(_ro(root / PRICE_DB)) as conn:
            for sym, day, close, volume in conn.execute("SELECT symbol, day, close, quote_volume FROM daily_bars"):
                i, j = row.get(day), column.get(sym)
                if i is None or j is None:
                    continue
                if "close" in out and close is not None:
                    out["close"][i, j] = close
                if "quote_volume" in out and volume is not None and volume > 0:
                    out["quote_volume"][i, j] = volume
    metric_names = [n for n in wanted if n in _METRIC_COLUMNS]
    if "funding" in out or metric_names:
        with closing(_ro(root / DERIVATIVES_DB)) as conn:
            if "funding" in out:
                matrix = out["funding"]
                for sym, t, rate in conn.execute("SELECT symbol, funding_time, rate FROM funding_rates"):
                    j = column.get(sym)
                    i = row.get(datetime.fromtimestamp(t / 1000, tz=timezone.utc).date().isoformat())
                    if i is None or j is None or rate is None:
                        continue
                    matrix[i, j] = rate if np.isnan(matrix[i, j]) else matrix[i, j] + rate
            if metric_names:
                columns = ", ".join(_METRIC_COLUMNS[n] for n in metric_names)
                for sym, day, *values in conn.execute(f"SELECT symbol, day, {columns} FROM metrics_1d"):  # noqa: S608
                    i, j = row.get(day), column.get(sym)
                    if i is None or j is None:
                        continue
                    for name, value in zip(metric_names, values):
                        if value is not None:
                            out[name][i, j] = value
    return out
