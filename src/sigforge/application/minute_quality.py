"""Source and field QA in the fixed development interval. No prices leave SQL.

A present timestamp is not necessarily a usable minute. This is a diagnostic
for the files in the local store, never a rule for picking surviving assets.
"""
from __future__ import annotations

import calendar
import hashlib
import math
import re
from pathlib import Path

import numpy as np

from sigforge.indicators.bar_integrity import check_open_times, classify_utc_buckets
from sigforge.layer1_data.sources.vision_minute_klines import MINUTE_MS, STORE, months

from .settlement_coverage import END_MS, START_MS, _date, _digest, _RESERVED_MS, _snapshot

# Same strict positive turnover requirement as market_snapshot.as_of plus
# eligible_universe. Taker data are separate and never required for price.
_QUERY = """
SELECT ts, typeof(ts)='integer',
       CASE WHEN low>0 AND high<:infinity AND low<=open AND open<=high
                 AND low<=close AND close<=high THEN 0 ELSE 1 END
     + CASE WHEN volume>=0 AND volume<:infinity THEN 0 ELSE 2 END
     + CASE WHEN quote_volume>0 AND quote_volume<:infinity THEN 0 ELSE 4 END
     + CASE WHEN volume=0 THEN 8 ELSE 0 END
     + CASE WHEN taker_buy_volume>=0 AND taker_buy_volume<=volume
                 AND taker_buy_volume<:infinity THEN 0 ELSE 16 END
     + CASE WHEN taker_buy_volume IS NULL THEN 32 ELSE 0 END
FROM klines_1m WHERE symbol=:name AND ts>=:start AND ts<:end ORDER BY ts
"""
_DTYPE = np.dtype([("ts", "<i8"), ("integer_time", "u1"), ("flags", "u1")])
_COUNTS = ("observed", "missing_minutes", "invalid_price", "invalid_base", "invalid_quote",
           "zero_volume", "invalid_taker", "missing_taker", "usable_minutes")
_GRIDS = {"15m": 15, "1h": 60, "4h": 240, "1d": 1440}


def _manifest_status(records, periods):
    seen = set()
    for period, digest, count, stored, malformed in records:
        if (period not in periods or period in seen or not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-fA-F]{64}", digest)
                or any(type(x) is not int for x in (count, stored, malformed))
                or count != calendar.monthrange(*map(int, period.split("-")))[1]*1440
                or count != stored or malformed):
            return "INVALID"
        seen.add(period)
    return "DECLARED" if seen == set(periods) else "INCOMPLETE"


def minute_quality(data_root: Path) -> dict:
    if not START_MS < END_MS < _RESERVED_MS:
        raise ValueError("OUTSIDE_DEVELOPMENT_WINDOW")
    first, last = _date(START_MS)[:7], _date(END_MS-1)[:7]
    periods = months(first, last)
    expected = (END_MS-START_MS)//MINUTE_MS
    symbols = {}
    with _snapshot(data_root / "research/studies" / STORE) as db:
        query = _QUERY
        if not any(row[1] == "taker_buy_volume" for row in db.execute("PRAGMA table_info(klines_1m)")):
            query = query.replace("taker_buy_volume", "NULL")
        declarations = {}
        for symbol, *entry in db.execute(
            """SELECT symbol,period,sha256,rows,stored,malformed FROM files
               WHERE period>=? AND period<=? AND length(period)=7 ORDER BY symbol,period""", (first, last),
        ):
            declarations.setdefault(symbol, []).append(entry)
        if not declarations:
            raise ValueError("NO_MINUTE_SOURCES")
        for name, records in declarations.items():
            rows = np.fromiter(db.execute(query, dict(name=name, start=START_MS, end=END_MS,
                                                      infinity=math.inf)), dtype=_DTYPE)
            if not np.all(rows["integer_time"]):
                raise ValueError("INVALID_MINUTE_STAMP")
            check_open_times(rows["ts"], MINUTE_MS)
            flags = rows["flags"]
            usable = rows["ts"][(flags & 15) == 0]
            # Count all failures but bound the exported timestamps even on a corrupt source.
            excluded = rows["ts"][(flags & 15) != 0]
            complete = {label: classify_utc_buckets(usable, MINUTE_MS, minutes*MINUTE_MS)["COMPLETE_BUCKETS"]
                        for label, minutes in _GRIDS.items()}
            symbols[name] = {
                "observed": len(rows), "missing_minutes": expected - len(rows),
                "invalid_price": int(np.count_nonzero(flags & 1)),
                "invalid_base": int(np.count_nonzero(flags & 2)),
                "invalid_quote": int(np.count_nonzero(flags & 4)),
                "zero_volume": int(np.count_nonzero(flags & 8)),
                "invalid_taker": int(np.count_nonzero(flags & 16)),
                "missing_taker": int(np.count_nonzero(flags & 32)),
                "first_excluded_open_ms": excluded[:4].tolist(),
                "usable_minutes": len(usable), "complete_buckets": complete,
                "manifest": _manifest_status(records, periods), "months": len(records),
                "manifest_sha256": _digest(records),
                "clock_flags_sha256": hashlib.sha256(rows).hexdigest(),
            }
    return {
        "schema": "cs_mapt_minute_quality/1", "window_utc": [_date(START_MS), _date(END_MS)],
        "scope": "MONTHLY_MANIFEST_COHORT", "source": "research/studies/minute_klines.db",
        "event_time": "UTC_OPEN_MS", "available_at": "NOT_OBSERVED", "market": "USD-M",
        "holdout_read": False, "returns_computed": False, "authorizes_orders": False,
        "execution": "BLOCKED", "expected_minutes_per_symbol": expected,
        "manifest_verification": "LOCAL_DECLARATIONS_ONLY", "symbols": symbols,
        "totals": {key: sum(row[key] for row in symbols.values()) for key in _COUNTS},
        "complete_buckets": {g: sum(row["complete_buckets"][g] for row in symbols.values()) for g in _GRIDS},
        "metadata_sha256": _digest(symbols),
    }
