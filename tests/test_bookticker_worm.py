"""Task 3: WORM per-symbol per-UTC-day writers (raw JSONL + normalized CSV)."""

from __future__ import annotations

import gzip
import json
import os
from datetime import datetime, timezone

import pytest

from sigforge.layer1_data.sources.bookticker.worm import (
    DayWriter,
    normalized_csv_path,
    raw_jsonl_path,
    utc_day_of,
)
from pathlib import Path


DAY = datetime(2026, 8, 21, tzinfo=timezone.utc)


def _read_raw(root, symbol: str = "BTCUSDT") -> list[dict]:
    with gzip.open(raw_jsonl_path(root, DAY, symbol), "rt", encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def _read_csv(root, symbol: str = "BTCUSDT") -> str:
    with gzip.open(normalized_csv_path(root, DAY, symbol), "rt", encoding="utf-8") as f:
        return f.read()


def test_paths_and_rotation() -> None:
    assert utc_day_of(1787325893916) == datetime(2026, 8, 21, tzinfo=timezone.utc)
    assert raw_jsonl_path("root", DAY, "BTCUSDT") == (
        Path("root") / "raw" / "2026-08-21" / "BTCUSDT.jsonl.gz"
    )
    assert normalized_csv_path("root", DAY, "BTCUSDT") == (
        Path("root") / "binance-futures" / "book_ticker" / "BTCUSDT"
        / "BTCUSDT-2026-08-21.csv.gz"
    )


def test_day_writer_appends_and_closes(tmp_path) -> None:
    w = DayWriter(tmp_path, DAY, "BTCUSDT")
    w.write_raw_line('{"x":1}')
    w.write_raw_line('{"x":2}')
    w.write_csv_row(["BTCUSDT", "1000", "1000", "1", "2", "1.9", "1"])
    w.close()
    assert _read_raw(tmp_path) == [{"x": 1}, {"x": 2}]
    text = _read_csv(tmp_path)
    assert text.startswith(
        "symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount\n"
    )
    assert "BTCUSDT,1000,1000,1,2,1.9,1" in text


def test_writer_refuses_to_reopen_existing_day(tmp_path) -> None:
    w1 = DayWriter(tmp_path, DAY, "BTCUSDT")
    w1.write_csv_row(["BTCUSDT", "1000", "1000", "1", "2", "1.9", "1"])
    w1.write_raw_line('{"u":1}')
    w1.close()

    with pytest.raises(FileExistsError, match="WORM"):
        DayWriter(tmp_path, DAY, "BTCUSDT")


def test_flush_writes_bytes_to_disk_mid_run(tmp_path) -> None:
    w = DayWriter(tmp_path, DAY, "BTCUSDT")
    for i in range(500):
        w.write_raw_line(f'{{"u":{i},"s":"BTCUSDT"}}')
    # Buffered gzip text writers do not hit the OS until flush/close.
    assert os.path.getsize(w.raw_path) == 0
    w.flush()
    assert os.path.getsize(w.raw_path) > 0
    w.close()
