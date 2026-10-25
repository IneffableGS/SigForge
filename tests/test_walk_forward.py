from __future__ import annotations

# The toy WalkForwardService tests left with the service (HG-AUDIT-1025-08);
# the forecast walk-forward result contract below is still in use.
from sigforge.layer2_forecast.walkforward import WalkForwardResult


def test_walkforward_result_new_fields_default_none():
    # backward-compat: old construction without new fields defaults to None
    r = WalkForwardResult(
        symbol="BTCUSDT",
        horizon=12,
        evaluated=0,
        direction_correct=0,
        direction_accuracy=None,
        mae_return_pct=0.0,
    )
    assert r.sharpe is None
    assert r.max_dd is None
    assert r.calmar is None
