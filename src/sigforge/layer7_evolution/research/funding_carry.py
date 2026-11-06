"""S3 funding carry (资金费率套息; staged-capital ladder, CHG-2026-11-034). Research evidence only.

Crowded longs pay funding: each Monday the book is short the 30% of contracts with the highest 7-day funding
(``research_panels`` ``funding_7d``: the settlements of the 7 days before the rebalance, each day settled) and
long the 30% with the lowest, risk-balanced legs (inverse 28-day volatility, ``measure.risk_balanced_leg_weights``)
at a gross exposure of 1. The weekly return is the price change from the Sunday close before the rebalance to the
next Sunday close, plus the funding the book receives (a short receives positive funding) minus a per-side cost on
the weight change. Fewer than ``MIN_SYMBOLS`` eligible contracts hold nothing.

``bootstrap_p_positive``: the share of moving-block bootstrap means at or below zero (seeded).
"""
from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from typing import Any

import numpy as np

from sigforge.layer2_factor.research_panels import derivative_factors
from sigforge.layer7_evolution.alpha.measure import risk_balanced_leg_weights
from sigforge.layer7_evolution.research.trend_following import (
    _day,
    _exit_close,
    _funding_sum,
    _mondays,
    _ms,
    realized_vol,
)

QUANTILE = 0.3
MIN_SYMBOLS = 5


def target_weights(members: Iterable[str], funding: Mapping[str, Sequence[tuple[int, float]]],
                   closes_by_symbol: Mapping[str, Mapping[str, float]], day: date, *,
                   excluded: Iterable[str] = (), factor: str = "funding_7d",
                   metrics: Mapping[str, Mapping[str, tuple]] | None = None) -> dict[str, float]:
    """Short the highest 30% of ``factor`` (a ``research_panels`` derivative factor), long the lowest 30%."""
    skip = set(excluded)
    source = funding if factor == "funding_7d" else (metrics or {})
    eligible = [s for s in members if s not in skip and s in closes_by_symbol and s in source]
    panel = derivative_factors({day.strftime("%Y-%m"): eligible}, funding, metrics or {}, days=[day])[factor]
    values = next(iter(panel.values()), {})
    vols = {s: realized_vol(closes_by_symbol[s], day) for s in values}
    keep = {s: v for s, v in values.items() if vols.get(s)}
    if len(keep) < MIN_SYMBOLS:
        return {}
    top, bottom = risk_balanced_leg_weights(keep, {s: vols[s] for s in keep}, QUANTILE)
    weights = {s: 0.5 * w for s, w in bottom.items()}
    for s, w in top.items():
        weights[s] = weights.get(s, 0.0) - 0.5 * w
    return weights


def weekly_periods(members_by_month: Mapping[str, Sequence[str]], closes_by_symbol: Mapping[str, Mapping[str, float]],
                   funding: Mapping[str, Sequence[tuple[int, float]]], *, start: date, end: date,
                   cost_bps_per_side: float, excluded: Iterable[str] = (), factor: str = "funding_7d",
                   metrics: Mapping[str, Mapping[str, tuple]] | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    prev: dict[str, float] = {}
    skip = set(excluded)
    for day in _mondays(start, end):
        w = target_weights(members_by_month.get(day.strftime("%Y-%m")) or [], funding, closes_by_symbol, day,
                           excluded=skip, factor=factor, metrics=metrics)
        out.append(book_period(w, prev, closes_by_symbol, funding, day, cost_bps_per_side=cost_bps_per_side))
        prev = out[-1]["weights"]
    return out


def book_period(weights: Mapping[str, float], prev: Mapping[str, float],
                closes_by_symbol: Mapping[str, Mapping[str, float]], funding: Mapping[str, Sequence[tuple[int, float]]],
                day: date, *, cost_bps_per_side: float) -> dict[str, Any]:
    """One week of a weekly book (also used by ``ml_factor``): the price change from the Sunday close before
    ``day`` to the next Sunday close (a symbol without its entry or exit close is dropped), the funding the book
    receives and the per-side cost on the weight change from ``prev``."""
    w = dict(weights)
    entry_day = _day(day - timedelta(days=1))
    gross = 0.0
    for sym, wt in list(w.items()):
        entry, exit_ = closes_by_symbol[sym].get(entry_day), _exit_close(closes_by_symbol[sym], day)
        if not entry or exit_ is None:
            del w[sym]
            continue
        gross += wt * (exit_ / entry - 1)
    lo, hi = _ms(day), _ms(day + timedelta(days=7))
    fund = -sum(wt * _funding_sum(funding.get(sym, ()), lo, hi) for sym, wt in w.items())
    turnover = sum(abs(w.get(s, 0.0) - prev.get(s, 0.0)) for s in set(w) | set(prev))
    cost = turnover * cost_bps_per_side / 1e4
    return {"day": _day(day), "symbols": len(w), "gross": gross, "funding": fund, "cost": cost,
            "net": gross + fund - cost, "net_2x_cost": gross + fund - 2 * cost, "turnover": turnover,
            "net_exposure": sum(w.values()), "weights": w}


def bootstrap_p_positive(series: Sequence[float], *, block: int, n_boot: int, seed: int) -> float:
    """Share of moving-block bootstrap means <= 0 (a one-sided p-value for a positive mean)."""
    x = np.asarray(series, dtype=float)
    n = len(x)
    if n < 2 * block:
        return 1.0
    rng = np.random.default_rng(seed)
    starts = np.arange(n - block + 1)
    k = int(np.ceil(n / block))
    means = np.empty(n_boot)
    for b in range(n_boot):
        picks = rng.choice(starts, size=k)
        sample = np.concatenate([x[s:s + block] for s in picks])[:n]
        means[b] = sample.mean()
    return float(np.mean(means <= 0))


def summarize(periods: Sequence[Mapping[str, Any]], *, block: int = 4, n_boot: int = 2000, seed: int = 0) -> dict:
    nets = [float(p["net"]) for p in periods]
    stressed = [float(p["net_2x_cost"]) for p in periods]
    if len(nets) < 2:
        return {"weeks": len(nets)}
    mean, std = statistics.fmean(nets), statistics.stdev(nets)
    return {"weeks": len(nets), "mean_weekly": mean, "std_weekly": std,
            "sharpe_annualized": mean / std * 52 ** 0.5 if std > 0 else None,
            "mean_weekly_2x_cost": statistics.fmean(stressed),
            "p_positive": bootstrap_p_positive(nets, block=block, n_boot=n_boot, seed=seed),
            "p_positive_2x_cost": bootstrap_p_positive(stressed, block=block, n_boot=n_boot, seed=seed),
            "mean_funding": statistics.fmean(float(p["funding"]) for p in periods),
            "mean_gross": statistics.fmean(float(p["gross"]) for p in periods),
            "mean_turnover": statistics.fmean(float(p["turnover"]) for p in periods),
            "mean_symbols": statistics.fmean(float(p["symbols"]) for p in periods)}
