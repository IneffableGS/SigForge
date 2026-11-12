"""A second evaluator of the factor expression trees, for tests only.

It reads the tree ``expression.parse`` returns and computes every function its own way - numpy sliding windows
and scipy ranks instead of the engine's running sums - so a test can ask the two for the same numbers. It follows
the language's rules for missing values (a window needs every day, a division by zero is missing, a comparison
with a missing side is missing); what it checks is the arithmetic of each function and the order of the arguments.
Only the functions the formula feature sets use are here.
"""
from __future__ import annotations

from collections.abc import Mapping

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy import stats


def _windows(x: np.ndarray, n: int) -> np.ndarray:
    """days x symbols x n, the window that ends on each day (NaN-padded before the first day)."""
    padded = np.concatenate([np.full((n - 1, x.shape[1]), np.nan), x])
    return sliding_window_view(padded, n, axis=0)


def _full(w: np.ndarray, *others: np.ndarray) -> np.ndarray:
    ok = np.isfinite(w).all(axis=-1)
    for o in others:
        ok &= np.isfinite(o).all(axis=-1)
    return ok


def _masked(out: np.ndarray, ok: np.ndarray) -> np.ndarray:
    return np.where(ok, out, np.nan)


def _ts_std(x, n):
    w = _windows(x, n)
    out = np.where(np.ptp(w, axis=-1) == 0, 0.0, np.std(w, axis=-1, ddof=1)) if n > 1 else np.full(x.shape, np.nan)
    return _masked(out, _full(w))


def _ts_rank(x, n):
    w = _windows(x, n)
    ok = _full(w)
    return _masked(stats.rankdata(np.where(ok[..., None], w, 0.0), axis=-1)[..., -1] / n, ok)


def _ts_arg(x, n, pick):
    w = _windows(x, n)
    ok = _full(w)
    return _masked(pick(np.where(ok[..., None], w, 0.0), axis=-1) + 1.0, ok)


def _ts_decay(x, n):
    w = _windows(x, n)
    weights = np.arange(1, n + 1, dtype=float)
    return _masked((w * weights).sum(axis=-1) / weights.sum(), _full(w))


def _pair(x, y, n):
    wx, wy = _windows(x, n), _windows(y, n)
    ok = _full(wx, wy)
    dx = wx - wx.mean(axis=-1, keepdims=True)
    dy = wy - wy.mean(axis=-1, keepdims=True)
    return wx, wy, dx, dy, ok


def _ts_cov(x, y, n):
    wx, wy, dx, dy, ok = _pair(x, y, n)
    if n < 2:
        return np.full(x.shape, np.nan)
    flat = (np.ptp(wx, axis=-1) == 0) | (np.ptp(wy, axis=-1) == 0)  # a constant has no covariance: exactly zero
    return _masked(np.where(flat, 0.0, (dx * dy).sum(axis=-1) / (n - 1)), ok)


def _ts_corr(x, y, n):
    wx, wy, dx, dy, ok = _pair(x, y, n)
    flat = (np.ptp(wx, axis=-1) == 0) | (np.ptp(wy, axis=-1) == 0)
    with np.errstate(all="ignore"):
        out = (dx * dy).sum(axis=-1) / np.sqrt((dx ** 2).sum(axis=-1) * (dy ** 2).sum(axis=-1))
    return _masked(np.clip(out, -1.0, 1.0), ok & ~flat)


def _time_fit(x, n):
    w = _windows(x, n)
    t = np.arange(n, dtype=float)
    dt = t - t.mean()
    dy = w - w.mean(axis=-1, keepdims=True)
    slope = (dy * dt).sum(axis=-1) / (dt ** 2).sum()
    return w, dt, dy, slope, _full(w)


def _ts_slope(x, n):
    _, _, _, slope, ok = _time_fit(x, n)
    return _masked(slope, ok)


def _ts_rsquare(x, n):
    w, dt, dy, slope, ok = _time_fit(x, n)
    total = (dy ** 2).sum(axis=-1)
    with np.errstate(all="ignore"):
        out = 1.0 - ((dy - slope[..., None] * dt) ** 2).sum(axis=-1) / total
    return _masked(out, ok & (np.ptp(w, axis=-1) > 0))


def _ts_resid(x, n):
    w, dt, _, slope, ok = _time_fit(x, n)
    return _masked(w[..., -1] - (w.mean(axis=-1) + slope * dt[-1]), ok)


