"""Minimal TDD checks for the frozen LIQX signal construction."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve()
REPO = ROOT.parents[3]
sys.path.insert(0, str(REPO / "src"))

from sigforge.layer1_data.models import OHLCVBar  # noqa: E402

from discovery_runner import build_volume_signals, trailing_volume_mean  # noqa: E402


def _bars(volumes: list[float]) -> list[OHLCVBar]:
    ts = [1_700_000_000_000 + 14_400_000 * i for i in range(len(volumes))]
    return [
        OHLCVBar(timestamp=t, open=100.0, high=100.0, low=100.0, close=100.0, volume=v)
        for t, v in zip(ts, volumes)
    ]


def test_trailing_volume_is_causal():
    vols = [float(i + 1) for i in range(30)]
    series = trailing_volume_mean(vols, k=12)
    assert series[11] is None  # insufficient history
    assert series[12] is not None
    series2 = trailing_volume_mean(vols + [9999.0], k=12)
    assert series2[12] == series[12]  # future bars must not change past values


def test_volume_signal_direction():
    low = [10.0] * 40
    high = [5000.0] * 40
    bars = {"A/USDT": _bars(low), "B/USDT": _bars(high)}
    signals, skipped = build_volume_signals(bars, k=12, top_n=1)
    assert skipped == 12  # t=0..11 insufficient history -> fail-closed
    t = 30
    assert signals["A/USDT"][t] == 1  # low volume -> long
    assert signals["B/USDT"][t] == -1  # high volume -> short
