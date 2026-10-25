"""OI-26: the risk gate's factor returns come from a factor long-short portfolio."""

import pytest

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer7_evolution.alpha.measure import (
    factor_ic_series_with_returns,
    factor_long_short_returns,
)

TS = ["2026-01-01T00:00:00+00:00", "2026-01-01T04:00:00+00:00"]


def _store(tmp_path):
    store = FactorPanelStore(tmp_path / "p.db")
    # 10 symbols; fwd return rises with "good" and is unrelated to "other".
    for k, ts in enumerate(TS):
        for i in range(10):
            sym = f"S{i}/USDT"
            store.upsert_factors(ts=ts, exchange="binance", symbol=sym,
                                 factors={"good": float(i), "other": float((i * 7 + k) % 10)})
            store.upsert_forward_returns(ts=ts, exchange="binance", symbol=sym, returns={"4h": 0.001 * i})
    return store


def test_long_top_short_bottom_quantile(tmp_path):
    store = _store(tmp_path)
    rets = factor_long_short_returns(store, exchange="binance", factor_id="good", horizon="4h", timestamps=TS)
    # top 3 (i = 7, 8, 9) minus bottom 3 (0, 1, 2) = 0.008 - 0.001 = 0.007
    assert rets == [pytest.approx(0.007), pytest.approx(0.007)]


def test_short_hypotheses_flip_and_cost_is_charged_on_both_legs(tmp_path):
    store = _store(tmp_path)
    short = factor_long_short_returns(store, exchange="binance", factor_id="good", horizon="4h",
                                      timestamps=TS[:1], expected_direction="short", cost_bps=10)
    assert short == [pytest.approx(-0.007 - 2 * 10 / 10_000)]


def test_different_factors_get_different_risk_returns(tmp_path):
    """Regression for H06 / H07: the old market mean was identical for every factor."""
    store = _store(tmp_path)
    _, market_good = factor_ic_series_with_returns(store, exchange="binance", factor_id="good",
                                                   horizon="4h", window_days=10)
    _, market_other = factor_ic_series_with_returns(store, exchange="binance", factor_id="other",
                                                    horizon="4h", window_days=10)
    assert market_good == market_other  # the old series cannot tell factors apart
    good = factor_long_short_returns(store, exchange="binance", factor_id="good", horizon="4h", timestamps=TS)
    other = factor_long_short_returns(store, exchange="binance", factor_id="other", horizon="4h", timestamps=TS)
    assert good != other


def test_timestamp_without_two_symbols_keeps_alignment(tmp_path):
    store = FactorPanelStore(tmp_path / "p.db")
    store.upsert_factors(ts=TS[0], exchange="binance", symbol="A/USDT", factors={"f": 1.0})
    store.upsert_forward_returns(ts=TS[0], exchange="binance", symbol="A/USDT", returns={"4h": 0.01})
    assert factor_long_short_returns(store, exchange="binance", factor_id="f", horizon="4h",
                                     timestamps=TS[:1]) == [0.0]
    with pytest.raises(ValueError, match="quantile"):
        factor_long_short_returns(store, exchange="binance", factor_id="f", horizon="4h",
                                  timestamps=TS[:1], quantile=0.6)
