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
