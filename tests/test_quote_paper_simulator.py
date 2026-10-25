"""Round-trip paper simulation on per-second quotes with cost attribution."""

import pytest

from sigforge.application.quote_fill_model import FeeSchedule, Quote
from sigforge.application.quote_paper_simulator import PaperIntent, simulate_round_trip
from sigforge.layer1_data.stream_accumulation import MarketStreamStore

FEES = FeeSchedule(maker_bps=2.0, taker_bps=5.0)


def _quotes():
    # Mid moves from 100.0 to 101.0; the spread is 0.2 throughout.
    out = []
    for i, mid in enumerate([100.0, 100.0, 100.5, 101.0, 101.0, 101.0]):
        out.append(Quote(ts_s=1000 + i, bid=mid - 0.1, bid_qty=5.0, ask=mid + 0.1, ask_qty=5.0))
    return out


def test_long_round_trip_splits_mid_move_spread_and_fees():
    trade = simulate_round_trip(
        PaperIntent(symbol="BTCUSDT", side="buy", qty=1.0, decision_ts_s=1000, hold_s=3),
        _quotes(), fees=FEES, latency_s=1,
    )
    assert trade.status == "COMPLETED"
    assert trade.entry.avg_price == pytest.approx(100.1)   # ask at 1001
    assert trade.exit.avg_price == pytest.approx(100.9)    # bid at 1004
    assert trade.mid_move_bps == pytest.approx(100.0)      # 100.0 -> 101.0 at the exit second
    assert trade.gross_bps == pytest.approx((100.9 - 100.1) / 100.1 * 1e4)
    assert trade.fee_bps == pytest.approx((100.1 + 100.9) * 5.0 / 10_000 / 100.1 * 1e4)
    assert trade.net_bps == pytest.approx(trade.gross_bps - trade.fee_bps)
    assert trade.execution_cost_bps == pytest.approx(trade.mid_move_bps - trade.net_bps)


def test_short_round_trip_profits_from_a_falling_mid():
    quotes = [Quote(ts_s=1000 + i, bid=m - 0.1, bid_qty=5.0, ask=m + 0.1, ask_qty=5.0)
              for i, m in enumerate([101.0, 101.0, 100.0, 100.0])]
    trade = simulate_round_trip(
        PaperIntent(symbol="BTCUSDT", side="sell", qty=1.0, decision_ts_s=1000, hold_s=2),
        quotes, fees=FEES, latency_s=1,
    )
    assert trade.gross_bps > 0 and trade.mid_move_bps > 0


def test_unfilled_entry_is_reported_not_simulated_further():
    trade = simulate_round_trip(
        PaperIntent(symbol="BTCUSDT", side="buy", qty=1.0, decision_ts_s=2000, hold_s=3),
        _quotes(), fees=FEES,
    )
    assert trade.status == "ENTRY_NOT_FILLED" and trade.exit is None and trade.net_bps is None


def test_store_round_trips_quotes(tmp_path):
    store = MarketStreamStore(tmp_path / "s.db")
    store.upsert([{"symbol": "BTCUSDT", "ts_s": 5, "bid": 1.0, "bid_qty": 2.0, "ask": 1.1, "ask_qty": 3.0,
                   "buy_qty": 0.0, "sell_qty": 0.0, "trades": 0, "high": None, "low": None}])
    rows = store.load("BTCUSDT", start_s=0, end_s=10)
    assert [r["ts_s"] for r in rows] == [5] and rows[0]["ask"] == 1.1
