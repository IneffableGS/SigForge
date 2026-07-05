from __future__ import annotations

from sigforge.layer2_factor.neutralize import neutralize_against_benchmark
from sigforge.layer2_factor.research import _decay_flag
from sigforge.layer2_forecast.training.purged_cv import purged_train_end, walkforward_oos_indices


def test_purged_train_end():
    assert purged_train_end(100, purge_gap=5, embargo_pct=0.0, total_rows=200) == 95


def test_walkforward_oos_indices_with_purge():
    pairs = walkforward_oos_indices(120, min_train_samples=60, step=10, purge_gap=3)
    assert pairs
    train_end, test_i = pairs[0]
    assert test_i == 70
    assert train_end == 67


def test_neutralize_against_benchmark():
    factor = {"A": 1.0, "B": 2.0, "C": 3.0}
    bench = {"A": 1.0, "B": 2.0, "C": 3.0}
    out = neutralize_against_benchmark(factor, bench)
    assert len(out) == 3
    assert abs(sum(out.values())) < 1e-6


def test_decay_flag_labels():
    assert _decay_flag(-0.05, -0.03) == "halt"
    assert _decay_flag(-0.02, -0.03) == "warning"
    assert _decay_flag(0.01, -0.03) == "healthy"
