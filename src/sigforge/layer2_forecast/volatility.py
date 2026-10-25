"""HAR realized-volatility model (OI-11 plan, step 1). Research stage only.

Forecasts the realized volatility of the next ``horizon`` hours from 1h closes,
in the HAR-RV form (Corsi 2009) on log realized variance::

    log RV(t, t+h) = b0 + b1 log RV_day(t) + b2 log RV_week(t) + b3 log RV_month(t)

where RV_day / RV_week / RV_month are the realized variances of the last 24 h,
168 h and 720 h of 1h log returns, each scaled to a 24 h horizon. Only bars
fully closed at ``t`` are used; coefficients are fitted by least squares on
past data only (``walk_forward``). The model forecasts risk, not direction,
and is not wired into sizing until it is qualified.

A log-variance forecast is biased low for the variance itself; ``predict``
applies the residual-variance correction ``exp(s^2 / 2)``.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

DAY_H, WEEK_H, MONTH_H = 24, 168, 720
MIN_TRAIN = 120  # fitted samples before the model forecasts anything


def log_returns(closes: Sequence[float]) -> np.ndarray:
    c = np.asarray(closes, dtype=float)
    return np.diff(np.log(c))


def _rv(r: np.ndarray, end: int, window: int, horizon: int) -> float:
    """Realized variance of r[end-window:end], scaled to ``horizon`` hours."""
    seg = r[end - window:end]
    return float(np.sum(seg ** 2)) * horizon / window


def features_at(r: np.ndarray, t: int, horizon: int = DAY_H) -> np.ndarray | None:
    """[log RV_day, log RV_week, log RV_month] known at return index t (exclusive)."""
    if t < MONTH_H:
        return None
    rvs = [_rv(r, t, w, horizon) for w in (DAY_H, WEEK_H, MONTH_H)]
    if min(rvs) <= 0:
        return None
    return np.log(np.asarray(rvs))


def target_at(r: np.ndarray, t: int, horizon: int = DAY_H) -> float | None:
    """log realized variance of r[t:t+horizon] (the next ``horizon`` hours)."""
    if t + horizon > len(r):
        return None
    rv = float(np.sum(r[t:t + horizon] ** 2))
    return float(np.log(rv)) if rv > 0 else None


@dataclass(frozen=True)
class HarModel:
    coef: np.ndarray  # [b0, b_day, b_week, b_month]
    resid_var: float
    n_train: int

    def predict_log_rv(self, x: np.ndarray) -> float:
        return float(self.coef[0] + x @ self.coef[1:])

    def predict_vol(self, x: np.ndarray) -> float:
        """Forecast realized volatility (sqrt of variance) of the next horizon."""
        return float(np.sqrt(np.exp(self.predict_log_rv(x) + self.resid_var / 2)))


def fit(xs: np.ndarray, ys: np.ndarray) -> HarModel:
    design = np.column_stack([np.ones(len(xs)), xs])
    coef, *_ = np.linalg.lstsq(design, ys, rcond=None)
    resid = ys - design @ coef
    return HarModel(coef=coef, resid_var=float(np.var(resid, ddof=design.shape[1])), n_train=len(ys))


@dataclass(frozen=True)
class WalkForwardPoint:
    t: int
    log_rv_true: float
    har: float
    naive: float  # trailing 24 h log RV (random-walk volatility baseline)
    monthly: float  # trailing 30-day log RV scaled to 24 h (slow baseline)


def walk_forward(closes: Sequence[float], *, horizon: int = DAY_H, refit_every: int = 24 * 30) -> list[WalkForwardPoint]:
    """Non-overlapping ``horizon`` forecasts; the model is refitted every ``refit_every``
    hours on samples whose targets ended before the forecast time (no look-ahead)."""
    r = log_returns(closes)
    samples = []
    for t in range(MONTH_H, len(r) - horizon + 1, horizon):
        x, y = features_at(r, t, horizon), target_at(r, t, horizon)
        if x is not None and y is not None:
            samples.append((t, x, y))
    points: list[WalkForwardPoint] = []
    model: HarModel | None = None
    last_fit = None
    for t, x, y in samples:
        train = [(xx, yy) for tt, xx, yy in samples if tt + horizon <= t]
        if len(train) < MIN_TRAIN:
            continue
        if model is None or last_fit is None or t - last_fit >= refit_every:
            model = fit(np.asarray([a for a, _ in train]), np.asarray([b for _, b in train]))
            last_fit = t
        points.append(WalkForwardPoint(t=t, log_rv_true=y, har=model.predict_log_rv(x), naive=float(x[0]),
                                      monthly=float(x[2])))
    return points


def qlike(log_rv_true: np.ndarray, log_rv_pred: np.ndarray) -> float:
    """Mean QLIKE loss on variances (robust to noise in the RV proxy; lower is better)."""
    ratio = np.exp(log_rv_true - log_rv_pred)
    return float(np.mean(ratio - np.log(ratio) - 1.0))


def diebold_mariano(loss_a: np.ndarray, loss_b: np.ndarray) -> float:
    """DM t-statistic of mean(loss_a - loss_b); negative means a is better."""
    d = np.asarray(loss_a) - np.asarray(loss_b)
    if len(d) < 3 or np.std(d, ddof=1) == 0:
        return float("nan")
    return float(np.mean(d) / (np.std(d, ddof=1) / np.sqrt(len(d))))


def evaluate(points: Sequence[WalkForwardPoint]) -> dict:
    if not points:
        return {"n": 0}
    y = np.asarray([p.log_rv_true for p in points])
    h = np.asarray([p.har for p in points])
    n = np.asarray([p.naive for p in points])
    q_h = np.exp(y - h) - (y - h) - 1.0
    q_n = np.exp(y - n) - (y - n) - 1.0
    m = np.asarray([p.monthly for p in points])
    q_m = np.exp(y - m) - (y - m) - 1.0
    return {
        "n": len(points),
        "qlike_har": float(q_h.mean()), "qlike_naive": float(q_n.mean()),
        "mse_log_har": float(np.mean((y - h) ** 2)), "mse_log_naive": float(np.mean((y - n) ** 2)),
        "dm_qlike_har_vs_naive": diebold_mariano(q_h, q_n),
        "dm_mse_har_vs_naive": diebold_mariano((y - h) ** 2, (y - n) ** 2),
        "qlike_monthly": float(q_m.mean()), "mse_log_monthly": float(np.mean((y - m) ** 2)),
        "dm_qlike_har_vs_monthly": diebold_mariano(q_h, q_m),
        "dm_mse_har_vs_monthly": diebold_mariano((y - h) ** 2, (y - m) ** 2),
    }
