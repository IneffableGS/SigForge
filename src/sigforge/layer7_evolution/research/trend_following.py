"""Trend following by time-series momentum (S2 of the staged-capital ladder; CHG-2026-11-028).

Each symbol is held long or short by the direction of its own past returns, the mainstream form of trend
following (Moskowitz, Ooi and Pedersen 2012) that the cross-sectional screen cannot express:

- ``trend_signal``: the mean of the signs of the 4-week and 12-week returns ending at the Sunday close
  before the Monday rebalance ``day`` (+1, 0 or -1; a lookback close missing gives no signal);
- ``target_weights``: signal divided by the 28-day volatility of daily log returns, normalized to a gross
  exposure of 1; the book may be net long or net short;
- ``weekly_periods``: holding from the Sunday close before ``day`` to the next Sunday close, net of a
  per-side cost on the weight change and of funding (a long pays positive funding, a short receives it);
- ``summarize``: weekly statistics, annualized with 52 weeks.

Pure functions over daily closes keyed by ISO day (``YYYY-MM-DD``) and funding settlements in epoch ms.
Nothing here reads data, places an order or decides capital: research evidence only.
"""
from __future__ import annotations

import bisect
import math
import statistics
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sigforge.layer2_factor.portfolio_risk import ex_ante_annual_vol

LOOKBACKS_DAYS = (28, 84)
VOL_DAYS = 28
_FLAT = 1e-12  # a return this close to zero has no direction (float noise of a flat price)

Closes = Mapping[str, float]


def _day(d: date) -> str:
    return d.isoformat()


def _sign(x: float) -> float:
    return 0.0 if abs(x) < _FLAT else (1.0 if x > 0 else -1.0)


def trend_signal(closes: Closes, day: date, lookbacks: Sequence[int] = LOOKBACKS_DAYS) -> float | None:
    last = day - timedelta(days=1)
    if _day(last) not in closes:
        return None
    signs = []
    for lb in lookbacks:
        base = _day(last - timedelta(days=lb))
        if base not in closes or closes[base] <= 0:
            return None
        signs.append(_sign(closes[_day(last)] / closes[base] - 1))
    return sum(signs) / len(signs)


def realized_vol(closes: Closes, day: date, days: int = VOL_DAYS) -> float | None:
    """Sample stdev of the ``days`` daily log returns ending at ``day - 1`` (the closes ``day - 1 - days`` ..
    ``day - 1`` must all exist): the formula of ``low_vol_book.vol_28d_at``."""
    back = [_day(day - timedelta(days=k)) for k in range(1, days + 2)]
    if not all(b in closes and closes[b] > 0 for b in back):
        return None
    return statistics.stdev(math.log(closes[back[k]] / closes[back[k + 1]]) for k in range(days))


def target_weights(closes_by_symbol: Mapping[str, Closes], members: Iterable[str], day: date, *,
                   excluded: Iterable[str] = ()) -> dict[str, float]:
    skip = set(excluded)
    raw: dict[str, float] = {}
    for sym in members:
        if sym in skip or sym not in closes_by_symbol:
            continue
        closes = closes_by_symbol[sym]
        sig, vol = trend_signal(closes, day), realized_vol(closes, day)
        if sig is None or vol is None or vol <= 0 or sig == 0:
            continue
        raw[sym] = sig / vol
    gross = sum(abs(v) for v in raw.values())
    return {s: v / gross for s, v in raw.items()} if gross > 0 else {}


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def _funding_sum(settlements: Sequence[tuple[int, float]], lo: int, hi: int) -> float:
    times = [t for t, _ in settlements]
    i, j = bisect.bisect_left(times, lo), bisect.bisect_left(times, hi)
    return sum(rate for _, rate in settlements[i:j])


def _exit_close(closes: Closes, day: date) -> float | None:
    """The Sunday close after the week starting ``day``; a symbol delisted during the week exits at its last close."""
    for k in range(6, -1, -1):
        c = closes.get(_day(day + timedelta(days=k)))
        if c:
            return c
    return None


