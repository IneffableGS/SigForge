"""Per-second accumulation of Binance futures bookTicker + aggTrade streams."""

import json

import pytest

from sigforge.layer1_data.stream_accumulation import (
    MarketStreamStore,
    SecondAggregator,
    parse_stream_message,
    stream_connections,
    stream_health,
    stream_urls,
    worst_health,
)


def _book(symbol: str, ms: int, bid: float, ask: float, u: int = 0) -> str:
    return json.dumps({"stream": f"{symbol.lower()}@bookTicker",
                       "data": {"e": "bookTicker", "s": symbol, "u": u, "b": str(bid), "B": "2.0",
                                "a": str(ask), "A": "3.0", "E": ms, "T": ms}})


def _trade(symbol: str, ms: int, price: float, qty: float, buyer_is_maker: bool) -> str:
    return json.dumps({"stream": f"{symbol.lower()}@aggTrade",
                       "data": {"e": "aggTrade", "s": symbol, "p": str(price), "q": str(qty),
                                "m": buyer_is_maker, "T": ms, "E": ms}})


def test_stream_urls_list_every_symbol():
    urls = stream_urls(["BTCUSDT", "ETHUSDT"])
    assert urls["book"].endswith("btcusdt@bookTicker/ethusdt@bookTicker")
    assert urls["trade"].endswith("btcusdt@aggTrade/ethusdt@aggTrade")


def test_book_streams_are_sharded_round_robin_and_trades_stay_on_one_connection():
    symbols = [f"S{i}USDT" for i in range(20)]
    urls = stream_connections(symbols)
    assert list(urls) == ["book0", "book1", "book2", "book3", "book0r", "book1r", "trade"]
    assert urls["book0r"] == urls["book0"] and urls["book1r"] == urls["book1"]
    books = [urls[f"book{i}"].split("streams=")[1].split("/") for i in range(4)]
    assert books[0] == ["s0usdt@bookTicker", "s4usdt@bookTicker", "s8usdt@bookTicker",
                        "s12usdt@bookTicker", "s16usdt@bookTicker"]
    assert sorted(x for shard in books for x in shard) == sorted(f"s{i}usdt@bookTicker" for i in range(20))
    assert all(urls[f"book{i}"].startswith("wss://fstream.binance.com/public/") for i in range(4))
    assert urls["trade"] == stream_urls(symbols)["trade"]


def test_a_small_universe_uses_one_book_connection():
    assert list(stream_connections(["BTCUSDT", "ETHUSDT"])) == ["book0", "book0r", "trade"]
    assert list(stream_connections(["A", "B", "C", "D", "E", "F"], redundant_book_shards=0)) == [
        "book0", "book1", "trade"]


def test_a_quote_from_a_lagging_redundant_connection_does_not_overwrite_a_newer_one():
    agg = SecondAggregator()
    for raw in (
        _book("BTCUSDT", 1_000_500, 100.2, 100.7, u=12),   # connection A
        _book("BTCUSDT", 1_000_100, 100.0, 100.5, u=10),   # connection B, behind
        _book("BTCUSDT", 1_000_500, 100.2, 100.7, u=12),   # B, duplicate of A
        _book("BTCUSDT", 1_000_500, 100.1, 100.6, u=11),   # same ms, older update
    ):
        agg.ingest(parse_stream_message(raw))
    (row,) = agg.flush(before_second=1001)
    assert (row["bid"], row["ask"]) == (100.2, 100.7)
    agg.ingest(parse_stream_message(_book("BTCUSDT", 1_000_100, 99.0, 99.5, u=1)))
    assert agg.flush(before_second=1001)[0]["bid"] == 99.0  # order is per open row only


def test_unparseable_or_foreign_messages_are_ignored():
    assert parse_stream_message("not json") is None
    assert parse_stream_message(json.dumps({"result": None, "id": 1})) is None
    assert parse_stream_message(json.dumps({"stream": "x", "data": {"e": "kline"}})) is None


def test_seconds_are_aggregated_and_only_completed_seconds_flush():
    agg = SecondAggregator()
    for raw in (
        _book("BTCUSDT", 1_000_100, 100.0, 100.5),
        _book("BTCUSDT", 1_000_900, 100.1, 100.6),   # last quote of second 1000 wins
        _trade("BTCUSDT", 1_000_200, 100.4, 1.5, buyer_is_maker=False),  # aggressive buy
        _trade("BTCUSDT", 1_000_300, 100.2, 0.5, buyer_is_maker=True),   # aggressive sell
        _trade("BTCUSDT", 1_001_100, 100.3, 1.0, buyer_is_maker=False),  # second 1001, still open
    ):
        agg.ingest(parse_stream_message(raw))

    rows = agg.flush(before_second=1001)
    assert rows == [{
        "symbol": "BTCUSDT", "ts_s": 1000, "bid": 100.1, "bid_qty": 2.0, "ask": 100.6, "ask_qty": 3.0,
        "buy_qty": 1.5, "sell_qty": 0.5, "trades": 2, "high": 100.4, "low": 100.2,
    }]
    assert agg.flush(before_second=1001) == []  # flushed once
    later = agg.flush(before_second=1002)
    assert len(later) == 1 and later[0]["ts_s"] == 1001 and later[0]["bid"] is None