def _ts_quantile(x, q, n):
    w = _windows(x, n)
    ok = _full(w)
    out = np.full(x.shape, np.nan)
    for i, j in zip(*np.nonzero(ok)):
        out[i, j] = np.quantile(w[i, j], q[i, j])
    return out


def _cs_rank(x, universe):
    x = x if universe is None else np.where(universe, x, np.nan)
    out = np.full(x.shape, np.nan)
    for i, row in enumerate(x):
        ok = np.isfinite(row)
        if ok.any():
            out[i, ok] = stats.rankdata(row[ok]) / ok.sum()
    return out


def _cs_scale(x, universe):
    x = x if universe is None else np.where(universe, x, np.nan)
    total = np.nansum(np.abs(x), axis=1, keepdims=True)
    with np.errstate(all="ignore"):
        return x / np.where(total > 0, total, np.nan)


def _delay(x, n):
    out = np.full(x.shape, np.nan)
    out[n:] = x[:-n]
    return out


def _flag(test: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.where(np.isfinite(a) & np.isfinite(b), test.astype(float), np.nan)


def _simple(pick):
    return lambda x, n: _masked(pick(_windows(x, n), axis=-1), _full(_windows(x, n)))


WINDOW = {
    "ts_sum": _simple(np.sum), "ts_mean": _simple(np.mean), "ts_min": _simple(np.min), "ts_max": _simple(np.max),
    "ts_product": _simple(np.prod), "ts_std": _ts_std, "ts_rank": _ts_rank, "ts_decay_linear": _ts_decay,
    "ts_argmax": lambda x, n: _ts_arg(x, n, np.argmax), "ts_argmin": lambda x, n: _ts_arg(x, n, np.argmin),
    "ts_cov": _ts_cov, "ts_corr": _ts_corr, "ts_slope": _ts_slope, "ts_rsquare": _ts_rsquare,
    "ts_resid": _ts_resid, "ts_quantile": _ts_quantile,
}


def evaluate(tree: tuple, data: Mapping[str, np.ndarray], *, universe: np.ndarray | None = None) -> np.ndarray:
    """The tree of a parsed expression over ``data`` (field -> ``days x symbols``), computed independently."""
    shape = next(iter(data.values())).shape

    def matrix(value) -> np.ndarray:
        value = value if isinstance(value, np.ndarray) else np.full(shape, float(value))
        return np.where(np.isfinite(value), value, np.nan)

    def run(node: tuple) -> np.ndarray:
        kind = node[0]
        if kind == "field":
            return matrix(np.asarray(data[node[1]], dtype=float))
        if kind == "const":
            return matrix(node[1])
        if kind == "neg":
            return -run(node[1])
        if kind == "bin":
            a, b = run(node[2]), run(node[3])
            with np.errstate(all="ignore"):
                out = {"+": np.add, "-": np.subtract, "*": np.multiply, "/": np.divide}[node[1]](a, b)
            return matrix(out)
        name, xs, numbers = node[1], [run(s) for s in node[2]], node[3]
        if len(numbers) > 1:
            raise NotImplementedError("min_obs is not part of the reference")
        with np.errstate(all="ignore"):
            if name in WINDOW:
                out = WINDOW[name](*xs, numbers[0])
            elif name == "delay":
                out = _delay(xs[0], numbers[0])
            elif name == "delta":
                out = xs[0] - _delay(xs[0], numbers[0])
            elif name == "log":
                out = np.log(np.where(xs[0] > 0, xs[0], np.nan))
            elif name == "abs":
                out = np.abs(xs[0])
            elif name == "sign":
                out = np.sign(xs[0])
            elif name in ("lt", "le", "gt", "ge", "eq"):
                test = {"lt": np.less, "le": np.less_equal, "gt": np.greater, "ge": np.greater_equal, "eq": np.equal}[name]
                out = _flag(test(xs[0], xs[1]), xs[0], xs[1])
            elif name == "where":
                out = np.where(np.isfinite(xs[0]), np.where(xs[0] > 0, xs[1], xs[2]), np.nan)
            elif name == "emin":
                out = np.minimum(xs[0], xs[1])
            elif name == "emax":
                out = np.maximum(xs[0], xs[1])
            elif name == "power":
                out = np.power(xs[0], xs[1])
            elif name == "signed_power":
                out = np.sign(xs[0]) * np.power(np.abs(xs[0]), xs[1])
            elif name == "cs_rank":
                out = _cs_rank(xs[0], universe)
            elif name == "cs_scale":
                out = _cs_scale(xs[0], universe)
            else:
                raise NotImplementedError(f"{name} is not part of the reference")
        return matrix(out)

    return run(tree)