def _mondays(start: date, end: date) -> list[date]:
    first = start + timedelta(days=(7 - start.weekday()) % 7)
    return [first + timedelta(days=7 * i) for i in range(((end - first).days // 7) + 1)] if first <= end else []


def weekly_periods(members_by_month: Mapping[str, Sequence[str]], closes_by_symbol: Mapping[str, Closes],
                   funding: Mapping[str, Sequence[tuple[int, float]]], *, start: date, end: date,
                   cost_bps_per_side: float, excluded: Iterable[str] = (), target_annual_vol: float | None = None,
                   risk_multiplier: float = 1.0, max_gross: float = 1.0) -> list[dict[str, Any]]:
    """One row per Monday rebalance in [start, end] (``start`` moves to the next Monday).

    Without ``target_annual_vol`` the book has a gross exposure of 1. With it (owner 2026-11-06, target-volatility
    sizing) the whole book is scaled to ``target / (risk_multiplier x ex-ante annual volatility)``, at most
    ``max_gross``; returns are then per unit of equity. A week without the volatility history holds nothing."""
    out: list[dict[str, Any]] = []
    prev: dict[str, float] = {}
    for day in _mondays(start, end):
        members = members_by_month.get(day.strftime("%Y-%m")) or []
        w = target_weights(closes_by_symbol, members, day, excluded=excluded)
        entry_day = _day(day - timedelta(days=1))
        gross = 0.0
        for sym, wt in list(w.items()):
            entry, exit_ = closes_by_symbol[sym].get(entry_day), _exit_close(closes_by_symbol[sym], day)
            if not entry or exit_ is None:
                del w[sym]
                continue
            gross += wt * (exit_ / entry - 1)
        predicted = None
        if target_annual_vol is not None and w:
            vol = ex_ante_annual_vol(w, closes_by_symbol, day)
            scale = 0.0 if not vol else min(max_gross, target_annual_vol / (risk_multiplier * vol))
            predicted = scale * vol if vol else None
            w = {s: scale * v for s, v in w.items()}
            gross *= scale
        lo, hi = _ms(day), _ms(day + timedelta(days=7))
        fund = -sum(wt * _funding_sum(funding.get(sym, ()), lo, hi) for sym, wt in w.items())
        turnover = sum(abs(w.get(s, 0.0) - prev.get(s, 0.0)) for s in set(w) | set(prev))
        cost = turnover * cost_bps_per_side / 1e4
        out.append({"day": _day(day), "symbols": len(w), "gross": gross, "cost": cost, "funding": fund,
                    "net": gross - cost + fund, "turnover": turnover,
                    "gross_exposure": sum(abs(v) for v in w.values()), "net_exposure": sum(w.values()),
                    "predicted_vol": predicted, "weights": dict(w)})
        prev = w
    return out


def summarize(periods: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    nets = [float(p["net"]) for p in periods]
    n = len(nets)
    if n < 2:
        return {"weeks": n}
    mean, std = statistics.fmean(nets), statistics.stdev(nets)
    equity, peak, max_dd = 1.0, 1.0, 0.0
    for r in nets:
        equity *= 1 + r
        peak = max(peak, equity)
        max_dd = max(max_dd, 1 - equity / peak)
    def avg(key: str) -> float | None:
        vals = [float(p[key]) for p in periods if key in p]
        return statistics.fmean(vals) if vals else None
    return {"weeks": n, "mean_weekly": mean, "std_weekly": std,
            "sharpe_annualized": mean / std * math.sqrt(52) if std > 0 else None,
            "mean_annualized": mean * 52, "total_return": equity - 1, "max_drawdown": max_dd,
            "mean_turnover": avg("turnover"), "mean_cost": avg("cost"), "mean_funding": avg("funding"),
            "mean_gross": avg("gross"), "mean_net_exposure": avg("net_exposure")}
