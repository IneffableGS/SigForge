"""Announcement event study: the fade after a new Binance perpetual (S4 of the staged-capital ladder;
CHG-2026-11-035). Research evidence only.

- ``listed_ticker``: the ticker of a spot-listing announcement, "Binance Will List <Name> (<TICKER>) ..." only
  (futures launches, tokenized stocks, pair notices and listings without a ticker are not events);
- ``market_index``: the equal-weighted daily index of the research universe members (ISO day -> level);
- ``event_return``: a short entered at the close ``entry_lag_days`` after the announcement day and held
  ``hold_days``, net of the market over the same days (the contract's return minus the market's, negated);
  ``None`` when a close is missing - nothing is estimated;
- ``build_events``: the declared event set (``config/research/incubation/2026-11-06-s4-new-perp-fade-holdout.json``):
  a spot listing whose USDT perpetual has a close by the day after the announcement, or a single-contract futures
  launch whose first close is within 3 days of it; one event per perpetual (the earliest announcement), entered at
  the close of max(announcement day + 1, the perpetual's first day + 1);
- ``held_funding``: the settlements a position entered at a daily close and held ``hold_days`` closes receives
  (from 00:00 UTC after the entry close up to, not including, 00:00 UTC after the exit close);
- ``cluster_bootstrap_p``: the share of bootstrap means <= 0 when whole calendar months of events are resampled
  (events of one month move together; fewer than two months give 1.0, no test);
- ``event_records``: each event's market-adjusted short return, the funding it received and its net return at the
  declared cost and at twice that cost; an unknown close or unknown funding leaves the net unknown;
- ``summarize_events``: the means, the hit rate and the month-cluster p-values over the events whose net is known,
  and the share of measured events whose funding is known (``funding_coverage``).
"""
from __future__ import annotations

import re
import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from typing import Any

import numpy as np

from sigforge.layer7_evolution.research.trend_following import _funding_sum, _ms

_LISTING = re.compile(r"^\s*Binance Will List\b[^()]*\(([A-Z0-9]{2,15})\)")
_LAUNCH = re.compile(r"Futures Will Launch.*?\b([A-Z0-9]{2,20}USDT)\b.*Perpetual", re.I)
LAUNCH_WINDOW_DAYS = 3


def listed_ticker(title: str) -> str | None:
    m = _LISTING.search(title)
    return m.group(1) if m else None


def perp_candidates(ticker: str) -> list[str]:
    return [f"{ticker}USDT", f"1000{ticker}USDT", f"1000000{ticker}USDT"]


def market_index(members_by_month: Mapping[str, Sequence[str]], closes_by_symbol: Mapping[str, Mapping[str, float]],
                 *, start: date, end: date) -> dict[str, float]:
    level, out = 1.0, {}
    day = start
    out[day.isoformat()] = level
    while day < end:
        nxt = day + timedelta(days=1)
        rets = []
        for sym in members_by_month.get(nxt.strftime("%Y-%m")) or ():
            c = closes_by_symbol.get(sym) or {}
            a, b = c.get(day.isoformat()), c.get(nxt.isoformat())
            if a and b:
                rets.append(b / a - 1)
        if rets:
            level *= 1 + sum(rets) / len(rets)
        out[nxt.isoformat()] = level
        day = nxt
    return out


def event_return(perp_closes: Mapping[str, float], market: Mapping[str, float], *, announced: datetime,
                 entry_lag_days: int, hold_days: int) -> float | None:
    d0 = announced.date()
    entry_day, exit_day = d0 + timedelta(days=entry_lag_days), d0 + timedelta(days=entry_lag_days + hold_days)
    points = [perp_closes.get(entry_day.isoformat()), perp_closes.get(exit_day.isoformat()),
              market.get(entry_day.isoformat()), market.get(exit_day.isoformat())]
    if any(not p for p in points):
        return None
    perp_ret = points[1] / points[0] - 1
    market_ret = points[3] / points[2] - 1
    return -(perp_ret - market_ret)


def launched_symbol(title: str) -> str | None:
    """The contract of a single-contract futures launch ("... Futures Will Launch ... FOOUSDT ... Perpetual ...")."""
    if "Multiple" in title:
        return None
    m = _LAUNCH.search(title)
    return m.group(1) if m else None


