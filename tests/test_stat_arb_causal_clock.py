"""Offline PIT and period-clock regressions. No price or volume evidence."""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from sigforge.layer7_evolution.research import stat_arb_portfolio as portfolio
from sigforge.layer7_evolution.research.stat_arb_portfolio_job import _select_causal_symbols
from tests.test_stat_arb_rolling_walk_forward_and_authoring import _make_regime_switching_universe


def test_listing_and_future_survival_do_not_enter_initial_ranking():
    days = [(date(2023, 1, 1) + timedelta(days=i)).isoformat() for i in range(100)]
    calendars = {"A": days[:60], "B": days, "NEW": days[10:]}
    bars = SimpleNamespace(
        closes={s: dict.fromkeys(dd, 1) for s, dd in calendars.items()},
        quote_volumes={s: dict.fromkeys(dd, 100 if s == "NEW" else 1) for s, dd in calendars.items()},
    )
    for end in (days[59], days[-1]):
        assert _select_causal_symbols(
            bars, start_iso=days[0], end_iso=end, train_window=60, explicit_symbols=None, top_n=2,
        ) == ["A", "B"]


def test_missing_calendar_blocks_preflight_and_run_without_substitution(tmp_path, monkeypatch):
    from sigforge.layer7_evolution.research import stat_arb_portfolio_job as job

    days = [(date(2023, 1, 1) + timedelta(days=i)).isoformat() for i in range(100)]
    syms = ["A", "B", "C", "D"]
    bars = SimpleNamespace(closes={s: dict.fromkeys(days, 1) for s in syms},
                           hygiene=SimpleNamespace(to_dict=dict))
    del bars.closes["B"][days[80]]
    spec = {"symbols": syms, "start": days[0], "end": days[-1], "train_window": 60,
            "universe_top_n": 4}
    path = tmp_path / job.dh.STORE_RELPATH
    path.parent.mkdir(parents=True)
    path.touch()
    monkeypatch.setattr(job.dh, "load_tradable_daily_bars", lambda root: bars)
    assert not job.coverage_check(tmp_path, spec)["available"]
    with pytest.raises(RuntimeError, match="INCOMPLETE_SELECTED_CALENDAR"):
        job.run_spec(tmp_path, "fixture", "missing", spec, "0" * 64)


def test_future_outage_cannot_remove_a_selected_pair_silently():
    ts, prices, volumes = _make_regime_switching_universe()
    volumes["X1USDT"][-5] = 0
    with pytest.raises(ValueError, match="INCOMPLETE_SELECTED_PAIR"):
        portfolio.run_multi_pair_portfolio(
            ts, prices, pairs=[("Y1USDT", "X1USDT")], volumes_by_symbol=volumes,
        )


def test_unpriceable_exposure_cannot_be_avoided_one_bar_in_advance():
    ts, prices, volumes = _make_regime_switching_universe()
    cfg = portfolio.RollingWalkForwardSpec(train_window=90, test_window=50, max_pairs=3,
                                            max_half_life=30, zscore_window=15, entry_z=1.5,
                                            use_log_prices=False, n_boot=100)
    def run():
        return portfolio.run_rolling_walk_forward_portfolio(ts, prices, spec=cfg, volumes_by_symbol=volumes)
    start = next(p["ts_ms"] for p in run()["periods"] if p["gross_exposure"] > 0)
    i = list(ts).index(start)
    for arr in prices.values():
        arr[i + 1] = float("nan")
    with pytest.raises(ValueError, match="UNOBSERVABLE_POSITION_MARK"):
        run()


@pytest.mark.parametrize("case", ["gap", "fractional", "wrong_step"])
def test_irregular_or_mislabeled_bars_are_not_annualizable(case):
    ts, prices, _ = _make_regime_switching_universe()
    if case == "gap":
        ts[40:] += 86400000
    elif case == "fractional":
        ts = ts.astype(float) + .25
    else:
        ts = ts // 24
    with pytest.raises(ValueError, match="BAR_CLOCK"):
        portfolio.run_rolling_walk_forward_portfolio(ts, prices)
    with pytest.raises(ValueError, match="BAR_CLOCK"):
        portfolio.run_multi_pair_portfolio(ts, prices, pairs=[("Y1USDT", "X1USDT")])
