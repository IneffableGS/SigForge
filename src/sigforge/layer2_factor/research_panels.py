"""Factor panels of the research universe "加密 100" (HG-UNIVERSE-DISCOVERY-1105 item 3, CHG-2026-11-023; research only).

Price and volume factors are the crypto 20 ones (``index_panels``: ``ret_*``, ``vol_28d``, ``size_qv90``,
``amihud_28d``) on USDT-M perpetual daily bars. Derivative factors come from
``scripts/research/research_universe_derivatives.py``. A day ``ts`` (00:00 UTC) is scored with data from
before ``ts`` only, and a missing input never becomes a zero:

- ``funding_7d``      sum of the funding settlements in [ts - 7d, ts); each of the 7 days needs >= 1 settlement;
- ``oi_chg_7d``       log(open interest value at the close of D-1 / at the close of D-8);
- ``taker_ratio_7d``  mean over D-7..D-1 of log(taker buy / sell volume ratio);
- ``long_short_7d``   the same for the account long / short ratio;
- ``toptrader_ls_7d`` the same for the top-trader position long / short ratio.

The three ratio factors need >= 6 of the 7 days. Logs make a ratio and its inverse symmetric around zero.
"""
from __future__ import annotations

import bisect
import math
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta, timezone

from sigforge.layer2_factor.index_panels import FACTOR_IDS as PRICE_FACTOR_IDS

DERIVATIVE_FACTOR_IDS = ("funding_7d", "oi_chg_7d", "taker_ratio_7d", "long_short_7d", "toptrader_ls_7d")
FACTOR_IDS = (*PRICE_FACTOR_IDS, *DERIVATIVE_FACTOR_IDS)
WINDOW_DAYS = 7
RATIO_MIN_DAYS = 6
_DAY_MS = 86_400_000
# metrics tuple: (oi_value_close, toptrader_ls_mean, long_short_mean, taker_ratio_mean)
_RATIOS = (("toptrader_ls_7d", 1), ("long_short_7d", 2), ("taker_ratio_7d", 3))

Panel = dict[str, dict[str, dict[str, float]]]


def _ts(d: date) -> str:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).isoformat()


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def _funding_7d(settlements: Sequence[tuple[int, float]], times: Sequence[int], day: date) -> float | None:
    end = _ms(day)
    start = end - WINDOW_DAYS * _DAY_MS
    window = settlements[bisect.bisect_left(times, start):bisect.bisect_left(times, end)]
    if {(t - start) // _DAY_MS for t, _ in window} != set(range(WINDOW_DAYS)):
        return None
    return sum(rate for _, rate in window)


def _metric_factors(rows: Mapping[str, tuple], day: date) -> dict[str, float]:
    out: dict[str, float] = {}
    first, last = rows.get((day - timedelta(days=WINDOW_DAYS + 1)).isoformat()), rows.get(
        (day - timedelta(days=1)).isoformat())
    if first and last and first[0] and last[0] and first[0] > 0 and last[0] > 0:
        out["oi_chg_7d"] = math.log(last[0] / first[0])
    week = [rows.get((day - timedelta(days=i)).isoformat()) for i in range(1, WINDOW_DAYS + 1)]
    for fid, col in _RATIOS:
        logs = [math.log(r[col]) for r in week if r and r[col] is not None and r[col] > 0]
        if len(logs) >= RATIO_MIN_DAYS:
            out[fid] = sum(logs) / len(logs)
    return out


def derivative_factors(members: Mapping[str, Sequence[str]], funding: Mapping[str, Sequence[tuple[int, float]]],
                       metrics: Mapping[str, Mapping[str, tuple]], *, days: Sequence[date]) -> Panel:
    """factor_id -> ts -> symbol -> value for the members of each day's month.

    ``funding``: symbol -> settlements ``(funding_time_ms, rate)`` sorted by time;
    ``metrics``: symbol -> day -> ``(oi_value_close, toptrader_ls_mean, long_short_mean, taker_ratio_mean)``.
    """
    out: Panel = {fid: {} for fid in DERIVATIVE_FACTOR_IDS}
    times = {sym: [t for t, _ in rows] for sym, rows in funding.items()}
    for day in days:
        ts = _ts(day)
        for sym in members.get(day.strftime("%Y-%m"), ()):
            values = _metric_factors(metrics.get(sym, {}), day)
            if sym in funding:
                f = _funding_7d(funding[sym], times[sym], day)
                if f is not None:
                    values["funding_7d"] = f
            for fid, v in values.items():
                out[fid].setdefault(ts, {})[sym] = v
    return out


def merge_panels(factors: Panel, extra: Panel, forwards: Mapping[str, Mapping[str, float]]) -> Panel:
    """``factors`` plus the ``extra`` values whose (ts, symbol) has a forward return in the panel."""
    out: Panel = {fid: by_ts for fid, by_ts in factors.items()}
    for fid, by_ts in extra.items():
        kept = {ts: {s: v for s, v in by_sym.items() if s in forwards.get(ts, {})} for ts, by_sym in by_ts.items()}
        out[fid] = {ts: by_sym for ts, by_sym in kept.items() if by_sym}
    return out
