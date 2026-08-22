"""Forward self-collection daily check helpers (liveness + sealed-day)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.layer1_data.sources.bookticker.forward_check import (
    liveness_state,
    new_sealed_days,
)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def test_liveness_fresh_running() -> None:
    base = datetime(2026, 8, 22, 12, 0, 0, tzinfo=timezone.utc)
    hb = {"running": True, "ts": base.isoformat()}
    assert liveness_state(hb, now_ms=_ms(base + timedelta(seconds=5))) == "RUNNING"


def test_liveness_stale_running() -> None:
    base = datetime(2026, 8, 22, 12, 0, 0, tzinfo=timezone.utc)
    hb = {"running": True, "ts": base.isoformat()}
    assert liveness_state(
        hb, now_ms=_ms(base + timedelta(seconds=60))
    ) == "STALE"


def test_liveness_stopped_and_missing() -> None:
    base = datetime(2026, 8, 22, 12, 0, 0, tzinfo=timezone.utc)
    hb = {"running": False, "ts": base.isoformat()}
    assert liveness_state(hb, now_ms=_ms(base)) == "STOPPED"
    assert liveness_state(None, now_ms=_ms(base)) == "NOT_RUNNING"


def test_new_sealed_days_detection() -> None:
    current = {
        "2026-08-21": {"sealed": True},
        "2026-08-22": {"sealed": True},
    }
    assert new_sealed_days(current, previous_sealed={"2026-08-21"}) == [
        "2026-08-22"
    ]
    assert new_sealed_days(current, previous_sealed={"2026-08-21", "2026-08-22"}) == []
