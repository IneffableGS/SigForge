"""Exploratory derivative factors from Binance Data Vision history (HG-EVOLVE-1103 D2).

Reads ``data/binance_vision/vision.db`` (5-minute USDT-M metrics, stored on the REST
timestamp convention, see ``layer1_data/sources/binance_vision.py``) and the funding
history in ``data/derivatives_history.db``; writes nothing. For research screens
only: these are not the frozen H-NEWINFO panel definitions
(``layer2_factor/derivative_panels.py``) and they feed no gate.

Point-in-time by construction: the factor at ``ts`` only reads metric rows with
``ts_ms <= ts - AVAILABILITY_LAG_MS`` (one 5-minute interval plus publication delay,
the taker ratio is published 1.5-2.5 min after its interval) and funding settled
strictly before ``ts``:

- ``vis_taker_ratio``          log of the mean taker buy/sell volume ratio over the window
- ``vis_oi_change``            log(open interest at the window end / at its start)
- ``vis_top_position_ratio``   newest top-trader long/short position ratio
- ``vis_global_account_ratio`` newest all-account long/short ratio
- ``vis_funding``              newest funding rate settled within the last 9 h
- ``vis_funding_7d``           sum of the funding rates settled in [ts - 7 d, ts) (newest within 9 h)
"""
from __future__ import annotations

import bisect
import json
import math
import sqlite3
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

AVAILABILITY_LAG_MS = 10 * 60_000
LEVEL_MAX_AGE_MS = 60 * 60_000
FUNDING_MAX_AGE_MS = 9 * 3_600_000
MIN_WINDOW_COVERAGE = 0.5
FUNDING_SUM_WINDOW_MS = 7 * 86_400_000
FACTOR_IDS = ("vis_taker_ratio", "vis_oi_change", "vis_top_position_ratio", "vis_global_account_ratio",
              "vis_funding", "vis_funding_7d")


def _pair(symbol: str) -> str:
    return symbol.replace("/", "").split(":")[0]


def build_vision_factors(
    vision_db: str | Path,
    derivatives_db: str | Path,
    *,
    timestamps: Sequence[str],
    window_hours: int,
    symbols: Sequence[str],
) -> dict[str, dict[str, dict[str, float]]]:
    """factor_id -> ts -> symbol -> value for the given ISO timestamps and panel symbols."""
    out: dict[str, dict[str, dict[str, float]]] = {f: {} for f in FACTOR_IDS}
    window_ms = window_hours * 3_600_000
    expected = window_ms // 300_000
    stamps = [(ts, int(datetime.fromisoformat(ts).timestamp() * 1000)) for ts in timestamps]
    with sqlite3.connect(f"file:{Path(vision_db).as_posix()}?mode=ro", uri=True) as vis, \
            sqlite3.connect(f"file:{Path(derivatives_db).as_posix()}?mode=ro", uri=True) as der:
        for symbol in symbols:
            rows = vis.execute(
                "SELECT ts_ms, sum_open_interest, sum_toptrader_long_short_ratio, count_long_short_ratio, "
                "sum_taker_long_short_vol_ratio FROM metrics_5m WHERE symbol = ? ORDER BY ts_ms",
                (_pair(symbol),)).fetchall()
            keys = [r[0] for r in rows]
            funding = [(int(t), float(json.loads(p)["fundingRate"])) for t, p in der.execute(
                "SELECT funding_time, payload FROM funding_rates WHERE symbol = ? ORDER BY funding_time",
                (_pair(symbol),))]
            f_keys = [t for t, _ in funding]
            for ts, t in stamps:
                end = bisect.bisect_right(keys, t - AVAILABILITY_LAG_MS)
                start = bisect.bisect_left(keys, t - window_ms)
                window = rows[start:end]
                if window and t - window[-1][0] - AVAILABILITY_LAG_MS <= LEVEL_MAX_AGE_MS:
                    last = window[-1]
                    if last[2] is not None:
                        out["vis_top_position_ratio"].setdefault(ts, {})[symbol] = float(last[2])
                    if last[3] is not None:
                        out["vis_global_account_ratio"].setdefault(ts, {})[symbol] = float(last[3])
                if len(window) >= MIN_WINDOW_COVERAGE * expected:
                    taker = [r[4] for r in window if r[4] is not None and r[4] > 0]
                    if len(taker) >= MIN_WINDOW_COVERAGE * expected:
                        out["vis_taker_ratio"].setdefault(ts, {})[symbol] = math.log(sum(taker) / len(taker))
                    oi = [r[1] for r in window if r[1] is not None and r[1] > 0]
                    if len(oi) >= 2:
                        out["vis_oi_change"].setdefault(ts, {})[symbol] = math.log(oi[-1] / oi[0])
                i = bisect.bisect_left(f_keys, t)  # settled strictly before ts
                if i and t - f_keys[i - 1] <= FUNDING_MAX_AGE_MS:
                    out["vis_funding"].setdefault(ts, {})[symbol] = funding[i - 1][1]
                    j = bisect.bisect_left(f_keys, t - FUNDING_SUM_WINDOW_MS)
                    out["vis_funding_7d"].setdefault(ts, {})[symbol] = sum(r for _, r in funding[j:i])
    return out
