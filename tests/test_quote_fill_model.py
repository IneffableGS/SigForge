"""Quote-based simulated fills (Hummingbot paper-trade idea on per-second book data)."""

import pytest

from sigforge.application.quote_fill_model import (
    FeeSchedule,
    Quote,
    simulate_limit_order,
    simulate_market_order,
)

FEES = FeeSchedule(maker_bps=2.0, taker_bps=5.0)


def _q(ts, bid, ask, *, bid_qty=1.0, ask_qty=1.0, high=None, low=None):
    return Quote(ts_s=ts, bid=bid, bid_qty=bid_qty, ask=ask, ask_qty=ask_qty, high=high, low=low)


def test_market_buy_fills_at_the_ask_after_latency():
    quotes = [_q(100, 99.0, 100.0), _q(101, 99.5, 100.5), _q(102, 99.8, 100.8)]
    fill = simulate_market_order("buy", 0.5, quotes, decision_ts_s=100, latency_s=1, fees=FEES)
    assert fill.ts_s == 101
    assert fill.avg_price == 100.5
    assert fill.filled_qty == 0.5 and fill.unfilled_qty == 0.0
    assert fill.liquidity == "taker"
    assert fill.fee == pytest.approx(0.5 * 100.5 * 5.0 / 10_000)


def test_market_sell_beyond_top_of_book_is_reported_unfilled_not_invented():
    quotes = [_q(101, 99.0, 100.0, bid_qty=0.3)]
    fill = simulate_market_order("sell", 1.0, quotes, decision_ts_s=100, latency_s=1, fees=FEES)
    assert fill.avg_price == 99.0
    assert fill.filled_qty == pytest.approx(0.3)
    assert fill.unfilled_qty == pytest.approx(0.7)
    assert fill.reason == "TOP_OF_BOOK_DEPTH_EXHAUSTED"


def test_market_order_without_a_later_quote_does_not_fill():
    fill = simulate_market_order("buy", 1.0, [_q(100, 99.0, 100.0)], decision_ts_s=100, latency_s=1, fees=FEES)
    assert fill.filled_qty == 0.0 and fill.reason == "NO_QUOTE_AFTER_LATENCY"


def test_marketable_limit_takes_the_ask():
    quotes = [_q(101, 99.0, 100.0)]
    fill = simulate_limit_order("buy", 1.0, 100.2, quotes, decision_ts_s=100, latency_s=1, ttl_s=60, fees=FEES)
    assert fill.liquidity == "taker" and fill.avg_price == 100.0


def test_resting_limit_fills_only_when_a_trade_prints_through_it():
    quotes = [
        _q(101, 99.0, 100.0, low=99.6),   # touches above the limit: no fill
        _q(102, 98.9, 99.9, low=99.5),    # equal to the limit: still no fill (queue unknown)
        _q(103, 98.5, 99.5, low=99.4),    # strictly through: filled at the limit as maker
    ]
    fill = simulate_limit_order("buy", 1.0, 99.5, quotes, decision_ts_s=100, latency_s=1, ttl_s=60, fees=FEES)
    assert fill.ts_s == 103
    assert fill.avg_price == 99.5
    assert fill.liquidity == "maker"
    assert fill.fee == pytest.approx(99.5 * 2.0 / 10_000)


def test_resting_limit_expires_unfilled():
    quotes = [_q(101, 99.0, 100.0, low=99.6), _q(200, 98.0, 99.0, low=97.0)]
    fill = simulate_limit_order("buy", 1.0, 99.5, quotes, decision_ts_s=100, latency_s=1, ttl_s=30, fees=FEES)
    assert fill.filled_qty == 0.0 and fill.reason == "LIMIT_EXPIRED"


def test_invalid_side_or_quantity_fails_closed():
    with pytest.raises(ValueError):
        simulate_market_order("hold", 1.0, [], decision_ts_s=0, fees=FEES)
    with pytest.raises(ValueError):
        simulate_market_order("buy", 0.0, [], decision_ts_s=0, fees=FEES)
