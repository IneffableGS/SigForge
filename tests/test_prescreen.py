from __future__ import annotations

from sigforge.application.alerts.prescreen import lite_prescreen_passes
from sigforge.layer1_data.models import OHLCVBar


def _bars(n: int, *, price: float = 100.0) -> list[OHLCVBar]:
    base_ts = 1_700_000_000_000
    return [
        OHLCVBar(
            timestamp=base_ts + i * 3_600_000,
            open=price,
            high=price + 1,
            low=price - 1,
            close=price,
            volume=1000.0,
        )
        for i in range(n)
    ]


def test_lite_prescreen_passes_long_signal(monkeypatch):
    monkeypatch.setattr(
        "sigforge.application.alerts.prescreen.compute_indicators",
        lambda _: {"price": 110.0, "ma20": 100.0, "rsi": 55.0},
    )
    assert lite_prescreen_passes(_bars(35), min_bars=30) is True


def test_lite_prescreen_passes_short_signal(monkeypatch):
    monkeypatch.setattr(
        "sigforge.application.alerts.prescreen.compute_indicators",
        lambda _: {"price": 90.0, "ma20": 100.0, "rsi": 45.0},
    )
    assert lite_prescreen_passes(_bars(35), min_bars=30) is True


def test_lite_prescreen_blocks_neutral(monkeypatch):
    monkeypatch.setattr(
        "sigforge.application.alerts.prescreen.compute_indicators",
        lambda _: {"price": 100.0, "ma20": 100.0, "rsi": 50.0},
    )
    assert lite_prescreen_passes(_bars(35), min_bars=30) is False


def test_lite_prescreen_short_bars_falls_through():
    assert lite_prescreen_passes(_bars(5), min_bars=30) is True
