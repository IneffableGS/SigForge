"""Point-in-time daily price factors on a membership schedule (07 DP-5; research only).

``members`` maps "YYYY-MM" to the symbols of that month (``layer0_universe.pit_membership``
or a fixed list) and ``closes`` maps symbol -> {day start ISO -> daily close}. A day
``ts`` (the bar start) is scored for a member with the bars before it only:

- ``ret_1d`` / ``ret_7d`` / ``ret_28d``  close(ts-1d) / close(ts-(1+k)d) - 1
- ``vol_28d``                           sample stdev of the 28 daily log returns ending at ts-1d

and the forward return is the bar starting at ``ts``: close(ts) / close(ts-1d) - 1, the
v2 panel convention. Missing bars are never filled; the symbol is skipped that day.
"""
from __future__ import annotations

import math
import statistics
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta

FACTOR_IDS = ("ret_1d", "ret_7d", "ret_28d", "vol_28d")
_DAY = timedelta(days=1)


def build_pit_price_factors(
    members: Mapping[str, Sequence[str]],
    closes: Mapping[str, Mapping[str, float]],
    *,
    start: str,
    end: str,
) -> tuple[dict[str, dict[str, dict[str, float]]], dict[str, dict[str, float]]]:
    """(factor_id -> ts -> symbol -> value, ts -> symbol -> forward return) for days in [start, end]."""
    factors: dict[str, dict[str, dict[str, float]]] = {f: {} for f in FACTOR_IDS}
    forwards: dict[str, dict[str, float]] = {}
    day, last = datetime.fromisoformat(start), datetime.fromisoformat(end)
    while day <= last:
        ts = day.isoformat()
        back = [(day - k * _DAY).isoformat() for k in range(30)]  # back[k] = day - k days
        for sym in members.get(day.strftime("%Y-%m"), []):
            c = closes.get(sym, {})
            if ts not in c or back[1] not in c or back[2] not in c:
                continue
            forwards.setdefault(ts, {})[sym] = c[ts] / c[back[1]] - 1
            factors["ret_1d"].setdefault(ts, {})[sym] = c[back[1]] / c[back[2]] - 1
            if back[8] in c:
                factors["ret_7d"].setdefault(ts, {})[sym] = c[back[1]] / c[back[8]] - 1
            if all(b in c for b in back[1:30]):
                factors["ret_28d"].setdefault(ts, {})[sym] = c[back[1]] / c[back[29]] - 1
                logs = [math.log(c[back[k]] / c[back[k + 1]]) for k in range(1, 29)]
                factors["vol_28d"].setdefault(ts, {})[sym] = statistics.stdev(logs)
        day += _DAY
    return factors, forwards
