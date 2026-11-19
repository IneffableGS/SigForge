"""Tests for vision_minute_klines daily URL / REST parser / symbol purge helpers."""
from __future__ import annotations

import sqlite3
from datetime import date

from sigforge.layer1_data.sources import vision_minute_klines as vm


def test_urls_days_between_and_rest_parser():
    assert vm.daily_kline_1m_url("BTCUSDT", date(2026, 11, 18)).endswith("/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2026-11-18.zip")
    assert vm.monthly_kline_1m_url("ETHUSDT", "2026-10").endswith("/monthly/klines/ETHUSDT/1m/ETHUSDT-1m-2026-10.zip")
    days = vm.days_between(date(2026, 11, 16), date(2026, 11, 18))
    assert [d.isoformat() for d in days] == ["2026-11-16", "2026-11-17", "2026-11-18"]

    raw_rest = [
        [1763424000000, "100.0", "101.0", "99.5", "100.5", "12.3", 1763424059999, "1234.5"],
        [1763424060000, "100.5", "100.2", "99.0", "99.8", "5.0", 1763424119999, "500.0"],  # malformed high < open
    ]
    parsed = vm.parse_rest_klines_1m(raw_rest, "BTCUSDT")
    assert len(parsed) == 2
    assert vm.well_formed(parsed[0]) is True
    assert vm.well_formed(parsed[1]) is False


def test_delete_symbols_purges_klines_and_files(tmp_path):
    con = sqlite3.connect(":memory:")
    con.executescript(vm.SCHEMA)
    rows = [
        ("BTCUSDT", 1763424000000, 10.0, 11.0, 9.0, 10.5, 1.0, 10.5),
        ("QQQUSDT", 1763424000000, 500.0, 501.0, 499.0, 500.5, 2.0, 1000.0),
        ("XAUUSDT", 1763424000000, 2600.0, 2605.0, 2595.0, 2602.0, 3.0, 7800.0),
    ]
    con.executemany("INSERT INTO klines_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.executemany(
        "INSERT INTO files VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("BTCUSDT", "2026-10", "sha1", 10, 10, 0),
            ("QQQUSDT", "2026-10", "sha2", 10, 10, 0),
            ("XAUUSDT", "2026-10", "sha3", 10, 10, 0),
        ],
    )
    con.commit()

    removed = vm.delete_symbols(con, ["QQQUSDT", "XAUUSDT"])
    assert removed["QQQUSDT"] == {"klines_deleted": 1, "files_deleted": 1}
    assert removed["XAUUSDT"] == {"klines_deleted": 1, "files_deleted": 1}
    rem_syms = [r[0] for r in con.execute("SELECT DISTINCT symbol FROM klines_1m").fetchall()]
    assert rem_syms == ["BTCUSDT"]
    rem_files = [r[0] for r in con.execute("SELECT DISTINCT symbol FROM files").fetchall()]
    assert rem_files == ["BTCUSDT"]
