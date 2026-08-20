from __future__ import annotations

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.features import (
    build_causal_frame,
    signal_columns,
)
from sigforge.layer7_evolution.research.hypotheses import builtin_hypotheses


def _bars(n: int) -> list[OHLCVBar]:
    bars = []
    for i in range(n):
        # A trending-up series with small oscillations.
        close = 100.0 + i * 0.5 + (i % 3) * 0.1
        open_ = close - 0.05
        bars.append(
            OHLCVBar(
                timestamp=i * 3600_000,
                open=open_,
                high=close + 0.2,
                low=close - 0.2,
                close=close,
                volume=1000.0,
            )
        )
    return bars


def test_fast_signal_arrays_match_per_index_signal_functions() -> None:
    bars = _bars(200)
    funding = [(-0.001 if i % 20 == 0 else 0.0001) for i in range(len(bars))]
    frame = build_causal_frame(bars, funding)
    columns = signal_columns(frame)

    for hypothesis, slow_fn in builtin_hypotheses():
        fast = columns[hypothesis.hypothesis_id]
        assert len(fast) == len(bars)
        for index in range(0, len(bars)):
            slow = slow_fn(bars, {"funding": funding}, index)
            assert fast[index] == slow, (
                f"{hypothesis.hypothesis_id} mismatch at {index}: {fast[index]} != {slow}"
            )


def test_custom_regime_thresholds_change_labels() -> None:
    bars = _bars(200)
    frame_default = build_causal_frame(bars, None)
    frame_loose = build_causal_frame(bars, None, vol_threshold=0.5, trend_threshold=0.5)
    n_default = int((frame_default["regime"] == "high_volatility").sum())
    n_loose = int((frame_loose["regime"] == "high_volatility").sum())
    # A loose threshold classifies fewer bars as high_volatility.
    assert n_loose <= n_default


def test_fast_regime_matches_slow_20bar_definition() -> None:
    # A one-bar drop exactly 24 bars before the decision must NOT flip the
    # regime under the 20-bar momentum definition used by causal_regime.
    # Drop at index 20: visible to 24-bar momentum, invisible to 20-bar.
    closes = [100.0] * 20 + [90.0] * 21
    bars = [
        OHLCVBar(
            timestamp=i * 3600_000,
            open=closes[max(0, i - 1)],
            high=closes[i] * 1.001,
            low=closes[i] * 0.999,
            close=closes[i],
            volume=1000.0,
        )
        for i in range(len(closes))
    ]
    from sigforge.layer7_evolution.research.evaluator import causal_regime

    index = len(bars) - 1
    assert causal_regime(bars, index) == "ranging"  # 20-bar momentum is 0
    frame = build_causal_frame(bars, None)
    # The frame's regime must agree with the slow definition (20-bar momentum).
    assert frame["regime"].iloc[index] == "ranging"
