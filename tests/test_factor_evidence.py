import numpy as np
import pytest

from sigforge.indicators.series import DAY_MS
from sigforge.layer2_factor.multiscale_research import evaluate_cross_section
from sigforge.layer7_evolution.research.factor_evidence import factor_decay


def test_shared_clock_sample_icir_and_missing_middle_is_not_compressed():
    rng = np.random.default_rng(42)
    x = {str(i): i for i in range(12)}
    history = {h: {i * DAY_MS: evaluate_cross_section(x, dict(zip(x, rng.normal(size=12), strict=True)))
                   for i in range(28)} for h in (24, 72, 168)}
    stats = factor_decay(history)
    one = stats["horizons_hours"][24]["ic"]
    values = [r.ic for r in history[24].values()]
    assert one["icir"] == pytest.approx(np.mean(values) / np.std(values, ddof=1))
    assert one["lag1"] == pytest.approx(np.corrcoef(values[:-1], values[1:])[0, 1])
    assert stats["n_full_blocks"] == 4 and len(one["mean_ci95"]) == 2
    assert stats == factor_decay(history)
    del history[168][7 * DAY_MS]
    gaps = factor_decay(history)
    assert not gaps["contiguous"] and len(gaps["common_days"]) == 27
    for row in gaps["horizons_hours"].values():
        assert row["rank_ic"]["n_days"] == 27
        assert row["ic"]["mean_ci95"] is row["ic"]["lag1"] is None
    with pytest.raises(ValueError):
        factor_decay(history, block_days=6)
