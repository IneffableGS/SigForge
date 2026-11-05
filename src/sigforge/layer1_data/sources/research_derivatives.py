"""Derivatives data of the research universe (HG-UNIVERSE-DISCOVERY-1105 item 2, CHG-2026-11-023; data only).

Which Data Vision files the point-in-time members need, and the daily aggregation of the 5-minute
``metrics`` rows (``binance_vision.parse_metrics``). Only members are fetched, on the days they are members;
funding also for the month before membership (the 7-day factor lookback). Aggregation per symbol and UTC day:

- ``oi_value_close``      the last non-null ``sum_open_interest_value`` of the day (USDT);
- ``oi_value_mean``       its mean over the day's non-null prints;
- ``toptrader_ls_mean``   mean of ``sum_toptrader_long_short_ratio`` (top-trader position ratio);
- ``long_short_mean``     mean of ``count_long_short_ratio`` (account ratio);
- ``taker_ratio_mean``    mean of ``sum_taker_long_short_vol_ratio`` (taker buy / sell volume);
- ``rows``                5-minute rows in the file.

A missing print is never a zero; a day without rows gives no row.
"""
from __future__ import annotations

import json
import statistics
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta, timezone

PUBLICATION_LAG_DAYS = 2  # a Data Vision file appears within about a day of its period's end

SCHEMA = """
CREATE TABLE IF NOT EXISTS funding_rates (symbol TEXT, funding_time INTEGER, rate REAL, PRIMARY KEY (symbol, funding_time));
CREATE TABLE IF NOT EXISTS metrics_1d (
    symbol TEXT, day TEXT, oi_value_close REAL, oi_value_mean REAL, toptrader_ls_mean REAL,
    long_short_mean REAL, taker_ratio_mean REAL, rows INTEGER, PRIMARY KEY (symbol, day));
CREATE TABLE IF NOT EXISTS files (kind TEXT, symbol TEXT, period TEXT, sha256 TEXT, rows INTEGER, PRIMARY KEY (kind, symbol, period));
"""


def _previous_month(month: str) -> str:
    y, m = int(month[:4]), int(month[5:7])
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def funding_months(members: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    """symbol -> sorted months whose funding file is needed (member months and the month before each)."""
    out: dict[str, set[str]] = {}
    for month, syms in members.items():
        for s in syms:
            out.setdefault(s, set()).update((month, _previous_month(month)))
    return {s: sorted(ms) for s, ms in sorted(out.items())}


def rest_funding_months(need: Mapping[str, Sequence[str]], *, stored: Collection[tuple[str, str]],
                        missing_monthly: Collection[tuple[str, str]], tried_rest: Collection[tuple[str, str]],
                        last_full_month: str) -> list[tuple[str, str]]:
    """(symbol, month) to fetch from REST ``fundingRate``: every month without a stored monthly file from the last
    full month on (re-fetched each run until the file appears), and once each month whose monthly file is
    settled missing (Data Vision never published it)."""
    return [(s, m) for s, ms in need.items() for m in ms if (s, m) not in stored
            and (m >= last_full_month or ((s, m) in missing_monthly and (s, m) not in tried_rest))]


def metrics_days(members: Mapping[str, Sequence[str]], *, start: date, end: date,
                 have: set[tuple[str, str]]) -> list[tuple[str, str]]:
    """(symbol, day) member days in [start, end] without a stored file, sorted."""
    out = []
    day = start
    while day <= end:
        for s in members.get(day.strftime("%Y-%m"), ()):
            if (s, day.isoformat()) not in have:
                out.append((s, day.isoformat()))
        day += timedelta(days=1)
    return sorted(out)


def _mean(values: Iterable[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return statistics.fmean(present) if present else None


def aggregate_metrics_day(rows: Sequence[tuple], day: str) -> tuple | None:
    """``parse_metrics`` rows of one file -> one ``metrics_1d`` row (``None`` for an empty day)."""
    if not rows:
        return None
    ordered = sorted(rows, key=lambda r: r[1])
    oi_values = [r[3] for r in ordered if r[3] is not None]
    return (ordered[0][0], day, oi_values[-1] if oi_values else None, _mean(oi_values),
            _mean(r[5] for r in ordered), _mean(r[6] for r in ordered), _mean(r[7] for r in ordered), len(rows))


def _next_month(month: str) -> str:
    y, m = int(month[:4]), int(month[5:7])
    return f"{y + 1}-01" if m == 12 else f"{y}-{m + 1:02d}"


def month_bounds_ms(month: str) -> tuple[int, int]:
    """[first millisecond of ``month``, first millisecond of the next month) in UTC."""
    def ms(m: str) -> int:
        return int(datetime(int(m[:4]), int(m[5:7]), 1, tzinfo=timezone.utc).timestamp() * 1000)
    return ms(month), ms(_next_month(month))


def parse_rest_funding(body: bytes, symbol: str) -> list[tuple]:
    """``GET /fapi/v1/fundingRate`` JSON -> ``(symbol, funding_time_ms, rate)``; a blank rate is dropped."""
    return [(symbol, int(r["fundingTime"]), float(r["fundingRate"])) for r in json.loads(body)
            if r.get("fundingRate") not in (None, "")]


def is_settled(period: str, today: date) -> bool:
    """A file for ``period`` (``YYYY-MM-DD`` or ``YYYY-MM``) still missing now will not appear later."""
    if len(period) == 7:
        end = date.fromisoformat(f"{_next_month(period)}-01")
    else:
        end = date.fromisoformat(period) + timedelta(days=1)
    return end + timedelta(days=PUBLICATION_LAG_DAYS) <= today
