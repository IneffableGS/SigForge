from sigforge.layer2_factor.ic import cross_sectional_ic_at_ts, pearson
from sigforge.layer2_factor.store import FactorPanelStore


def test_pearson_correlation():
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    ys = [2.0, 4.0, 6.0, 8.0, 10.0]
    assert pearson(xs, ys) is not None
    assert abs(pearson(xs, ys) - 1.0) < 1e-6


def test_cross_sectional_ic():
    panel = {
        "A/USDT": {"return_7d": 0.1},
        "B/USDT": {"return_7d": 0.2},
        "C/USDT": {"return_7d": 0.3},
    }
    forward = {"A/USDT": 0.01, "B/USDT": 0.02, "C/USDT": 0.03}
    ic = cross_sectional_ic_at_ts(panel, forward, "return_7d")
    assert ic is not None
    assert ic > 0.9


def test_factor_panel_store_roundtrip(tmp_path):
    store = FactorPanelStore(tmp_path / "factor_panel.db")
    store.upsert_factors(
        ts="2026-01-01T00:00:00+00:00",
        exchange="binance",
        symbol="BTC/USDT",
        factors={"return_7d": 0.12},
    )
    store.upsert_forward_returns(
        ts="2026-01-01T00:00:00+00:00",
        exchange="binance",
        symbol="BTC/USDT",
        returns={"4h": 0.01},
    )
    panel = store.load_panel(ts="2026-01-01T00:00:00+00:00", exchange="binance")
    assert panel["BTC/USDT"]["return_7d"] == 0.12
    fwd = store.load_forward_returns(
        ts="2026-01-01T00:00:00+00:00",
        exchange="binance",
        horizon="4h",
    )
    assert fwd["BTC/USDT"] == 0.01
