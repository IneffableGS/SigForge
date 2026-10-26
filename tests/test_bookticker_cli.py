"""bookTicker collector CLI helpers (bounded-run + seal-day guards)."""

from __future__ import annotations

import sys
from datetime import datetime, timezone

import pytest

from sigforge.layer1_data.sources.bookticker.cli import (
    _is_sealable_day,
    _resolve_max_seconds,
    main,
)


def test_explicit_max_seconds_wins() -> None:
    assert _resolve_max_seconds(120.0, 7) == 120.0


def test_days_become_seconds_bound() -> None:
    assert _resolve_max_seconds(None, 7) == 7 * 86400.0
    assert _resolve_max_seconds(None, 1) == 86400.0


def test_zero_days_means_unbounded() -> None:
    assert _resolve_max_seconds(None, 0) is None
    assert _resolve_max_seconds(None, None) is None


def test_seal_rejects_today_and_future() -> None:
    now = datetime(2026, 8, 22, tzinfo=timezone.utc)
    yesterday = datetime(2026, 8, 21, tzinfo=timezone.utc)
    today = datetime(2026, 8, 22, tzinfo=timezone.utc)
    tomorrow = datetime(2026, 8, 23, tzinfo=timezone.utc)
    assert _is_sealable_day(yesterday, now=now) is True
    assert _is_sealable_day(today, now=now) is False
    assert _is_sealable_day(tomorrow, now=now) is False


def test_audit_points_to_the_research_module(monkeypatch, capsys, tmp_path) -> None:
    # The spike audit moved to layer7 so the data layer does not import research code.
    monkeypatch.setattr(sys, "argv", ["bookticker", "audit", "--root", str(tmp_path), "--start", "2026-08-01",
                                      "--end", "2026-08-07", "--out", str(tmp_path / "r.json")])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2
    assert "sigforge.layer7_evolution.research.bookticker_spike_audit" in capsys.readouterr().err
    assert not (tmp_path / "r.json").exists()
