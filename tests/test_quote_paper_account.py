"""Stateful paper account on recorded per-second quotes."""

import pytest

from sigforge.application.quote_fill_model import FeeSchedule, Quote
from sigforge.application.quote_paper_account import QuotePaperAccount, stream_store_quotes
from sigforge.layer1_data.stream_accumulation import MarketStreamStore

FEES = FeeSchedule(maker_bps=2.0, taker_bps=5.0)


def _q(ts, bid, ask, size=10.0, high=None, low=None):
    return Quote(ts_s=ts, bid=bid, bid_qty=size, ask=ask, ask_qty=size, high=high, low=low)


def _account(tmp_path, quotes, **kwargs):
    by_symbol = {}
    for symbol, quote in quotes:
        by_symbol.setdefault(symbol, []).append(quote)

    def source(symbol, start_s, end_s):
        return [q for q in by_symbol.get(symbol, []) if start_s <= q.ts_s <= end_s]

    return QuotePaperAccount(tmp_path / "paper.db", source, fees=FEES, **kwargs)


def test_market_order_fills_at_touch_after_latency(tmp_path):
    acct = _account(tmp_path, [("BTCUSDT", _q(100, 99.0, 100.0)), ("BTCUSDT", _q(101, 100.0, 101.0))])
    order_id = acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=100)
    fills = acct.settle(now_s=110)
    assert [(f["price"], f["qty"], f["liquidity"]) for f in fills] == [(101.0, 1.0, "taker")]
    assert fills[0]["fee"] == pytest.approx(101.0 * 5 / 10_000)
    assert [(o["order_id"], o["status"]) for o in acct.orders()] == [(order_id, "FILLED")]


def test_market_order_beyond_top_of_book_is_partially_filled(tmp_path):
    acct = _account(tmp_path, [("BTCUSDT", _q(101, 100.0, 101.0, size=0.4))])
    acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=100)
    fills = acct.settle(now_s=110)
    assert fills[0]["qty"] == pytest.approx(0.4)
    order = acct.orders()[0]
    assert (order["status"], order["reason"]) == ("PARTIALLY_FILLED", "TOP_OF_BOOK_DEPTH_EXHAUSTED")


def test_quote_after_a_data_gap_is_never_used(tmp_path):
    # Collector gap: the next quote is 60 s after the order could have arrived.
    acct = _account(tmp_path, [("BTCUSDT", _q(161, 120.0, 121.0))], max_quote_gap_s=5)
    acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=100)
    assert acct.settle(now_s=200) == []
    order = acct.orders()[0]
    assert (order["status"], order["reason"]) == ("REJECTED", "STALE_QUOTES")
    assert acct.fills() == []


def test_order_waits_while_its_quote_may_still_arrive(tmp_path):
    acct = _account(tmp_path, [], max_quote_gap_s=5)
    acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=100)
    acct.settle(now_s=103)
    assert acct.orders()[0]["status"] == "OPEN"
    acct.settle(now_s=107)
    assert acct.orders()[0]["status"] == "REJECTED"


def test_resting_limit_fills_only_on_trade_through(tmp_path):
    quotes = [("ETHUSDT", _q(101, 100.0, 101.0, low=100.0)),
              ("ETHUSDT", _q(102, 99.9, 100.5, low=99.95)),
              ("ETHUSDT", _q(103, 99.5, 100.0, low=99.4))]
    acct = _account(tmp_path, quotes)
    acct.submit_limit("ETHUSDT", "buy", 2.0, 99.5, ttl_s=30, decision_ts_s=100)
    fills = acct.settle(now_s=104)
    assert [(f["price"], f["liquidity"], f["ts_s"]) for f in fills] == [(99.5, "maker", 103)]
    assert fills[0]["fee"] == pytest.approx(2.0 * 99.5 * 2 / 10_000)


