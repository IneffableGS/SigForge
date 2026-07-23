"""Soak calendar helpers."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

# Must match docs/ops/native-soak-14d-ops.md
SOAK_DAY0_LOCAL = datetime(2026, 7, 22, 23, 29, 14)
SOAK_DAY14_LOCAL = datetime(2026, 8, 5, 23, 29, 14)
TZ_SHANGHAI = ZoneInfo("Asia/Shanghai")

DRILL_DAYS = {3: date(2026, 7, 25), 7: date(2026, 7, 29), 12: date(2026, 8, 3)}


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
