"""Conflict-resolution regression: l1_acquisition must read real gzip CSV."""

from __future__ import annotations

import gzip

from sigforge.layer7_evolution.research.book_ticker_acquisition import (
    ingest_book_ticker_file,
    iter_book_ticker_rows,
    scan_book_ticker_file,
)
from sigforge.layer7_evolution.research.microstructure import MicrostructureStore


HEADER = (
    "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
)


def _gzip_csv(tmp_path) -> object:
    p = tmp_path / "x.csv.gz"
    with gzip.open(p, "wt", encoding="utf-8", newline="") as f:
        f.write(HEADER)
        f.write("BTCUSDT,1000000,1000000,1,100.1,100.0,1\n")
        f.write("BTCUSDT,2000000,2000000,1,100.1,100.0,1\n")
    return p


def _plain_csv(tmp_path) -> object:
    p = tmp_path / "y.csv"
    p.write_text(
        HEADER + "BTCUSDT,1000000,1000000,1,100.1,100.0,1\n",
        encoding="utf-8",
    )
    return p


def test_scan_reads_real_gzip_csv(tmp_path) -> None:
    stats = scan_book_ticker_file(_gzip_csv(tmp_path))
    assert stats["raw_rows"] == 2
    assert stats["valid_spread_rows"] == 2
    assert stats["malformed_rows"] == 0


def test_iter_reads_real_gzip_csv(tmp_path) -> None:
    rows = list(iter_book_ticker_rows(_gzip_csv(tmp_path)))
    assert len(rows) == 2
    assert rows[0]["symbol"] == "BTC/USDT"


def test_ingest_reads_real_gzip_csv(tmp_path) -> None:
    store = MicrostructureStore(tmp_path / "l1.db")
    result = ingest_book_ticker_file(
        store,
        _gzip_csv(tmp_path),
        source="binance-ws:binance-usds-m-futures:book_ticker",
    )
    assert result["inserted"] == 2
    assert result["rejected"] == []


def test_plain_csv_behavior_unchanged(tmp_path) -> None:
    stats = scan_book_ticker_file(_plain_csv(tmp_path))
    assert stats["raw_rows"] == 1
    assert stats["valid_spread_rows"] == 1
