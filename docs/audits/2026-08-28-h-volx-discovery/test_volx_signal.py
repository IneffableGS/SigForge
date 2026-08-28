"""Minimal TDD checks for the frozen VOLX signal construction."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve()
REPO = ROOT.parents[3]
sys.path.insert(0, str(REPO / "src"))

from sigforge.layer1_data.models import OHLCVBar  # noqa: E402

from discovery_runner import build_vol_signals, realized_vol_series  # noqa: E402


def _bars(closes: list[float]) -> list[OHLCVBar]:
    ts = [1_700_000_000_000 + 14_400_000 * i for i in range(len(closes))]
    return [
        OHLCVBar(timestamp=t, open=c, high=c, low=c, close=c, volume=1.0)
        for t, c in zip(ts, closes)
    ]


def test_realized_vol_is_causal():
    closes = [100.0 + i for i in range(30)]
    series = realized_vol_series(closes, k=12)
    assert series[11] is None  # insufficient history (needs 12 returns)
    assert series[12] is not None
    # Adding future bars must not change past values.
    series2 = realized_vol_series(closes + [200.0, 50.0], k=12)
    assert series2[12] == series[12]


def test_vol_signal_direction_and_ties():
    # Two symbols with distinct vol -> low-vol long, high-vol short at valid t.
    low = [100.0 + (0.01 * (i % 2)) for i in range(40)]
    high = [100.0 + (5.0 * (i % 2)) for i in range(40)]
    bars = {"A/USDT": _bars(low), "B/USDT": _bars(high)}
    signals, skipped = build_vol_signals(bars, k=12, top_n=1)
    assert skipped == 12  # t=0..11 insufficient history -> fail-closed skip
    t = 30
    assert signals["A/USDT"][t] == 1  # low vol -> long
    assert signals["B/USDT"][t] == -1  # high vol -> short