def build_events(rows: Iterable[tuple[str, int]], first_day: Mapping[str, str], *, start: date,
                 end: date) -> list[dict[str, Any]]:
    """``rows``: (title, release ms UTC); ``first_day``: perpetual -> its first daily close (ISO day)."""
    events: dict[str, dict[str, Any]] = {}
    for title, ms in sorted(rows, key=lambda r: r[1]):
        announced = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
        d = announced.date()
        if not (start <= d <= end):
            continue
        symbol, kind = None, None
        ticker = listed_ticker(title)
        if ticker:
            symbol = next((p for p in perp_candidates(ticker)
                           if first_day.get(p) and first_day[p] <= (d + timedelta(days=1)).isoformat()), None)
            kind = "spot_listing"
        else:
            launched = launched_symbol(title)
            f = first_day.get(launched or "")
            if launched and f and d.isoformat() <= f <= (d + timedelta(days=LAUNCH_WINDOW_DAYS)).isoformat():
                symbol, kind = launched, "futures_launch"
        if symbol is None or symbol in events:
            continue
        entry = max(d, date.fromisoformat(first_day[symbol])) + timedelta(days=1)
        events[symbol] = {"symbol": symbol, "kind": kind, "title": title, "announced": announced.isoformat(),
                          "entry_day": entry.isoformat()}
    return sorted(events.values(), key=lambda e: e["announced"])


def held_funding(settlements: Sequence[tuple[int, float]], *, entry_day: date, hold_days: int) -> float:
    return _funding_sum(settlements, _ms(entry_day + timedelta(days=1)), _ms(entry_day + timedelta(days=hold_days + 1)))


def cluster_bootstrap_p(values: Sequence[float], clusters: Sequence[str], *, n_boot: int, seed: int) -> float:
    groups: dict[str, list[float]] = defaultdict(list)
    for v, c in zip(values, clusters, strict=True):
        groups[c].append(float(v))
    if len(groups) < 2:
        return 1.0
    sums = np.array([sum(g) for g in groups.values()])
    counts = np.array([len(g) for g in groups.values()])
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(groups), size=(n_boot, len(groups)))
    means = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    return float(np.mean(means <= 0))


def event_records(events: Sequence[Mapping[str, Any]], closes_by_symbol: Mapping[str, Mapping[str, float]],
                  market: Mapping[str, float], funding_by_symbol: Mapping[str, float], *, hold_days: int,
                  cost_round_trip: float) -> list[dict[str, Any]]:
    out = []
    for e in events:
        entry = date.fromisoformat(e["entry_day"])
        price = event_return(closes_by_symbol.get(e["symbol"]) or {}, market,
                             announced=datetime(entry.year, entry.month, entry.day, tzinfo=timezone.utc),
                             entry_lag_days=0, hold_days=hold_days)
        funding = funding_by_symbol.get(e["symbol"])
        known = price is not None and funding is not None
        out.append({**e, "exit_day": (entry + timedelta(days=hold_days)).isoformat(), "month": entry.strftime("%Y-%m"),
                    "price": price, "funding": funding,
                    "net": price + funding - cost_round_trip if known else None,
                    "net_2x_cost": price + funding - 2 * cost_round_trip if known else None})
    return out


def summarize_events(records: Sequence[Mapping[str, Any]], *, n_boot: int, seed: int) -> dict[str, Any]:
    measured = [r for r in records if r["price"] is not None]
    known = [r for r in measured if r["net"] is not None]
    out: dict[str, Any] = {"events": len(records), "measured": len(measured), "funded": len(known),
                           "funding_coverage": len(known) / len(measured) if measured else None}
    if len(known) < 2:
        return out
    nets = [float(r["net"]) for r in known]
    stressed = [float(r["net_2x_cost"]) for r in known]
    months = [r["month"] for r in known]
    by: dict[str, dict[str, list[float]]] = {"kind": defaultdict(list), "year": defaultdict(list)}
    for r in known:
        by["kind"][r["kind"]].append(float(r["net_2x_cost"]))
        by["year"][r["month"][:4]].append(float(r["net_2x_cost"]))
    out.update({"mean_net": statistics.fmean(nets), "std_net": statistics.stdev(nets),
                "mean_net_2x_cost": statistics.fmean(stressed), "median_net_2x_cost": statistics.median(stressed),
                "hit_rate_2x_cost": sum(x > 0 for x in stressed) / len(stressed),
                "mean_price": statistics.fmean(float(r["price"]) for r in known),
                "mean_funding": statistics.fmean(float(r["funding"]) for r in known),
                "months": len(set(months)),
                "p_positive": cluster_bootstrap_p(nets, months, n_boot=n_boot, seed=seed),
                "p_positive_2x_cost": cluster_bootstrap_p(stressed, months, n_boot=n_boot, seed=seed),
                **{f"by_{k}": {g: {"n": len(v), "mean_net_2x_cost": statistics.fmean(v)} for g, v in sorted(groups.items())}
                   for k, groups in by.items()}})
    return out
