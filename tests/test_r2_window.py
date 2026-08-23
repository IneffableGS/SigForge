"""R2 certification window (human-approved 2026-08-22 redefinition)."""

from __future__ import annotations

from datetime import datetime, timezone

from sigforge.layer7_evolution.research.r2_window import (
    R2_OOS_START_MS,
    R2_WINDOW_END_MS,
    R2_WINDOW_LABEL,
    R2_WINDOW_START_MS,
    r2_window_days,
)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def test_window_bounds() -> None:
    start = datetime(2023, 6, 1, tzinfo=timezone.utc)
    end_inclusive = datetime(2024, 3, 29, 23, 59, 59, 999000, tzinfo=timezone.utc)
    assert R2_WINDOW_START_MS == _ms(start)
    assert R2_WINDOW_END_MS == _ms(end_inclusive)
    assert R2_WINDOW_LABEL == "2023-06-01..2024-03-29"


def test_window_day_count_303() -> None:
    assert r2_window_days() == 303


def test_oos_start_within_window() -> None:
    oos = datetime(2024, 1, 1, tzinfo=timezone.utc)
    assert R2_OOS_START_MS == _ms(oos)
    assert R2_WINDOW_START_MS <= R2_OOS_START_MS <= R2_WINDOW_END_MS