def test_limit_expires_after_ttl_without_trade_through(tmp_path):
    quotes = [("ETHUSDT", _q(t, 100.0, 101.0, low=100.0)) for t in range(101, 140)]
    acct = _account(tmp_path, quotes)
    acct.submit_limit("ETHUSDT", "buy", 1.0, 99.0, ttl_s=10, decision_ts_s=100)
    acct.settle(now_s=105)
    assert acct.orders()[0]["status"] == "OPEN"
    acct.settle(now_s=120)
    assert (acct.orders()[0]["status"], acct.orders()[0]["reason"]) == ("EXPIRED", "LIMIT_EXPIRED")


def test_positions_net_fills_with_average_price_and_realized_pnl(tmp_path):
    quotes = [("BTCUSDT", _q(101, 99.0, 100.0)), ("BTCUSDT", _q(201, 109.0, 110.0)),
              ("BTCUSDT", _q(301, 119.0, 120.0))]
    acct = _account(tmp_path, quotes)
    acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=100)  # 1 @ 100
    acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=200)  # 1 @ 110 -> avg 105
    acct.submit_market("BTCUSDT", "sell", 1.5, decision_ts_s=300)  # 1.5 @ 119
    acct.settle(now_s=400)
    pos = acct.positions()["BTCUSDT"]
    assert pos.qty == pytest.approx(0.5)
    assert pos.avg_entry == pytest.approx(105.0)
    assert pos.realized_pnl == pytest.approx(1.5 * (119.0 - 105.0))
    assert pos.fees == pytest.approx((100.0 + 110.0 + 1.5 * 119.0) * 5 / 10_000)


def test_position_flip_reopens_at_the_flip_price_and_flat_is_exact(tmp_path):
    quotes = [("SOLUSDT", _q(101, 9.9, 10.0)), ("SOLUSDT", _q(201, 11.0, 11.1)),
              ("SOLUSDT", _q(301, 11.9, 12.0))]
    acct = _account(tmp_path, quotes)
    acct.submit_market("SOLUSDT", "buy", 0.3, decision_ts_s=100)  # long 0.3 @ 10
    acct.submit_market("SOLUSDT", "sell", 0.5, decision_ts_s=200)  # close 0.3 @ 11, short 0.2 @ 11
    acct.settle(now_s=250)
    pos = acct.positions()["SOLUSDT"]
    assert pos.qty == pytest.approx(-0.2)
    assert pos.avg_entry == pytest.approx(11.0)
    assert pos.realized_pnl == pytest.approx(0.3 * 1.0)
    acct.submit_market("SOLUSDT", "buy", 0.1 + 0.1, decision_ts_s=300)  # cover 0.2 @ 12
    acct.settle(now_s=350)
    pos = acct.positions()["SOLUSDT"]
    assert pos.qty == 0.0 and pos.avg_entry is None
    assert pos.realized_pnl == pytest.approx(0.3 * 1.0 - 0.2 * 1.0)


def test_rejects_invalid_orders(tmp_path):
    acct = _account(tmp_path, [])
    with pytest.raises(ValueError):
        acct.submit_market("BTCUSDT", "hold", 1.0, decision_ts_s=1)
    with pytest.raises(ValueError):
        acct.submit_market("BTCUSDT", "buy", 0.0, decision_ts_s=1)
    with pytest.raises(ValueError):
        acct.submit_limit("BTCUSDT", "buy", 1.0, 100.0, ttl_s=0, decision_ts_s=1)
    assert acct.orders() == []


def test_state_survives_reopening_the_account(tmp_path):
    quotes = [("BTCUSDT", _q(101, 99.0, 100.0))]
    acct = _account(tmp_path, quotes)
    acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=100)
    acct.settle(now_s=110)
    reopened = _account(tmp_path, quotes)
    assert reopened.positions()["BTCUSDT"].qty == pytest.approx(1.0)
    assert reopened.settle(now_s=120) == []  # already settled orders are not filled twice


