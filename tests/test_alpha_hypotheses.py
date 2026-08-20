from __future__ import annotations

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.hypotheses import (
    build_builtin_registry,
    builtin_hypotheses,
    funding_contrarian_signal,
    mean_reversion_signal,
    momentum_signal,
    regime_momentum_signal,
    volatility_breakout_signal,
)


def _bar(i: int, close: float) -> OHLCVBar:
    return OHLCVBar(
        timestamp=i * 3600_000,
        open=close,
        high=close * 1.001,
        low=close * 0.999,
        close=close,
        volume=1000.0,
    )


def _series(values: list[float]) -> list[OHLCVBar]:
    return [_bar(i, v) for i, v in enumerate(values)]


def test_momentum_signal_long_short_flat() -> None:
    up = _series([100.0 + i for i in range(30)])
    down = _series([100.0 - i for i in range(30)])
    flat = _series([100.0] * 30)
    assert momentum_signal(up, {}, len(up) - 1) == 1
    assert momentum_signal(down, {}, len(down) - 1) == -1
    assert momentum_signal(flat, {}, len(flat) - 1) == 0


def test_mean_reversion_signal_extremes() -> None:
    # Persistently rising -> RSI near 100 -> overbought -> short.
    up = _series([100.0 + i for i in range(40)])
    assert mean_reversion_signal(up, {}, len(up) - 1) == -1
    # Persistently falling -> RSI near 0 -> oversold -> long.
    down = _series([100.0 - i for i in range(40)])
    assert mean_reversion_signal(down, {}, len(down) - 1) == 1


def test_volatility_breakout_signal_breaks() -> None:
    bars = _series([100.0] * 25)
    # Break above prior 20-bar high.
    bars.append(_bar(25, 105.0))
    assert volatility_breakout_signal(bars, {}, len(bars) - 1) == 1
    bars[-1] = _bar(25, 95.0)
    assert volatility_breakout_signal(bars, {}, len(bars) - 1) == -1


def test_regime_momentum_is_flat_when_not_trending() -> None:
    # 30 flat bars -> ranging regime -> signal flat even though momentum ~0.
    bars = _series([100.0] * 30)
    assert regime_momentum_signal(bars, {}, len(bars) - 1) == 0


def test_funding_contrarian_signal() -> None:
    bars = _series([100.0] * 5)
    aux = {"funding": [-0.001, 0.0, 0.001, 0.0, -0.001]}
    assert funding_contrarian_signal(bars, aux, 0) == 1
    assert funding_contrarian_signal(bars, aux, 2) == -1
    assert funding_contrarian_signal(bars, {}, 0) == 0


def test_builtin_hypotheses_all_valid_and_registered() -> None:
    registry = build_builtin_registry()
    pairs = builtin_hypotheses()
    assert len(pairs) == 5
    assert len(registry.all()) == 5
    for hypothesis, _ in pairs:
        ok, reasons = hypothesis.validate()
        assert ok is True, (hypothesis.hypothesis_id, reasons)
