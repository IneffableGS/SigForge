"""Rank IC (Spearman) and factor rank autocorrelation, as in alphalens."""

import pytest

from sigforge.layer2_factor.ic import average_ranks, compute_ic_from_store, spearman
from sigforge.layer2_factor.research import build_factor_report
from sigforge.layer2_factor.store import FactorPanelStore


def test_average_ranks_split_ties():
    assert average_ranks([10.0, 20.0, 20.0, 5.0]) == [2.0, 3.5, 3.5, 1.0]


def test_spearman_sees_a_monotonic_nonlinear_relation_as_perfect():
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    ys = [x**4 for x in xs]
    assert spearman(xs, ys) == pytest.approx(1.0)


def _seed(store, ts_list, factor_by_ts, forward_by_ts):
    for ts in ts_list:
        for sym, value in factor_by_ts[ts].items():
            store.upsert_factors(ts=ts, exchange="binance", symbol=sym, factors={"f": value}, tier="fast")
            store.upsert_forward_returns(ts=ts, exchange="binance", symbol=sym,
                                         returns={"4h": forward_by_ts[ts][sym]})


def test_rank_ic_is_reported_next_to_pearson_ic(tmp_path):
    store = FactorPanelStore(tmp_path / "p.db")
    stamps = [f"2026-06-0{d}T00:00:00+00:00" for d in range(1, 5)]
    syms = [f"S{i}" for i in range(6)]
    factor = {ts: {s: float(i) for i, s in enumerate(syms)} for ts in stamps}
    # Monotonic but convex: rank IC is exactly 1 while Pearson is not.
    fwd = {ts: {s: (i + 1) ** 3 * 0.001 + k * 0.0001 for i, s in enumerate(syms)}
           for k, ts in enumerate(stamps)}
    _seed(store, stamps, factor, fwd)
    res = compute_ic_from_store(store, exchange="binance", factor_id="f", horizon="4h", window_days=10)
    assert res.rank_ic_mean == pytest.approx(1.0)
    assert res.ic_mean < 0.99


def test_rank_autocorrelation_measures_factor_turnover(tmp_path):
    store = FactorPanelStore(tmp_path / "p.db")
    stamps = [f"2026-06-0{d}T00:00:00+00:00" for d in range(1, 5)]
    syms = [f"S{i}" for i in range(6)]
    stable = {ts: {s: float(i) for i, s in enumerate(syms)} for ts in stamps}
    fwd = {ts: {s: 0.001 * i for i, s in enumerate(syms)} for ts in stamps}
    _seed(store, stamps, stable, fwd)
    report = build_factor_report(store, exchange="binance", factor_id="f", horizon="4h", window_days=10)
    assert report.rank_autocorrelation == pytest.approx(1.0)

    flipping = FactorPanelStore(tmp_path / "q.db")
    alternating = {ts: {s: float(i if k % 2 == 0 else -i) for i, s in enumerate(syms)}
                   for k, ts in enumerate(stamps)}
    _seed(flipping, stamps, alternating, fwd)
    report = build_factor_report(flipping, exchange="binance", factor_id="f", horizon="4h", window_days=10)
    assert report.rank_autocorrelation == pytest.approx(-1.0)


def test_ic_reports_the_time_span_its_window_really_covers(tmp_path):
    # window_days counts panel timestamps; on a 4h panel 3 points span 8 hours, not 3 days.
    store = FactorPanelStore(tmp_path / "f.db")
    ts_list = ["2026-01-01T00:00:00+00:00", "2026-01-01T04:00:00+00:00", "2026-01-01T08:00:00+00:00"]
    factors = {ts: {"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0} for ts in ts_list}
    forward = {ts: {"A": 0.01, "B": 0.03, "C": 0.02, "D": 0.04} for ts in ts_list}
    _seed(store, ts_list, factors, forward)
    res = compute_ic_from_store(store, exchange="binance", factor_id="f", horizon="4h", window_days=3)
    assert res.window_days == 3
    assert (res.window_start_ts, res.window_end_ts) == (ts_list[0], ts_list[-1])
    assert res.window_span_days == pytest.approx(8 / 24)


def _hourly_panel(tmp_path, hours):
    store = FactorPanelStore(tmp_path / "f.db")
    ts_list = [f"2026-01-{1 + h // 24:02d}T{h % 24:02d}:00:00+00:00" for h in range(0, hours, 4)]
    factors = {ts: {"A": 1.0, "B": 2.0, "C": 3.0, "D": 4.0} for ts in ts_list}
    forward = {ts: {"A": 0.01, "B": 0.03, "C": 0.02, "D": 0.04} for ts in ts_list}
    _seed(store, ts_list, factors, forward)
    return store, ts_list


def test_points_window_keeps_its_historical_meaning_and_is_saved(tmp_path):
    store, ts_list = _hourly_panel(tmp_path, 24 * 10)  # 10 days of 4h points = 60
    res = compute_ic_from_store(store, exchange="binance", factor_id="f", horizon="4h", window_days=30)
    assert (res.window_unit, res.ic_schema_version, res.window_points) == ("points", 1, 30)
    assert res.window_span_days == pytest.approx(29 * 4 / 24)  # 30 points span ~5 days, not 30
    assert store.latest_ic(factor_id="f")[0]["window_days"] == 30


def test_day_window_covers_calendar_days_and_is_not_saved(tmp_path):
    store, ts_list = _hourly_panel(tmp_path, 24 * 10)
    res = compute_ic_from_store(store, exchange="binance", factor_id="f", horizon="4h",
                                window_days=3, window_unit="days")
    assert (res.window_unit, res.ic_schema_version) == ("days", 2)
    assert res.window_points == 3 * 6  # (latest - 3 days, latest] on a 4h panel
    assert res.window_span_days == pytest.approx(3 - 4 / 24)
    assert store.latest_ic(factor_id="f") == []  # factor_ic.window_days means points


def test_unknown_window_unit_fails(tmp_path):
    store, _ = _hourly_panel(tmp_path, 24)
    with pytest.raises(ValueError, match="window_unit"):
        compute_ic_from_store(store, exchange="binance", factor_id="f", horizon="4h",
                              window_days=1, window_unit="weeks")
