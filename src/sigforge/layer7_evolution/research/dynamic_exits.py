"""The dynamic exit of a weekly-book position (动态退出; owner 2026-11-06: "要利用一切手段、技术、算法来制定每个仓位
最合理的盈利条件", CHG-2026-11-043). Research evidence only.

An exit as an optimal-stopping decision: at the close of each day from Monday to Saturday, estimate the return of
holding the position to the Sunday close from what is known at that close, and close it when the estimate does not
pay for closing now and buying back on Monday (the continuation-value rule of least-squares optimal stopping,
estimated on the book's own history instead of fixed take-profit levels).

- ``position_rows``: one row per decision close of one position; every feature is in the position's direction
  (positive = in its favour) and, where it is a move, in units of its weekly volatility: the move since entry,
  the best and the worst excursion so far (the day's highs and lows), the market and BTC since entry, the funding
  received since entry and on the day, the distance from its 7-day mean close, the move of the 6 days before the
  entry, its volatility rank in the book, the day and the weekly volatility; the label ``y`` is the move from that
  close to the Sunday close;
- ``walk_forward``: one model per leg, fitted on the weeks complete ``embargo_weeks`` before each retraining Monday
  (expanding), retrained every ``retrain_every`` weeks, predicting only the weeks from ``first_oos``;
- ``exit_days``: the first close whose estimate is below minus the cost (in the position's sigma units).
"""
from __future__ import annotations

import statistics
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from typing import Any

import numpy as np

FEATURES = ("day", "ret_sigma", "mfe_sigma", "mae_sigma", "vol_rank", "mkt_sigma", "btc_sigma", "fund_since",
            "fund_last", "stretch_7d", "mom_pre_sigma", "sigma_w")


def position_rows(*, week_day: str, sym: str, side: int, entry: float, sigma_w: float,
                  days: Sequence[tuple[float, float, float, float]], vol_rank: float, market: Sequence[float],
                  btc: Sequence[float], funding_by_day: Sequence[float], pre_closes: Sequence[float]) -> list[dict]:
    """``days``: Monday..Sunday OHLC; ``market`` / ``btc``: their return since the entry close at each day's close;
    ``funding_by_day``: the rate settled on each day (a long pays a positive rate); ``pre_closes``: the 7 closes
    ending with the entry close."""
    closes = [float(c) for c in pre_closes] + [d[3] for d in days]
    sunday = days[-1][3]
    rows = []
    best, worst, received = float("-inf"), float("inf"), 0.0
    for t in range(6):
        o, h, lo, c = days[t]
        fav, adv = (h, lo) if side > 0 else (lo, h)
        best = max(best, side * (fav / entry - 1) / sigma_w)
        worst = min(worst, side * (adv / entry - 1) / sigma_w)
        received += -side * float(funding_by_day[t])
        window = closes[t + 1:t + 8]
        rows.append({"week": week_day, "sym": sym, "side": side, "day": t,
                     "ret_sigma": side * (c / entry - 1) / sigma_w, "mfe_sigma": best, "mae_sigma": worst,
                     "vol_rank": float(vol_rank), "mkt_sigma": side * float(market[t]) / sigma_w,
                     "btc_sigma": side * float(btc[t]) / sigma_w, "fund_since": received,
                     "fund_last": -side * float(funding_by_day[t]),
                     "stretch_7d": side * (c / statistics.fmean(window) - 1) / sigma_w,
                     "mom_pre_sigma": side * (entry / float(pre_closes[0]) - 1) / sigma_w, "sigma_w": sigma_w,
                     "y": side * (sunday / c - 1) / sigma_w})
    return rows


def _x(rows: Sequence[Mapping[str, Any]]) -> np.ndarray:
    return np.array([[float(r[f]) for f in FEATURES] for r in rows], dtype=float)


def walk_forward(rows_by_week: Mapping[str, Sequence[Mapping[str, Any]]], *, make_model: Callable[[], Any],
                 first_oos: str, retrain_every: int, embargo_weeks: int) -> dict[tuple[str, str, int], float]:
    """(week, symbol, day) -> the estimated move to Sunday, for the weeks from ``first_oos``."""
    weeks = sorted(rows_by_week)
    preds: dict[tuple[str, str, int], float] = {}
    models: dict[int, Any] = {}
    last = None
    for week in (w for w in weeks if w >= first_oos):
        d = date.fromisoformat(week)
        if last is None or (d - last).days >= 7 * retrain_every:
            cut = (d - timedelta(days=7 * (embargo_weeks + 1))).isoformat()
            train = [r for w in weeks if w <= cut for r in rows_by_week[w]]
            for side in (1, -1):
                leg = [r for r in train if r["side"] == side]
                models[side] = make_model().fit(_x(leg), np.array([float(r["y"]) for r in leg])) if leg else None
            last = d
        for side in (1, -1):
            leg = [r for r in rows_by_week[week] if r["side"] == side]
            if leg and models.get(side) is not None:
                for r, p in zip(leg, models[side].predict(_x(leg)), strict=True):
                    preds[(week, r["sym"], int(r["day"]))] = float(p)
    return preds


def exit_days(rows: Sequence[Mapping[str, Any]], preds: Mapping[tuple[str, str, int], float], *,
              cost: float) -> dict[str, dict[str, int]]:
    """week -> symbol -> the first decision close whose estimate is below ``-cost / sigma_w``."""
    out: dict[str, dict[str, int]] = {}
    for r in sorted(rows, key=lambda r: (r["week"], r["sym"], r["day"])):
        key = (r["week"], r["sym"], int(r["day"]))
        if key not in preds or r["sym"] in out.get(r["week"], {}):
            continue
        if preds[key] < -cost / float(r["sigma_w"]):
            out.setdefault(r["week"], {})[r["sym"]] = int(r["day"])
    return out
