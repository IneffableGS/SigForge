"""Item 2a: factor IC measurement honors an optional OOS data_cutoff filter.

Default (since_iso=None) must be identical to the pre-change behavior; with
since_iso only timestamps strictly after the cutoff enter the IC series.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.measure import (
    factor_ic_series_with_returns,
    measure_ic_series,
)
from sigforge.layer7_evolution.alpha.spec import SourceSpec


def _ts(hours: int) -> str:
    return (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=hours)).isoformat()


def _seed(store: FactorPanelStore, n_ts: int = 12) -> list[str]:
    symbols = ["S1/USDT", "S2/USDT", "S3/USDT"]
    ts_list = [_ts(i * 4) for i in range(n_ts)]
    for i, ts in enumerate(ts_list):
        for idx, sym in enumerate(symbols):
            store.upsert_factors(
                ts=ts, exchange="binance", symbol=sym,
                factors={"probe": float(i) + idx * 10.0},
            )
            if i >= 1:  # realistic PIT: forward needs a previous closed bar
                store.upsert_forward_returns(
                    ts=ts, exchange="binance", symbol=sym,
                    returns={"4h": 0.01 * (idx + 1) * (0.5 + (i % 2))},
                )
    return ts_list


def _panel(tmp_path):
    store = FactorPanelStore(tmp_path / "panel.db")
    ts_list = _seed(store)
    return store, ts_list


def test_default_path_unchanged(tmp_path) -> None:
    store, ts_list = _panel(tmp_path)
    points, returns = factor_ic_series_with_returns(
        store, exchange="binance", factor_id="probe", horizon="4h", window_days=210
    )
    # first ts has no forward (prev missing); remaining 11 have >=3 forward values
    assert len(points) == 11
    assert len(returns) == 11
    assert sorted(p.ts for p in points) == ts_list[1:]


def test_since_iso_filters_strictly(tmp_path) -> None:
    store, ts_list = _panel(tmp_path)
    cutoff = ts_list[3]  # exactly a panel ts -> excluded (strict >)
    points, returns = factor_ic_series_with_returns(
        store,
        exchange="binance",
        factor_id="probe",
        horizon="4h",
        window_days=210,
        since_iso=cutoff,
    )
    assert sorted(p.ts for p in points) == ts_list[4:]
    assert len(points) == len(returns) == 8


def test_since_iso_after_all_returns_empty(tmp_path) -> None:
    store, ts_list = _panel(tmp_path)
    points, returns = factor_ic_series_with_returns(
        store,
        exchange="binance",
        factor_id="probe",
        horizon="4h",
        window_days=210,
        since_iso=ts_list[-1],
    )
    assert points == []
    assert returns == []


def test_measure_ic_series_passthrough(tmp_path) -> None:
    store, ts_list = _panel(tmp_path)
    spec = SourceSpec.for_factor("probe")
    all_points = measure_ic_series(spec, factor_store=store, exchange="binance")
    filtered = measure_ic_series(
        spec, factor_store=store, exchange="binance", since_iso=ts_list[2]
    )
    assert len(all_points) == 11
    assert len(filtered) == 9


def test_filtered_subfloor_measurement_does_not_save_ic(tmp_path) -> None:
    """since_iso + points below min_points: measure but do NOT persist factor_ic."""
    store, ts_list = _panel(tmp_path)
    points, _returns = factor_ic_series_with_returns(
        store,
        exchange="binance",
        factor_id="probe",
        horizon="4h",
        window_days=210,
        since_iso=ts_list[2],
        min_points=200,  # 9 post-cutoff points < 200 -> no save
    )
    assert len(points) == 9
    assert store.latest_ic(factor_id="probe") == []


def test_filtered_full_window_still_saves_ic(tmp_path) -> None:
    """since_iso + points >= min_points: legitimate campaign window persists IC."""
    store, ts_list = _panel(tmp_path)
    factor_ic_series_with_returns(
        store,
        exchange="binance",
        factor_id="probe",
        horizon="4h",
        window_days=210,
        since_iso=ts_list[2],
        min_points=3,  # 9 >= 3 -> save
    )
    rows = store.latest_ic(factor_id="probe", horizon="4h")
    assert len(rows) == 1
    assert rows[0]["factor_id"] == "probe"
    assert rows[0]["sample_n"] == 9


def test_default_path_still_saves_ic(tmp_path) -> None:
    """since_iso=None (default): save_ic behavior unchanged."""
    store, ts_list = _panel(tmp_path)
    factor_ic_series_with_returns(
        store,
        exchange="binance",
        factor_id="probe",
        horizon="4h",
        window_days=210,
    )
    rows = store.latest_ic(factor_id="probe", horizon="4h")
    assert len(rows) == 1
    assert rows[0]["sample_n"] == 11
