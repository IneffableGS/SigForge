"""S5 machine-learning factor (机器学习组合因子; staged-capital ladder, CHG-2026-11-036). Research evidence only.

The spec is ``config/research/incubation/2026-11-06-s5-ml-gbm-factor.json``; every model configuration there is
one exploration-ledger trial.

- ``cross_sectional_ranks``: each feature ranked across the coins of one Monday into (0, 1] (average ranks for
  ties); an unknown value is 0.5, the middle, so it carries no information;
- ``close_features``: ``ret_84d`` and ``max_ret_28d`` from the closes up to the Sunday before the Monday;
  ``max_ret_28d`` needs all 29 closes of the window, ``ret_84d`` both of its closes, otherwise ``None``;
- ``feature_rows``: per Monday, the eligible members (the Sunday close and a 28-day volatility), their ranked
  features ``X``, the label ``y`` (the rank of next week's price return minus 0.5; NaN when the week has no exit
  close), the raw return and the volatility the book uses;
- ``walk_forward_scores``: an expanding-window fit retrained every ``retrain_every`` weeks of the out-of-sample
  span; a retraining on Monday ``r`` learns only the Mondays ``d <= r - 7`` (their labels end on the Sunday
  ``d + 6``, before ``r``); it scores the Mondays up to the next retraining;
- ``book_weights``: long the 10 highest scores, short the 10 lowest, inverse volatility within the legs, gross 1;
  fewer than 30 eligible coins hold nothing.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from typing import Any

import numpy as np

from sigforge.layer7_evolution.alpha.measure import risk_balanced_leg_weights
from sigforge.layer7_evolution.research.trend_following import _day, _exit_close, realized_vol

PER_LEG = 10
MIN_SYMBOLS = 30
CLOSE_FEATURES = ("ret_84d", "max_ret_28d")


def cross_sectional_ranks(values: Mapping[str, float | None], symbols: Sequence[str]) -> dict[str, float]:
    known = sorted((float(v), s) for s, v in values.items() if s in set(symbols) and v is not None)
    ranks: dict[str, float] = {}
    i = 0
    while i < len(known):
        j = i
        while j + 1 < len(known) and known[j + 1][0] == known[i][0]:
            j += 1
        for k in range(i, j + 1):
            ranks[known[k][1]] = ((i + j) / 2 + 1) / len(known)
        i = j + 1
    return {s: ranks.get(s, 0.5) for s in symbols}


def close_features(closes: Mapping[str, float], day: date) -> dict[str, float | None]:
    sunday = day - timedelta(days=1)
    c0, c84 = closes.get(_day(sunday)), closes.get(_day(sunday - timedelta(days=84)))
    window = [closes.get(_day(sunday - timedelta(days=k))) for k in range(29)]
    max_ret = (max(window[k] / window[k + 1] - 1 for k in range(28))
               if all(c and c > 0 for c in window) else None)
    return {"ret_84d": c0 / c84 - 1 if c0 and c84 else None, "max_ret_28d": max_ret}


def feature_rows(members_by_month: Mapping[str, Sequence[str]], values: Mapping[str, Mapping[date, Mapping[str, float]]],
                 closes_by_symbol: Mapping[str, Mapping[str, float]], *, days: Sequence[date],
                 features: Sequence[str]) -> dict[date, dict[str, Any]]:
    rows: dict[date, dict[str, Any]] = {}
    for day in days:
        symbols, vols, rets = [], {}, {}
        for sym in members_by_month.get(day.strftime("%Y-%m")) or ():
            c = closes_by_symbol.get(sym) or {}
            entry, vol = c.get(_day(day - timedelta(days=1))), realized_vol(c, day)
            if not entry or not vol:
                continue
            symbols.append(sym)
            vols[sym] = vol
            exit_ = _exit_close(c, day)
            rets[sym] = exit_ / entry - 1 if exit_ else None
        if not symbols:
            continue
        derived = {s: close_features(closes_by_symbol[s], day) for s in symbols} if set(CLOSE_FEATURES) & set(features) else {}
        columns = []
        for f in features:
            raw = {s: derived[s][f] for s in symbols} if f in CLOSE_FEATURES else dict((values.get(f) or {}).get(day) or {})
            ranked = cross_sectional_ranks(raw, symbols)
            columns.append([ranked[s] for s in symbols])
        labelled = cross_sectional_ranks({s: r for s, r in rets.items() if r is not None}, symbols)
        y = np.array([labelled[s] - 0.5 if rets[s] is not None else np.nan for s in symbols])
        rows[day] = {"symbols": symbols, "X": np.array(columns, dtype=float).T, "y": y, "ret": rets, "vol": vols}
    return rows


def walk_forward_scores(rows: Mapping[date, Mapping[str, Any]], *, make_model: Callable[[], Any],
                        first_training_week: date, oos_start: date, oos_end: date,
                        retrain_every: int) -> tuple[dict[date, dict[str, float]], list[dict[str, Any]]]:
    scores: dict[date, dict[str, float]] = {}
    log: list[dict[str, Any]] = []
    model, last = None, None
    for day in sorted(d for d in rows if oos_start <= d <= oos_end):
        if model is None or (day - last).days >= 7 * retrain_every:
            train = [d for d in sorted(rows) if first_training_week <= d and d + timedelta(days=7) <= day]
            xs, ys = [], []
            for d in train:
                keep = ~np.isnan(rows[d]["y"])
                xs.append(rows[d]["X"][keep])
                ys.append(rows[d]["y"][keep])
            x, y = np.vstack(xs), np.concatenate(ys)
            model, last = make_model().fit(x, y), day
            log.append({"retrained_on": day.isoformat(), "training_weeks": len(train), "training_rows": int(len(y))})
        scores[day] = dict(zip(rows[day]["symbols"], (float(v) for v in model.predict(rows[day]["X"])), strict=True))
    return scores, log


def book_weights(scores: Mapping[str, float], vols: Mapping[str, float], *, per_leg: int = PER_LEG,
                 min_symbols: int = MIN_SYMBOLS) -> dict[str, float]:
    eligible = {s: v for s, v in scores.items() if (vols.get(s) or 0) > 0}
    if len(eligible) < min_symbols:
        return {}
    top, bottom = risk_balanced_leg_weights(eligible, {s: vols[s] for s in eligible},
                                            min(0.5, (per_leg + 0.5) / len(eligible)))
    weights = {s: 0.5 * w for s, w in top.items()}
    for s, w in bottom.items():
        weights[s] = weights.get(s, 0.0) - 0.5 * w
    return weights
