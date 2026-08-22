"""bookTicker collector CLI helpers (bounded-run resolution)."""

from __future__ import annotations

from sigforge.layer1_data.sources.bookticker.cli import _resolve_max_seconds


def test_explicit_max_seconds_wins() -> None:
    assert _resolve_max_seconds(120.0, 7) == 120.0


def test_days_become_seconds_bound() -> None:
    assert _resolve_max_seconds(None, 7) == 7 * 86400.0
    assert _resolve_max_seconds(None, 1) == 86400.0


def test_zero_days_means_unbounded() -> None:
    assert _resolve_max_seconds(None, 0) is None
    assert _resolve_max_seconds(None, None) is None
