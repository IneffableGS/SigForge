"""measure_execution_cost: windowed per-decision simulation == whole-series simulation."""

from __future__ import annotations

import importlib.util
import random
from pathlib import Path

from sigforge.application.quote_fill_model import FeeSchedule, Quote

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "measure_execution_cost", ROOT / "scripts" / "research" / "measure_execution_cost.py"
)
mec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mec)


def _quotes(seed: int, seconds: int = 6 * 3600) -> list[Quote]:
    """Random-walk quotes with collector-like gaps (short drops and a few long outages)."""
    rng = random.Random(seed)
    out, mid, t = [], 100.0, 1_700_000_000
    while t < 1_700_000_000 + seconds:
        if rng.random() < 0.002:
            t += rng.randint(30, 1800)  # outage
        elif rng.random() < 0.05:
            t += rng.randint(2, 6)  # short drop
        mid *= 1 + rng.gauss(0, 2e-4)
        half = mid * rng.uniform(0.5e-4, 3e-4)
        qty = rng.choice([5.0, 50.0, 500.0])
        out.append(Quote(ts_s=t, bid=mid - half, bid_qty=qty, ask=mid + half, ask_qty=qty, high=None, low=None))
        t += 1
    return out


def test_windowed_measurement_matches_whole_series() -> None:
    fees = FeeSchedule(maker_bps=2.0, taker_bps=5.0)
    for seed in (1, 2, 3):
        quotes = _quotes(seed)
        kw = dict(every_s=120, hold_s=300, notional=1000.0, max_stale_s=3, fees=fees)
        fast = mec.measure_symbol("X", quotes, windowed=True, **kw)
        slow = mec.measure_symbol("X", quotes, windowed=False, **kw)
        assert fast["costs"] == slow["costs"]
        assert fast["fees_bps"] == slow["fees_bps"]
        assert fast["thin"] == slow["thin"]
        # a fill that falls outside the fresh window is counted stale instead of
        # completing-then-filtered: the total of skipped samples is the same
        assert fast["stale"] + fast["unfilled"] == slow["stale"] + slow["unfilled"]
        assert len(fast["costs"]) >= 20


def test_empty_symbol_has_no_samples() -> None:
    m = mec.measure_symbol("X", [], every_s=600, hold_s=300, notional=1000.0, max_stale_s=3, fees=FeeSchedule())
    assert m["costs"] == [] and m["stale"] == 0
