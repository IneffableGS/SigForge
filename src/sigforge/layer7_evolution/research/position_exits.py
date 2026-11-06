"""Exits inside the week for the S1 weekly book (owner 2026-11-06: "应该增加仓位的止损或止盈"; CHG-2026-11-041).
Research evidence only.

The book rebalances every Monday by differences (quantities held through the week, traded to the new targets at the
Sunday close). An ``ExitRule`` adds exits between two Mondays:

- ``stop_sigma`` / ``take_sigma``: one position closes when its price moves that many of its own weekly
  volatilities (28-day daily volatility x sqrt 7) against / for it, triggered on the day's low or high (an
  exchange-side order); filled at the trigger price, or at the day's open when the price opened beyond it, then
  ``slip`` worse; when one day touches both, the stop (the order inside the day is unknown: the worse one);
- ``book_stop`` / ``book_take``: the whole book closes at a day's close when its week-to-date PnL is at or below
  ``-book_stop`` / at or above ``book_take`` times the equity (checked at daily closes only);
- a position closed inside the week stays flat until the next Monday, when it is bought back to its target;
- ``legs``: the per-position exits apply to both legs, or to the long or the short leg only.

``summarize``: weekly net in USDT, Sharpe, the largest drawdown and the largest giveback from a positive peak.
"""
from __future__ import annotations

import math
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ExitRule:
    name: str
    stop_sigma: float | None = None
    take_sigma: float | None = None
    book_stop: float | None = None
    book_take: float | None = None
    legs: str = "both"  # the per-position exits apply to: both / long / short

    def __post_init__(self) -> None:
        if self.legs not in ("both", "long", "short"):
            raise ValueError(f"legs {self.legs!r}: both, long or short")

    def applies(self, side: int) -> bool:
        return self.legs == "both" or (self.legs == "long") == (side > 0)


@dataclass(frozen=True)
class Exit:
    day: int  # 0 = Monday
    kind: str  # stop / take
    price: float


def path_exit(side: int, entry: float, sigma_w: float, days: Sequence[tuple[float, float, float, float]], *,
              stop_sigma: float | None, take_sigma: float | None, slip: float) -> Exit | None:
    """The first exit of one position over the week's (open, high, low, close) days; ``None`` when held."""
    stop = entry * (1 - side * stop_sigma * sigma_w) if stop_sigma else None
    take = entry * (1 + side * take_sigma * sigma_w) if take_sigma else None
    for i, (o, h, lo, _c) in enumerate(days):
        if stop is not None and ((side > 0 and lo <= stop) or (side < 0 and h >= stop)):
            fill = o if (side > 0 and o < stop) or (side < 0 and o > stop) else stop
            return Exit(i, "stop", fill * (1 - side * slip))
        if take is not None and ((side > 0 and h >= take) or (side < 0 and lo <= take)):
            fill = o if (side > 0 and o > take) or (side < 0 and o < take) else take
            return Exit(i, "take", fill * (1 - side * slip))
    return None


