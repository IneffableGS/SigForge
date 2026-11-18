"""Weekly backtest engine (周度回测引擎; HG-RESEARCH-AUTHORING-1111, CHG-2026-11-071). Exploration evidence only.

One engine for the weekly books that share the bookkeeping of the incubation evidence: a Monday rebalance, entry
at the Sunday close before it, exit at the next Sunday close, week net = price change + funding received - cost
on the weight change (``funding_carry.book_period``), 28-day volatility of daily log returns, gross exposure 1.

Three portfolio rules. Each is anchored to evidence that exists: with the equivalent spec the engine returns the
same weekly series (``tests/test_weekly_backtest.py``, and on the real stores
``scripts/research/weekly_backtest_anchors.py``). A rule without an anchor is not offered.

- ``quantile_long_short``: long one end of a cross-sectional signal and short the other, a fraction ``quantile``
  per leg, legs weighted by inverse volatility (``measure.risk_balanced_leg_weights``). Anchor: S3 funding carry.
- ``count_long_short``: the same with ``per_leg`` names a side. Anchor: S5 machine-learning factor.
- ``trend_sign``: each contract held in the direction of its own trend (the mean sign of its returns over
  ``lookbacks_days``), weighted by signal / volatility. Anchor: S2 trend following.

``direction`` is ``long`` (long high values) or ``short`` (short high values). The cost is fixed
(``COST_BPS_PER_SIDE``, the measured cost of the trading pool, reported again at twice that); a spec cannot set it.
A backtest here counts as one exploration trial; it qualifies, certifies and authorizes nothing.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Any

from sigforge.layer7_evolution.alpha.measure import risk_balanced_leg_weights
from sigforge.layer7_evolution.research import funding_carry as fc
from sigforge.layer7_evolution.research import trend_following as tf

COST_BPS_PER_SIDE = 8.5
RULE_KINDS = ("quantile_long_short", "count_long_short", "trend_sign")
DIRECTIONS = ("long", "short")
QUANTILES = (0.1, 0.2, 0.3, 0.5)
PER_LEG = (5, 10, 20)
LOOKBACKS_DAYS = (7, 14, 28, 56, 84, 182)
MAX_LOOKBACKS = 3
QUANTILE_MIN_SYMBOLS = 5  # as the funding carry book
COUNT_MIN_SYMBOLS_PER_LEG = 3  # the machine-learning book: 30 eligible names for 10 a side
STATISTICS = {"block_weeks": 4, "n_boot": 2000, "seed": 0}

Signal = Mapping[date, Mapping[str, float]]


class RuleError(ValueError):
    """The portfolio rule of a spec is not one the engine offers."""


def check_rule(rule: Mapping[str, Any]) -> dict[str, Any]:
    """The rule with exactly the keys of its kind; ``RuleError`` names what is not offered."""
    kind = rule.get("kind")
    if kind not in RULE_KINDS:
        raise RuleError(f"rule kind must be one of {', '.join(RULE_KINDS)}")
    if kind == "trend_sign":
        lookbacks = rule.get("lookbacks_days")
        if (not isinstance(lookbacks, (list, tuple)) or not 1 <= len(lookbacks) <= MAX_LOOKBACKS
                or len(set(lookbacks)) != len(lookbacks) or any(lb not in LOOKBACKS_DAYS for lb in lookbacks)):
            raise RuleError(f"lookbacks_days: one to {MAX_LOOKBACKS} different values of {LOOKBACKS_DAYS}")
        return {"kind": kind, "lookbacks_days": [int(lb) for lb in lookbacks]}
    if rule.get("direction") not in DIRECTIONS:
        raise RuleError(f"direction must be one of {', '.join(DIRECTIONS)}")
    if kind == "quantile_long_short":
        if rule.get("quantile") not in QUANTILES:
            raise RuleError(f"quantile must be one of {QUANTILES}")
        return {"kind": kind, "direction": rule["direction"], "quantile": float(rule["quantile"])}
    if rule.get("per_leg") not in PER_LEG:
        raise RuleError(f"per_leg must be one of {PER_LEG}")
    return {"kind": kind, "direction": rule["direction"], "per_leg": int(rule["per_leg"])}


def book_weights(rule: Mapping[str, Any], values: Mapping[str, float], vols: Mapping[str, float | None]) -> dict[str, float]:
    """The weights of a cross-sectional rule on one Monday: gross 1 over both legs, one common inverse-volatility
    scale (the calmer leg carries more notional, so the book is not dollar-neutral); too few names hold nothing."""
    keep = {s: v for s, v in values.items() if (vols.get(s) or 0) > 0}
    if rule["kind"] == "quantile_long_short":
        if len(keep) < QUANTILE_MIN_SYMBOLS:
            return {}
        quantile = float(rule["quantile"])
    else:
        per_leg = int(rule["per_leg"])
        if len(keep) < COUNT_MIN_SYMBOLS_PER_LEG * per_leg:
            return {}
        quantile = min(0.5, (per_leg + 0.5) / len(keep))
    top, bottom = risk_balanced_leg_weights(keep, {s: float(vols[s]) for s in keep}, quantile)  # type: ignore[arg-type]
    long_leg, short_leg = (top, bottom) if rule["direction"] == "long" else (bottom, top)
    weights = {s: 0.5 * w for s, w in long_leg.items()}
    for s, w in short_leg.items():
        weights[s] = weights.get(s, 0.0) - 0.5 * w
    return weights


def trend_weights(closes_by_symbol: Mapping[str, Mapping[str, float]], members: Iterable[str], day: date,
                  lookbacks: Sequence[int], *, excluded: Iterable[str] = ()) -> dict[str, float]:
    """``trend_following.target_weights`` with the lookbacks of the spec: signal / volatility, gross 1."""
    skip = set(excluded)
    raw: dict[str, float] = {}
    for sym in members:
        if sym in skip or sym not in closes_by_symbol:
            continue
        closes = closes_by_symbol[sym]
        sig, vol = tf.trend_signal(closes, day, lookbacks), tf.realized_vol(closes, day)
        if sig is None or vol is None or vol <= 0 or sig == 0:
            continue
        raw[sym] = sig / vol
    gross = sum(abs(v) for v in raw.values())
    return {s: v / gross for s, v in raw.items()} if gross > 0 else {}


def run(rule: Mapping[str, Any], *, members_by_month: Mapping[str, Sequence[str]],
        closes_by_symbol: Mapping[str, Mapping[str, float]], funding: Mapping[str, Sequence[tuple[int, float]]],
        start: date, end: date, signal: Signal | None = None, excluded: Iterable[str] = (),
        symbols: Iterable[str] | None = None,
        cost_bps_per_side: float = COST_BPS_PER_SIDE) -> list[dict[str, Any]]:
    """One row per Monday in [start, end] (``start`` moves to the next Monday), as ``funding_carry.book_period``
    writes it. A cross-sectional rule reads ``signal`` (Monday -> symbol -> value known before that Monday);
    ``trend_sign`` reads the closes only. Optional ``symbols`` restricts membership to the chosen subset."""
    rule = check_rule(rule)
    if rule["kind"] != "trend_sign" and signal is None:
        raise RuleError(f"{rule['kind']} needs a signal")
    skip = set(excluded)
    allowed = {str(s).strip().upper() for s in symbols if str(s).strip()} if symbols is not None else None
    periods: list[dict[str, Any]] = []
    prev: dict[str, float] = {}
    for day in tf._mondays(start, end):
        raw_members = members_by_month.get(day.strftime("%Y-%m")) or []
        members = [s for s in raw_members if allowed is None or s in allowed]
        if rule["kind"] == "trend_sign":
            weights = trend_weights(closes_by_symbol, members, day, rule["lookbacks_days"], excluded=skip)
        else:
            today = signal.get(day) or {}  # type: ignore[union-attr]
            values = {s: float(today[s]) for s in members
                      if s not in skip and s in closes_by_symbol and today.get(s) is not None}
            vols = {s: tf.realized_vol(closes_by_symbol[s], day) for s in values}
            weights = book_weights(rule, values, vols)
        periods.append(fc.book_period(weights, prev, closes_by_symbol, funding, day,
                                      cost_bps_per_side=cost_bps_per_side))
        prev = periods[-1]["weights"]
    return periods


def summarize(periods: Sequence[Mapping[str, Any]], *, block_weeks: int = STATISTICS["block_weeks"],
              n_boot: int = STATISTICS["n_boot"], seed: int = STATISTICS["seed"]) -> dict[str, Any]:
    """The summaries of the incubation evidence in one place (``funding_carry.summarize`` and
    ``trend_following.summarize``), plus the t statistic of the weekly mean."""
    base = fc.summarize(periods, block=block_weeks, n_boot=n_boot, seed=seed)
    if base["weeks"] < 2:
        return base
    path = tf.summarize(periods)
    std = base["std_weekly"]
    return {**base,
            "t_stat": base["mean_weekly"] / std * math.sqrt(base["weeks"]) if std > 0 else None,
            "mean_annualized": path["mean_annualized"], "total_return": path["total_return"],
            "max_drawdown": path["max_drawdown"], "mean_cost": path["mean_cost"],
            "mean_net_exposure": path["mean_net_exposure"],
            "weeks_held": sum(1 for p in periods if p["symbols"] > 0)}


def per_year(periods: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    years: dict[str, list[Mapping[str, Any]]] = {}
    for p in periods:
        years.setdefault(str(p["day"])[:4], []).append(p)
    out = {}
    for year, rows in sorted(years.items()):
        s = tf.summarize(rows)
        out[year] = {k: s.get(k) for k in ("weeks", "mean_weekly", "std_weekly", "sharpe_annualized", "max_drawdown")}
    return out


WEEK_KEYS = ("day", "symbols", "gross", "funding", "cost", "net", "net_2x_cost", "turnover", "net_exposure")


def week_rows(periods: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The weekly rows without the weights, as the evidence files keep them."""
    return [{k: p[k] for k in WEEK_KEYS} for p in periods]
