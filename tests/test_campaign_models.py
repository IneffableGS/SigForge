"""No real data or approvals. Exercise all locked model adapters."""
import json
from pathlib import Path

import numpy as np
import pytest

from sigforge.application import campaign_models as cm


def test_campaign_clock_and_accounting(tmp_path, monkeypatch):
    pytest.importorskip("statsmodels.tsa.adfvalues")
    plan = dict(snapshot="synthetic", window_utc_inclusive=["2026-09-01", "2026-11-30"],
                first_oos_utc="2026-11-01", screen=dict(candidates=[["X", "Y"]], training_only=True),
                har=[dict(symbol="X", horizon_hours=4, refit_every_hours=168)],
                pair_controls=[dict(symbol_y="X", symbol_x="Y", bar_hours=1, cost_bps_per_side=8.5,
                                    estimation_window=168, zscore_window=24, n_boot=100)])
    samples = []

    def prices(data: Path, snapshot, symbol, start, end):
        samples.append(end)
        rng = np.random.default_rng(42 if symbol == "X" else 45)
        return 100 + rng.normal(size=(end-start)//cm.HOUR).cumsum() * .1

    monkeypatch.setattr(cm, "_hourly", prices)
    for kind in ("screen", "har", "pair_controls"):
        r, trial = cm.run_model(tmp_path, plan, kind, 0)
        json.dumps(r, allow_nan=False)
        assert trial.tests_conducted == 1 and r["authorizes_orders"] is False
        if kind == "screen":
            assert set(samples) == {cm._midnight("2026-11-01")}
            assert 0 <= r["p_value"] <= 1
        elif kind == "har":
            assert 178 <= r["holdout_metrics"]["n"] <= 180
        else:
            assert r["holdout_metrics"]["n"] == 720


def test_compound_and_exit_sensitivity():
    rows = [dict(ts_ms=i, net=v, net_2x_cost=v-.001, w_x=-.4, w_y=.6) for i, v in enumerate((.5,.1,-.1))]
    result = cm._pair_metrics(rows, 1, 10)
    assert result["net_return"] == pytest.approx(-.01)
    assert result["exit_sensitivity"] == pytest.approx(.99 * .999 - 1)
