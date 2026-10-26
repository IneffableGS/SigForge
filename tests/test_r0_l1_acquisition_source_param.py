"""Task 6: additive ``source`` param so self-collected rows are never mislabeled."""

from __future__ import annotations

from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    ingest_book_ticker_file,
    iter_book_ticker_rows,
)
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore


HEADER = (
    "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
)


def _csv(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text(
        HEADER + "BTCUSDT,1000000,1000000,1,100.1,100.0,1\n",
        encoding="utf-8",
    )
    return p


def test_iter_rows_source_override(tmp_path) -> None:
    rows = list(
        iter_book_ticker_rows(
            _csv(tmp_path),
            source="binance-ws:binance-usds-m-futures:book_ticker",
        )
    )
    assert rows[0]["source"] == "binance-ws:binance-usds-m-futures:book_ticker"


def test_iter_rows_default_source_unchanged(tmp_path) -> None:
    rows = list(iter_book_ticker_rows(_csv(tmp_path)))
    assert rows[0]["source"].startswith("tardis:")


def test_ingest_passes_source_through(tmp_path) -> None:
    store = MicrostructureStore(tmp_path / "l1.db")
    ingest_book_ticker_file(
        store,
        _csv(tmp_path),
        source="binance-ws:binance-usds-m-futures:book_ticker",
    )
    row = store.latest_l1_row(symbol="BTC/USDT", ts_ms=2000)
    assert row["source"] == "binance-ws:binance-usds-m-futures:book_ticker"


def test_ingest_default_source_unchanged(tmp_path) -> None:
    store = MicrostructureStore(tmp_path / "l1.db")
    ingest_book_ticker_file(store, _csv(tmp_path))
    row = store.latest_l1_row(symbol="BTC/USDT", ts_ms=2000)
    assert row["source"].startswith("tardis:")
