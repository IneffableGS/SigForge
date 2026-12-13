"""Deterministic research cash checks against explicit per-leg schedules."""
import pytest

from sigforge.application.research_comparison import comparison_series
from sigforge.layer7_evolution.research.pbo import PBOError
from sigforge.layer7_evolution.research.stat_arb_backtest import PairBacktestSpec, run_pair_backtest
from tests.test_batch5_stat_arb import _make_cointegrated_pair


def test_calendar_and_period_cash():
    ts, y, x = _make_cointegrated_pair()
    cfg = PairBacktestSpec(symbol_y="Y", symbol_x="X", entry_z=1.5, n_boot=100)
    schedule = {"Y": [int(t) for t in ts[::2]],
                "X": [int(t) + offset for t in ts[:-1] for offset in (0, 14400000, 43200000)]}
    fy = [(t, -.0002) for t in schedule["Y"]]
    fx = [(t, .0001) for t in schedule["X"]]

    def run(rows, calendar):
        return run_pair_backtest(ts, y, x, cfg, funding_y=fy, funding_x=rows,
                                 settlement_calendar=calendar)

    result = run(fx, schedule)
    diag = result["funding_diagnostics"]
    assert diag["not_due_slots"] > 0 and diag["missing_slots"] == 0
    assert diag["funding_interval_source"] == "explicit_schedule"
    contract, returns = comparison_series(result)
    assert len(returns) == len(result["periods"])
    changed = run([(t, -v) for t, v in fx], schedule)
    assert comparison_series(changed)[0] != contract
    for key, reason in (("schedule_rates_sha256", "UNVERIFIED"), ("funding_interval_source", "AMBIGUOUS")):
        incomplete = {k: v for k, v in diag.items() if k != key}
        with pytest.raises(PBOError, match=reason):
            comparison_series(dict(result, funding_diagnostics=incomplete))
    previous = (0., 0.)
    for p in result["periods"]:
        i = list(ts).index(p["ts_ms"])
        a, b = p["w_y"], p["w_x"]
        cost = (abs(previous[0]-a) + abs(previous[1]-b)) * cfg.cost_bps_per_side / 10000
        gross = a*(y[i+1]-y[i])/y[i] + b*(x[i+1]-x[i])/x[i]
        funding = (.0002*a if i % 2 == 0 else 0) - .0003*b
        assert p["funding"] == pytest.approx(funding)
        assert p["net"] == pytest.approx(gross + funding - cost, abs=1e-12)
        assert p["net_2x_cost"] == pytest.approx(gross + funding - 2*cost, abs=1e-12)
        previous = a, b
    for bad in (fx[:-2]+fx[-1:], fx+[(int(ts[99])+1, .01)]):
        with pytest.raises(ValueError, match="CALENDAR"):
            run(bad, schedule)
    with pytest.raises(ValueError, match="CALENDAR"):
        run(fx, {"Y": schedule["Y"]})
