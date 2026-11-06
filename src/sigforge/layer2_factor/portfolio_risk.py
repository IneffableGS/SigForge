"""Volatility-targeted sizing of a book (目标波动率配仓; owner 2026-11-06: "可以改为按目标波动率配仓").

Crypto volatility clusters and jumps, so the estimate must react quickly when volatility rises:

- ``ex_ante_annual_vol``: the volatility of a book of signed positions (USDT or weights), the larger of a
  28-day sample covariance estimate and a RiskMetrics EWMA (lambda 0.94, up to 60 days) of daily log
  returns ending at ``day - 1``, annualized with 365 days (crypto trades every day). Taking the larger
  de-risks fast and re-risks slowly;
- ``vol_target_scale``: the factor (at most 1) that brings the book to ``target_annual_vol`` x ``equity``;
  ``None`` when a symbol lacks the 28-day history: no estimate is ever guessed.

Pure functions over daily closes; ``key`` maps a day to the closes' key (ISO day by default).
"""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from datetime import date, timedelta

import numpy as np

WINDOW_DAYS = 28
EWMA_LAMBDA = 0.94
EWMA_MAX_DAYS = 60
DAYS_PER_YEAR = 365


def _iso(d: date) -> str:
    return d.isoformat()


def _returns(closes: Mapping[str, float], day: date, n: int, key: Callable[[date], str]) -> list[float] | None:
    """The ``n`` daily log returns ending at ``day - 1``, oldest first."""
    pts = [closes.get(key(day - timedelta(days=k))) for k in range(n + 1, 0, -1)]
    if any(p is None or p <= 0 for p in pts):
        return None
    return [math.log(pts[i + 1] / pts[i]) for i in range(n)]


def _available(closes: Mapping[str, float], day: date, key: Callable[[date], str]) -> int:
    n = 0
    while n < EWMA_MAX_DAYS:
        a, b = closes.get(key(day - timedelta(days=n + 1))), closes.get(key(day - timedelta(days=n + 2)))
        if not a or not b:
            break
        n += 1
    return n


def _ewma_weights(n: int, lam: float = EWMA_LAMBDA) -> np.ndarray:
    w = lam ** np.arange(n - 1, -1, -1, dtype=float)  # the newest return weighs most
    return w / w.sum()


def ewma_annual_vol(returns, lam: float = EWMA_LAMBDA) -> float:
    r = np.asarray(returns, dtype=float)
    return float(math.sqrt(float(np.sum(_ewma_weights(len(r), lam) * r * r)) * DAYS_PER_YEAR))


def ex_ante_annual_vol(positions: Mapping[str, float], closes_by_symbol: Mapping[str, Mapping[str, float]],
                       day: date, *, key: Callable[[date], str] = _iso) -> float | None:
    syms = [s for s, v in positions.items() if v]
    if not syms:
        return 0.0
    if any(s not in closes_by_symbol for s in syms):
        return None
    n_ewma = min(_available(closes_by_symbol[s], day, key) for s in syms)
    if n_ewma < WINDOW_DAYS:
        return None
    w = np.array([positions[s] for s in syms], dtype=float)
    sample = np.array([_returns(closes_by_symbol[s], day, WINDOW_DAYS, key) for s in syms], dtype=float)
    cov_sample = np.atleast_2d(np.cov(sample, ddof=1))
    ewma = np.array([_returns(closes_by_symbol[s], day, n_ewma, key) for s in syms], dtype=float)
    weights = _ewma_weights(n_ewma)
    cov_ewma = (ewma * weights) @ ewma.T  # zero-mean RiskMetrics covariance
    var = max(float(w @ cov_sample @ w), float(w @ cov_ewma @ w))
    return math.sqrt(max(var, 0.0) * DAYS_PER_YEAR)


def vol_target_scale(positions: Mapping[str, float], closes_by_symbol: Mapping[str, Mapping[str, float]], day: date,
                     *, equity: float, target_annual_vol: float, risk_multiplier: float = 1.0,
                     key: Callable[[date], str] = _iso) -> float | None:
    """``risk_multiplier`` scales the estimate for the risk a daily covariance misses in crypto (correlations
    that jump in sell-offs, price jumps, daily returns that trend): measured as the realized weekly volatility
    of the book divided by its ex-ante estimate."""
    vol = ex_ante_annual_vol(positions, closes_by_symbol, day, key=key)
    if vol is None:
        return None
    vol *= risk_multiplier
    if vol <= 0:
        return 1.0
    return min(1.0, target_annual_vol * equity / vol)