def test_store_upsert_is_idempotent(tmp_path):
    store = MarketStreamStore(tmp_path / "streams.db")
    row = {"symbol": "BTCUSDT", "ts_s": 1000, "bid": 1.0, "bid_qty": 1.0, "ask": 1.1, "ask_qty": 1.0,
           "buy_qty": 0.0, "sell_qty": 0.0, "trades": 0, "high": None, "low": None}
    store.upsert([row])
    store.upsert([row])
    assert store.count("BTCUSDT") == 1


@pytest.mark.parametrize(
    ("age_s", "expected"),
    [(5, "healthy"), (121, "stale"), (601, "fatal")],
)
def test_stream_health_thresholds(age_s, expected):
    assert stream_health(last_event_ms=1_000_000, now_ms=1_000_000 + age_s * 1000) == expected


def test_no_event_yet_counts_from_start():
    assert stream_health(last_event_ms=None, now_ms=700_000, started_ms=0) == "fatal"


def test_one_dead_connection_is_not_hidden_by_a_live_one():
    now = 2_000_000
    book = stream_health(last_event_ms=now - 700_000, now_ms=now)
    trade = stream_health(last_event_ms=now - 1_000, now_ms=now)
    assert worst_health(book, trade) == "fatal"
    assert worst_health("healthy", "stale") == "stale"
    assert worst_health("healthy", "healthy") == "healthy"


def test_late_partial_rows_merge_instead_of_overwriting(tmp_path):
    store = MarketStreamStore(tmp_path / "streams.db")
    book = {"symbol": "BTCUSDT", "ts_s": 1000, "bid": 1.0, "bid_qty": 2.0, "ask": 1.1, "ask_qty": 3.0,
            "buy_qty": 0.5, "sell_qty": 0.0, "trades": 1, "high": 1.05, "low": 1.05}
    late_trades = {"symbol": "BTCUSDT", "ts_s": 1000, "bid": None, "bid_qty": None, "ask": None,
                   "ask_qty": None, "buy_qty": 1.0, "sell_qty": 2.0, "trades": 2, "high": 1.08, "low": 1.01}
    store.upsert([book])
    store.upsert([late_trades])
    assert store.row("BTCUSDT", 1000) == {
        "symbol": "BTCUSDT", "ts_s": 1000, "bid": 1.0, "bid_qty": 2.0, "ask": 1.1, "ask_qty": 3.0,
        "buy_qty": 1.5, "sell_qty": 2.0, "trades": 3, "high": 1.08, "low": 1.01,
    }


# OI-54 (2026-11-04): after a fatal heartbeat the collector logged fatal_exit but never
# exited -- a stream task that swallows its cancellation (Python 3.11 asyncio.wait_for)
# kept gather() waiting forever while it went on writing. Shutdown must be bounded.

def test_shutdown_returns_when_every_task_stops():
    import asyncio

    from sigforge.layer1_data.stream_accumulation import shutdown_tasks

    called = []

    async def scenario():
        task = asyncio.create_task(asyncio.sleep(3600))
        await asyncio.sleep(0)
        return await shutdown_tasks([task], grace_s=1.0, on_timeout=called.append)

    assert asyncio.run(scenario()) is True and called == []


def test_shutdown_calls_on_timeout_when_a_task_ignores_cancellation():
    import asyncio

    from sigforge.layer1_data.stream_accumulation import shutdown_tasks

    called = []

    async def stubborn():
        while True:
            try:
                await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                continue  # what a swallowed cancellation looks like

    async def scenario():
        task = asyncio.create_task(stubborn(), name="stubborn")
        await asyncio.sleep(0)
        return await shutdown_tasks([task], grace_s=0.2, on_timeout=called.append)

    loop = asyncio.new_event_loop()
    try:
        ok = loop.run_until_complete(scenario())
    finally:
        for task in asyncio.all_tasks(loop):  # the stubborn task never ends by itself
            task.get_coro().close()
        loop.close()
    assert ok is False and called == [["stubborn"]]


def test_stream_loop_does_not_use_wait_for():
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "scripts/ops/run_market_streams.py").read_text(encoding="utf-8")
    assert "asyncio.wait_for(" not in source  # swallows cancellations on Python 3.11
    assert "asyncio.timeout(" in source
