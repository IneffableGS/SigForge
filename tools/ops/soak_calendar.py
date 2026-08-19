"""Soak calendar helpers."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

# New production-closure soak on the isolated data/soak_demo runtime.
# Day 0 is the date the canonical Demo order lifecycle was verified.
SOAK_DAY0_LOCAL = datetime(2026, 8, 19, 0, 0, 0)
SOAK_DAY14_LOCAL = datetime(2026, 9, 2, 0, 0, 0)
TZ_SHANGHAI = ZoneInfo("Asia/Shanghai")

DRILL_DAYS = {3: date(2026, 8, 22), 7: date(2026, 8, 26), 12: date(2026, 8, 31)}


def soak_day_number(now: datetime | None = None) -> int:
    now = now or datetime.now(TZ_SHANGHAI).replace(tzinfo=None)
    return max(0, (now.date() - SOAK_DAY0_LOCAL.date()).days)


def continuous_running_days(now: datetime | None = None) -> int:
    return soak_day_number(now)


def days_to_day14(now: datetime | None = None) -> int:
    now = now or datetime.now(TZ_SHANGHAI).replace(tzinfo=None)
    return (SOAK_DAY14_LOCAL.date() - now.date()).days


def is_drill_day(now: datetime | None = None) -> int | None:
    now = now or datetime.now(TZ_SHANGHAI).replace(tzinfo=None)
    for day_n, d in DRILL_DAYS.items():
        if now.date() == d:
            return day_n
    return None
