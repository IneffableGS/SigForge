"""The quote source over the per-second stream store (``stream_store_quotes``, used for fill markouts). The paper
account it once fed was removed 2026-11-11 (CHG-2026-11-066)."""

from sigforge.application import quote_paper_account
from sigforge.application.quote_fill_model import Quote
from sigforge.application.quote_paper_account import stream_store_quotes
from sigforge.layer1_data.stream_accumulation import MarketStreamStore


def test_reads_quotes_from_the_stream_store(tmp_path):
    store = MarketStreamStore(tmp_path / "stream_1s.db")
    store.upsert([{"symbol": "BTCUSDT", "ts_s": 101, "bid": 99.0, "bid_qty": 5.0, "ask": 100.0, "ask_qty": 5.0,
                   "buy_qty": 0.0, "sell_qty": 0.0, "trades": 0, "high": None, "low": None}])
    quotes = stream_store_quotes(store)("BTCUSDT", 100, 110)
    assert quotes == [Quote(ts_s=101, bid=99.0, bid_qty=5.0, ask=100.0, ask_qty=5.0, high=None, low=None)]
    assert stream_store_quotes(store)("BTCUSDT", 102, 110) == []


def test_the_paper_account_itself_is_gone():
    assert not hasattr(quote_paper_account, "QuotePaperAccount")
