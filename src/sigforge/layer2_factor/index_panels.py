"""Factor panels on the crypto 20 membership (symbol standard §8–§9, CHG-2026-11-013; research only).

``members`` maps "YYYY-MM" to that month's index members (point in time, from the contract)
and ``bars`` maps symbol -> {"YYYY-MM-DD": (close, quote volume)} of daily spot bars. A day
``ts`` is scored for a member with the bars **before** it only:

- price factors of ``pit_price_panel``: ``ret_1d`` / ``ret_7d`` / ``ret_28d`` / ``vol_28d``;
- ``size_qv90``   log of the median daily quote volume over the 90 days before ``ts``
                  (>= 95% of them present) — a size proxy without market-cap data;
- ``amihud_28d``  mean over the 28 days before ``ts`` of |daily return| / quote volume
                  (Amihud illiquidity).

Two panels:
- daily (holding 1 day, for slow signals rebalanced daily): forward = the bar starting at ``ts``;
- weekly (holding 1 week): ``ts`` = Mondays 00:00 UTC, forward = close(ts + 6d) / close(ts - 1d) - 1,
  only when all seven bars of the week exist (never zero-filled).
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta, timezone

from sigforge.layer2_factor.pit_price_panel import FACTOR_IDS as PRICE_FACTOR_IDS
from sigforge.layer2_factor.pit_price_panel import build_pit_price_factors

FACTOR_IDS = (*PRICE_FACTOR_IDS, "size_qv90", "amihud_28d")
SIZE_LOOKBACK_DAYS = 90
SIZE_COMPLETENESS = 0.95
AMIHUD_DAYS = 28

Bars = Mapping[str, Mapping[str, tuple[float, float]]]
Panel = dict[str, dict[str, dict[str, float]]]


def _ts(d: date) -> str:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).isoformat()


def _closes(bars: Bars) -> dict[str, dict[str, float]]:
    return {sym: {_ts(date.fromisoformat(day)): float(v[0]) for day, v in rows.items()} for sym, rows in bars.items()}


def _volume_factors(sym_bars: Mapping[str, tuple[float, float]], day: date) -> dict[str, float]:
    out: dict[str, float] = {}
    qv = [sym_bars[k][1] for k in ((day - timedelta(days=i)).isoformat() for i in range(1, SIZE_LOOKBACK_DAYS + 1))
          if k in sym_bars and sym_bars[k][1] and sym_bars[k][1] > 0]
    if len(qv) >= SIZE_COMPLETENESS * SIZE_LOOKBACK_DAYS:
        out["size_qv90"] = math.log(statistics.median(qv))
    ratios = []
    for i in range(1, AMIHUD_DAYS + 1):
        cur, prev = (day - timedelta(days=i)).isoformat(), (day - timedelta(days=i + 1)).isoformat()
        if cur not in sym_bars or prev not in sym_bars or not sym_bars[cur][1]:
            return out
        ret = sym_bars[cur][0] / sym_bars[prev][0] - 1
        ratios.append(abs(ret) / sym_bars[cur][1])
    out["amihud_28d"] = sum(ratios) / len(ratios)
    return out


def build_daily_panel(members: Mapping[str, Sequence[str]], bars: Bars, *, start: str,
                      end: str) -> tuple[Panel, dict[str, dict[str, float]]]:
    """(factor_id -> ts -> symbol -> value, ts -> symbol -> 1-day forward return) for days in [start, end]."""
    first, last = date.fromisoformat(start[:10]), date.fromisoformat(end[:10])
    factors, forwards = build_pit_price_factors(members, _closes(bars), start=_ts(first), end=_ts(last))
    out: Panel = {fid: dict(factors.get(fid, {})) for fid in FACTOR_IDS}
    day = first
    while day <= last:
        ts = _ts(day)
        for sym in members.get(day.strftime("%Y-%m"), []):
            if sym not in forwards.get(ts, {}):
                continue
            for fid, value in _volume_factors(bars.get(sym, {}), day).items():
                out[fid].setdefault(ts, {})[sym] = value
        day += timedelta(days=1)
    return out, forwards


def build_weekly_panel(members: Mapping[str, Sequence[str]], bars: Bars, *, start: str,
                       end: str) -> tuple[Panel, dict[str, dict[str, float]]]:
    """Monday rows of the daily factors with the following week's return."""
    first, last = date.fromisoformat(start[:10]), date.fromisoformat(end[:10])
    first += timedelta(days=(7 - first.weekday()) % 7)  # first Monday on or after start
    daily, _ = build_daily_panel(members, bars, start=first.isoformat(), end=last.isoformat())
    factors: Panel = {fid: {} for fid in FACTOR_IDS}
    forwards: dict[str, dict[str, float]] = {}
    monday = first
    while monday <= last:
        ts = _ts(monday)
        for sym in members.get(monday.strftime("%Y-%m"), []):
            rows = bars.get(sym, {})
            week = [(monday + timedelta(days=k)).isoformat() for k in range(7)]
            before = (monday - timedelta(days=1)).isoformat()
            if before not in rows or not all(d in rows for d in week):
                continue
            forwards.setdefault(ts, {})[sym] = rows[week[-1]][0] / rows[before][0] - 1
            for fid in FACTOR_IDS:
                if sym in daily[fid].get(ts, {}):
                    factors[fid].setdefault(ts, {})[sym] = daily[fid][ts][sym]
        monday += timedelta(days=7)
    return factors, forwards


def panel_rows(factors: Panel, forwards: Mapping[str, Mapping[str, float]], *, horizon: str,
               exchange: str = "binance") -> tuple[list[tuple], list[tuple]]:
    """Rows for ``FactorPanelStore.upsert_many``."""
    factor_rows = [(ts, exchange, sym, fid, float(v), "slow")
                   for fid, by_ts in factors.items() for ts, by_sym in by_ts.items() for sym, v in by_sym.items()]
    forward_rows = [(ts, exchange, sym, horizon, float(r)) for ts, by_sym in forwards.items() for sym, r in by_sym.items()]
    return factor_rows, forward_rows