def test_reads_quotes_from_the_stream_store(tmp_path):
    store = MarketStreamStore(tmp_path / "stream_1s.db")
    store.upsert([{"symbol": "BTCUSDT", "ts_s": 101, "bid": 99.0, "bid_qty": 5.0, "ask": 100.0, "ask_qty": 5.0,
                   "buy_qty": 0.0, "sell_qty": 0.0, "trades": 0, "high": None, "low": None}])
    acct = QuotePaperAccount(tmp_path / "paper.db", stream_store_quotes(store), fees=FEES)
    acct.submit_market("BTCUSDT", "sell", 2.0, decision_ts_s=100)
    fills = acct.settle(now_s=110)
    assert [(f["price"], f["qty"]) for f in fills] == [(99.0, 2.0)]


def test_fill_records_decision_mid_and_signed_slippage(tmp_path):
    quotes = [("BTCUSDT", _q(99, 99.0, 99.2)), ("BTCUSDT", _q(100, 99.9, 100.1)),
              ("BTCUSDT", _q(101, 100.0, 100.2)), ("ETHUSDT", _q(100, 10.0, 10.02)),
              ("ETHUSDT", _q(101, 9.98, 10.0))]
    acct = _account(tmp_path, quotes)
    acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=100, client_ref="intent-1")
    acct.submit_market("ETHUSDT", "sell", 1.0, decision_ts_s=100)
    fills = {f["symbol"]: f for f in acct.settle(now_s=110)}
    # Buy: mid 100.0 at the decision, filled at the ask 100.2 one second later -> +20 bps cost.
    assert fills["BTCUSDT"]["decision_mid"] == pytest.approx(100.0)
    assert fills["BTCUSDT"]["slippage_bps"] == pytest.approx(20.0)
    # Sell: mid 10.01, filled at the bid 9.98 -> a cost is positive for sells too.
    assert fills["ETHUSDT"]["slippage_bps"] == pytest.approx((10.01 - 9.98) / 10.01 * 10_000)
    assert {f["symbol"]: f["slippage_bps"] for f in acct.fills()} == {
        s: f["slippage_bps"] for s, f in fills.items()}
    assert [o["client_ref"] for o in acct.orders() if o["symbol"] == "BTCUSDT"] == ["intent-1"]


def test_no_decision_quote_leaves_slippage_unknown(tmp_path):
    acct = _account(tmp_path, [("BTCUSDT", _q(101, 100.0, 100.2))])
    acct.submit_market("BTCUSDT", "buy", 1.0, decision_ts_s=100)
    [fill] = acct.settle(now_s=110)
    assert fill["decision_mid"] is None and fill["slippage_bps"] is None


def test_existing_database_gains_the_new_columns(tmp_path):
    import sqlite3

    db = tmp_path / "paper.db"
    with sqlite3.connect(db) as conn:  # first schema, before client_ref / decision_mid
        conn.executescript("""
            CREATE TABLE paper_orders (order_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL,
                qty REAL NOT NULL, order_type TEXT NOT NULL, limit_price REAL, ttl_s INTEGER,
                decision_ts_s INTEGER NOT NULL, status TEXT NOT NULL, reason TEXT, created_utc TEXT NOT NULL);
            CREATE TABLE paper_fills (fill_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, symbol TEXT NOT NULL,
                side TEXT NOT NULL, qty REAL NOT NULL, price REAL NOT NULL, fee REAL NOT NULL,
                liquidity TEXT NOT NULL, ts_s INTEGER NOT NULL);
            INSERT INTO paper_orders VALUES ('o1', 'BTCUSDT', 'buy', 1.0, 'market', NULL, NULL, 50, 'FILLED',
                'FILLED', '2026-10-25T00:00:00+00:00');
            INSERT INTO paper_fills VALUES ('f1', 'o1', 'BTCUSDT', 'buy', 1.0, 100.0, 0.05, 'taker', 51);
        """)
    acct = QuotePaperAccount(db, lambda *_: [], fees=FEES)
    assert acct.orders()[0]["client_ref"] is None
    assert acct.fills()[0]["slippage_bps"] is None
    assert acct.positions()["BTCUSDT"].qty == pytest.approx(1.0)
