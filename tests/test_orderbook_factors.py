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