def simulate(weeks: Sequence[Mapping[str, Any]], rule: ExitRule, *, equity: float, cost_bps: float,
             slip: float, close_exits: Mapping[str, Mapping[str, int]] | None = None) -> list[dict[str, Any]]:
    """Weekly records of the book under ``rule``. Each week: ``day``, ``targets`` (signed USDT at the Sunday close),
    ``entry`` (Sunday close of every held or target symbol), ``sigma_w``, ``days`` (seven OHLC per symbol),
    ``funding`` (the week's summed funding rate per symbol; a long pays a positive rate). ``close_exits``: week ->
    symbol -> the day whose close a model chose to close it at (``dynamic_exits``; an earlier trigger wins)."""
    rate = cost_bps / 1e4
    qty: dict[str, float] = {}
    last: dict[str, float] = {}
    out = []
    for week in weeks:
        entry = {**last, **week["entry"]}
        target = {s: n / entry[s] for s, n in week["targets"].items() if n}
        turnover = sum(abs(target.get(s, 0.0) - qty.get(s, 0.0)) * entry[s] for s in set(target) | set(qty))
        qty = dict(target)
        days = week["days"]
        exits: Counter[str] = Counter()
        exit_day: dict[str, int] = {}
        exit_price: dict[str, float] = {}
        exit_kind: dict[str, str] = {}
        if rule.stop_sigma or rule.take_sigma:
            for s, q in qty.items():
                if not rule.applies(1 if q > 0 else -1):
                    continue
                ex = path_exit(1 if q > 0 else -1, entry[s], week["sigma_w"][s], days[s],
                               stop_sigma=rule.stop_sigma, take_sigma=rule.take_sigma, slip=slip)
                if ex:
                    exit_day[s], exit_price[s], exit_kind[s] = ex.day, ex.price, ex.kind
                    exits[ex.kind] += 1
        for s, t in ((close_exits or {}).get(week["day"]) or {}).items():
            if s in qty and (s not in exit_day or exit_day[s] > t):
                if s in exit_kind:  # the later trigger never happens: the position is already closed
                    exits[exit_kind[s]] -= 1
                    if not exits[exit_kind[s]]:
                        del exits[exit_kind[s]]
                side = 1 if qty[s] > 0 else -1
                exit_day[s], exit_price[s], exit_kind[s] = t, days[s][t][3] * (1 - side * slip), "model"
                exits["model"] += 1
        if rule.book_stop or rule.book_take:
            for i in range(7):
                wtd = sum(q * ((exit_price[s] if s in exit_day and exit_day[s] <= i else days[s][i][3]) - entry[s])
                          for s, q in qty.items())
                kind = ("book_stop" if rule.book_stop and wtd <= -rule.book_stop * equity else
                        "book_take" if rule.book_take and wtd >= rule.book_take * equity else None)
                if kind:
                    for s, q in qty.items():
                        if s not in exit_day or exit_day[s] > i:
                            if s in exit_kind:  # a later trigger of this position never happens
                                exits[exit_kind[s]] -= 1
                                if not exits[exit_kind[s]]:
                                    del exits[exit_kind[s]]
                            side = 1 if q > 0 else -1
                            exit_day[s], exit_price[s], exit_kind[s] = i, days[s][i][3] * (1 - side * slip), kind
                            exits[kind] += 1
                    break
        gross = funding = exit_turnover = 0.0
        for s, q in qty.items():
            px = exit_price[s] if s in exit_day else days[s][-1][3]
            gross += q * (px - entry[s])
            held = (exit_day[s] + 1) if s in exit_day else 7
            funding -= q * entry[s] * float((week.get("funding") or {}).get(s, 0.0)) * held / 7
            if s in exit_day:
                exit_turnover += abs(q) * exit_price[s]
        cost = (turnover + exit_turnover) * rate
        out.append({"day": week["day"], "gross": gross, "funding": funding, "cost": cost,
                    "net": gross + funding - cost, "turnover": turnover + exit_turnover, "exits": dict(exits),
                    "gross_usdt": sum(abs(n) for n in week["targets"].values())})
        qty = {s: q for s, q in qty.items() if s not in exit_day}
        last = {**entry, **{s: d[-1][3] for s, d in days.items()}}
    return out


def summarize(weeks: Sequence[Mapping[str, Any]], *, equity: float) -> dict[str, Any]:
    nets = [float(w["net"]) for w in weeks]
    if len(nets) < 2:
        return {"weeks": len(nets)}
    mean, std = statistics.fmean(nets), statistics.stdev(nets)
    cum = peak = 0.0
    mdd = giveback = 0.0
    for n in nets:
        cum += n
        peak = max(peak, cum)
        mdd = max(mdd, peak - cum)
        if peak > 0:
            giveback = max(giveback, peak - cum)
    return {"weeks": len(nets), "mean_weekly_usdt": mean, "std_weekly_usdt": std,
            "mean_weekly_return": mean / equity, "sharpe_annualized": mean / std * math.sqrt(52) if std else None,
            "cum_usdt": cum, "max_drawdown_usdt": mdd, "peak_giveback_usdt": giveback, "worst_week_usdt": min(nets),
            "best_week_usdt": max(nets)}
