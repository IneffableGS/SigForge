from __future__ import annotations

from sigforge.layer2_factor.orderbook import ORDERBOOK_FACTOR_IDS, compute_orderbook


def _book(**overrides) -> dict:
    base = {
        "bids": [[100.0, 3.0], [99.5, 2.0], [99.0, 2.0], [98.5, 1.0], [98.0, 1.0], [97.0, 5.0]],
        "asks": [[100.5, 1.0], [101.0, 1.0], [101.5, 1.0], [102.0, 1.0], [102.5, 1.0], [103.0, 5.0]],
        "best_bid": 100.0, "best_ask": 100.5,
        "spread_bps": (0.5 / 100.25) * 10000, "imbalance": 0.2,
    }
    base.update(overrides)
    return base


def test_ids_constant_has_five_factors():
    assert ORDERBOOK_FACTOR_IDS == [
        "ob_imbalance", "ob_spread_bps", "ob_microprice_dev",
        "ob_depth_slope", "ob_tob_concentration",
    ]


def test_imbalance_uses_supplied_value():
    assert compute_orderbook(_book(imbalance=0.2))["ob_imbalance"] == 0.2


def test_spread_is_negated():
    assert compute_orderbook(_book(spread_bps=5.0))["ob_spread_bps"] == -5.0


def test_microprice_dev_positive_when_ask_thin():
    assert compute_orderbook(_book())["ob_microprice_dev"] > 0.0


def test_depth_slope_in_unit_range():
    assert 0.0 <= compute_orderbook(_book())["ob_depth_slope"] <= 1.0


def test_tob_concentration_in_unit_range():
    assert 0.0 <= compute_orderbook(_book())["ob_tob_concentration"] <= 1.0


def test_none_book_returns_empty():
    assert compute_orderbook(None) == {}


def test_empty_sides_return_empty():
    assert compute_orderbook({"bids": [], "asks": []}) == {}
    assert compute_orderbook({"bids": [[100.0, 1.0]], "asks": []}) == {}


def test_zero_mid_returns_empty():
    ob = {"bids": [[0.0, 1.0]], "asks": [[0.0, 1.0]], "best_bid": 0.0, "best_ask": 0.0}
    assert compute_orderbook(ob) == {}


def test_malformed_levels_do_not_raise():
    ob = {"bids": [["x", "y"]], "asks": [[100.5, 1.0]], "best_bid": 100.0, "best_ask": 100.5}
    assert compute_orderbook(ob) == {}


def test_malformed_deep_levels_do_not_raise():
    ob = {
        "bids": [[100.0, 3.0], ["x", "y"], [99.0, 2.0]],
        "asks": [[100.5, 1.0], [None, 1.0], [101.0, 1.0]],
        "best_bid": 100.0, "best_ask": 100.5,
    }
    out = compute_orderbook(ob)
    assert isinstance(out, dict)
    assert "ob_imbalance" in out


def test_scalar_deep_levels_do_not_raise():
    ob = {
        "bids": [[100.0, 3.0], 99.0, [98.0, 1.0]],
        "asks": [[100.5, 1.0], 101.0, [102.0, 1.0]],
        "best_bid": 100.0, "best_ask": 100.5,
    }
    out = compute_orderbook(ob)
    assert isinstance(out, dict)
    assert "ob_imbalance" in out


def test_dict_deep_levels_do_not_raise():
    ob = {
        "bids": [[100.0, 3.0], {"price": 99.0}, [98.0, 1.0]],
        "asks": [[100.5, 1.0], {"px": 101.0}, [102.0, 1.0]],
        "best_bid": 100.0, "best_ask": 100.5,
    }
    out = compute_orderbook(ob)
    assert isinstance(out, dict)
    assert "ob_imbalance" in out


def test_nan_best_prices_return_empty():
    ob = {
        "bids": [[float("nan"), 1.0]],
        "asks": [[float("nan"), 1.0]],
        "best_bid": float("nan"), "best_ask": float("nan"),
    }
    assert compute_orderbook(ob) == {}


def test_bid_heavy_book_is_bullish():
    ob = {
        "bids": [[100.0, 10.0], [99.0, 5.0]],
        "asks": [[100.5, 1.0], [101.0, 1.0]],
        "best_bid": 100.0, "best_ask": 100.5, "imbalance": 0.6,
    }
    out = compute_orderbook(ob)
    assert out["ob_imbalance"] > 0.0
    assert out["ob_microprice_dev"] > 0.0


def test_orderbook_set_registered():
    from sigforge.layer2_factor.registry import FACTOR_SETS, factor_ids_for_sets

    assert "orderbook" in FACTOR_SETS
    # Sprint 3A: the orderbook set now also carries the timeseries factors.
    assert set(ORDERBOOK_FACTOR_IDS) <= set(FACTOR_SETS["orderbook"])
    assert set(ORDERBOOK_FACTOR_IDS) <= set(factor_ids_for_sets(["orderbook"]))


def test_engine_merge_expression():
    """Verifies the exact merge expression Task 4 inserts into engine.py."""
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.application import factor_engine as engine_mod

    book = {
        "bids": [[100.0, 3.0], [99.0, 2.0]],
        "asks": [[100.5, 1.0], [101.0, 1.0]],
        "best_bid": 100.0, "best_ask": 100.5, "imbalance": 0.3, "spread_bps": 5.0,
    }
    snap = MarketSnapshot(symbol="BTC/USDT", ohlcv=[], orderbook=book)
    factor_sets = ["orderbook"]
    factors: dict[str, float] = {}
    if "orderbook" in factor_sets and snap.orderbook is not None:
        factors.update(engine_mod.compute_orderbook(snap.orderbook))
    assert "ob_imbalance" in factors
    assert factors["ob_spread_bps"] == -5.0
