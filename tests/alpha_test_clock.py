"""Deterministic clock for Layer7 alpha freshness fixtures (test-only helper).

``resolve_measured_edge`` and ``validate_alpha_evidence`` read freshness from
``datetime.now(timezone.utc)`` and expose no injectable clock. Fixtures that
hardcode a calendar date therefore rot: a record stamped ``2026-08-10`` sits
inside its 30-day window today and silently outside it later, so a passing
test turns red with no production behaviour change.

These tests pin one explicit instant (``TEST_NOW``) and build every timestamp
relative to it, and ``freeze_alpha_clock`` points the production resolvers at
the same instant. The freshness/staleness contract stays exercised, but
deterministically, whatever the real calendar says.
"""

from __future__ import annotations

import importlib
from datetime import datetime, timedelta, timezone
from typing import Any

# Fixed instant used as "now" by alpha freshness fixtures.
TEST_NOW = datetime(2030, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
TEST_NOW_ISO = TEST_NOW.isoformat()

# Production resolvers that read the wall clock directly (no injectable now).
_CLOCK_MODULES = (
    "sigforge.layer7_evolution.alpha.measured_edge",
    "sigforge.layer7_evolution.alpha.evidence_validation",
)


class _FrozenDatetime(datetime):
    """``datetime`` whose ``now()`` is pinned to ``TEST_NOW``."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        if tz is None:
            return TEST_NOW.replace(tzinfo=None)
        return TEST_NOW.astimezone(tz)


def iso_before(
    *,
    days: float = 0.0,
    hours: float = 0.0,
    minutes: float = 0.0,
) -> str:
    """ISO-8601 UTC timestamp that long before ``TEST_NOW``."""
    return (
        TEST_NOW - timedelta(days=days, hours=hours, minutes=minutes)
    ).isoformat()


def freeze_alpha_clock(monkeypatch: Any) -> None:
    """Pin ``datetime.now`` in the alpha freshness resolvers to ``TEST_NOW``."""
    for name in _CLOCK_MODULES:
        module = importlib.import_module(name)
        monkeypatch.setattr(module, "datetime", _FrozenDatetime)
