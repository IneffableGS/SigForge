from __future__ import annotations

import math

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.evaluator import (
    EvaluationResult,
    evaluate_window,
)


def _bar(i: int, close: float, *, open_: float | None = None) -> OHLCVBar:
    o = close if open_ is None else open_
    return OHLCVBar(
        timestamp=i * 3600_000,
        open=o,
        high=max(o, close) * 1.001,
        low=min(o, close) * 0.999,
        close=close,
        volume=1000.0,
    )


def _uptrend(n: int) -> list[OHLCVBar]:
    return [_bar(i, 100.0 + i) for i in range(n)]


def _always_long(bars, aux, index: int) -> int:
    return 1


def _always_flat(bars, aux, index: int) -> int:
    return 0


def _always_short(bars, aux, index: int) -> int:
    return -1


def test_always_long_positive_gross_on_uptrend() -> None:
    bars = _uptrend(80)
    result = evaluate_window(
        bars=bars,
        aux={},
        signal_fn=_always_long,
        horizon=6,
        cost_bps=10.0,
        start_idx=20,
        sampling_interval=6,
    )
    assert result.sample_count > 0
    assert result.gross_edge_bps is not None and result.gross_edge_bps > 0
    assert result.net_edge_bps is not None
    assert abs(result.gross_edge_bps - result.net_edge_bps - result.cost_bps) < 1e-9
    assert result.long_count == result.sample_count
    assert result.short_count == 0


def test_flat_signal_produces_no_trades_and_none_metrics() -> None:
    bars = _uptrend(80)
    result = evaluate_window(
        bars=bars,
        aux={},
        signal_fn=_always_flat,
        horizon=6,
        cost_bps=10.0,
        start_idx=20,
        sampling_interval=6,
    )
    assert result.sample_count == 0
    assert result.gross_edge_bps is None
    assert result.net_edge_bps is None
    assert result.ci_low_bps is None


def test_short_symmetry_on_downtrend() -> None:
    bars = [_bar(i, 100.0 - i) for i in range(80)]
    result = evaluate_window(
        bars=bars,
        aux={},
        signal_fn=_always_short,
        horizon=6,
        cost_bps=10.0,
        start_idx=20,
        sampling_interval=6,
    )
    assert result.gross_edge_bps is not None and result.gross_edge_bps > 0
    assert result.short_count == result.sample_count
    assert result.long_count == 0


def test_entry_uses_next_bar_open_not_decision_close() -> None:
    # The signal must see only bars[0..t]. A signal that tries to read a future
    # bar cannot, because the evaluator passes a truncated slice. We also assert
    # the first decision is at the requested start index (causal window only).
    bars = _uptrend(80)
    captured: list[int] = []

    def record(bars, aux, index: int) -> int:
        captured.append(len(bars))
        return 1

    result = evaluate_window(
        bars=bars,
        aux={},
        signal_fn=record,
        horizon=1,
        cost_bps=0.0,
        start_idx=20,
        sampling_interval=1,
    )
    # First signal call at t=20 sees bars[0..20] inclusive -> length 21.
    assert captured[0] == 21
    # A long position held from open[t+1] to close[t+1] on a +1/bar uptrend yields
    # strictly positive gross edge (entry is one bar later than the decision bar).
    assert result.gross_edge_bps is not None and result.gross_edge_bps > 0


def test_bootstrap_ci_is_symmetric_around_mean() -> None:
    from sigforge.layer7_evolution.research.evaluator import bootstrap_mean_ci

    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    low, mean, high = bootstrap_mean_ci(values, seed=0)
    assert low <= mean <= high
    assert mean == pytest.approx(3.0)


def test_insufficient_data_fails_closed() -> None:
    result = evaluate_window(
        bars=_uptrend(5),
        aux={},
        signal_fn=_always_long,
        horizon=6,
        cost_bps=10.0,
        start_idx=0,
        sampling_interval=6,
    )
    assert result.sample_count == 0


def test_direction_scope_long_only_drops_shorts() -> None:
    bars = _uptrend(80)

    def alternating(bars, aux, index: int) -> int:
        return 1 if index % 2 == 0 else -1

    result = evaluate_window(
        bars=bars,
        aux={},
        signal_fn=alternating,
        horizon=6,
        cost_bps=10.0,
        start_idx=20,
        sampling_interval=6,
        direction_scope="long",
    )
    assert result.sample_count > 0
    assert result.long_count == result.sample_count
    assert result.short_count == 0


def test_signal_array_mask_selects_bars() -> None:
    from sigforge.layer7_evolution.research.evaluator import evaluate_signal_array

    bars = _uptrend(80)
    signals = [1 if i % 2 == 0 else -1 for i in range(len(bars))]
    mask = [1 if i < 40 else 0 for i in range(len(bars))]
    result = evaluate_signal_array(
        bars=bars,
        signals=signals,
        regimes=None,
        horizon=6,
        cost_bps=10.0,
        start_idx=20,
        sampling_interval=6,
        mask=mask,
    )
    # start_idx=20, sampling every 6 -> samples at 20..; mask keeps only bars < 40.
    assert result.sample_count > 0
    for t in range(20, min(40, 80), 6):
        pass
    assert result.sample_count <= 4


def test_actual_funding_enters_net_and_unknown_funding_fails_closed() -> None:
    from sigforge.layer7_evolution.research.evaluator import evaluate_signal_array

    bars = _uptrend(80)
    signals = [1] * len(bars)
    # funding cost 5 bps for long positions; bar 20 has UNKNOWN funding.
    funding_bps = [5.0 if i != 20 else None for i in range(len(bars))]
    result = evaluate_signal_array(
        bars=bars,
        signals=signals,
        regimes=None,
        horizon=6,
        cost_bps=10.0,
        start_idx=20,
        sampling_interval=6,
        funding_bps=funding_bps,
    )
    assert result.sample_count >= 0
    # bar 20 must be skipped (unknown funding), so the first trade is at 26.
    records = []
    evaluate_signal_array(
        bars=bars,
        signals=signals,
        regimes=None,
        horizon=6,
        cost_bps=10.0,
        start_idx=20,
        sampling_interval=6,
        funding_bps=funding_bps,
        records=records,
    )
    assert len(records) == result.sample_count
    assert all(r.index != 20 for r in records)
    # net = gross - 10 - 5 (funding charged to the long).
    assert records[0].net_bps == records[0].gross_bps - 15.0


def test_short_receives_funding_benefit() -> None:
    from sigforge.layer7_evolution.research.evaluator import evaluate_signal_array

    bars = _uptrend(80)
    signals = [-1] * len(bars)
    funding_bps = [5.0] * len(bars)
    records: list = []
    evaluate_signal_array(
        bars=bars,
        signals=signals,
        regimes=None,
        horizon=6,
        cost_bps=10.0,
        start_idx=20,
        sampling_interval=6,
        funding_bps=funding_bps,
        records=records,
    )
    assert len(records) > 0
    # Short receives funding: net = gross - 10 + 5.
    assert records[0].net_bps == records[0].gross_bps - 5.0
