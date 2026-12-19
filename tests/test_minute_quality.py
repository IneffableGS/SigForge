"""Read-only development minute QA on disposable test stores."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing

import pytest

from sigforge.application.minute_quality import minute_quality
from sigforge.application.settlement_coverage import END_MS, START_MS
from sigforge.layer1_data.sources.vision_minute_klines import MINUTE_MS, SCHEMA, ensure_taker_buy_column


def make_store(root, count=60, taker=True):
    p = root / "research/studies/minute_klines.db"
    p.parent.mkdir(parents=True)
    with closing(sqlite3.connect(p)) as db, db:
        db.executescript(SCHEMA)
        if taker:
            ensure_taker_buy_column(db)
        db.execute("INSERT INTO files VALUES ('A','2025-10',?,44640,44640,0)", ("a"*64,))
        row = (3201.62, 3210., 3123., 3199., 5., 16000.) + ((3.,) if taker else ())
        db.executemany("INSERT INTO klines_1m VALUES ('A',?," + ",".join("?" for _ in row) + ")",
                       [(START_MS + i * MINUTE_MS, *row) for i in range(count)])
    return p


def test_zero_turnover_is_not_missing_time_or_tradable_and_taker_is_optional(tmp_path):
    p = make_store(tmp_path)
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("UPDATE klines_1m SET volume=0,quote_volume=0,taker_buy_volume=0 WHERE ts=?", (START_MS,))
        db.execute("UPDATE klines_1m SET taker_buy_volume=NULL WHERE ts=?", (START_MS+MINUTE_MS,))
    before = p.read_bytes()
    x = minute_quality(tmp_path)
    assert before == p.read_bytes()
    a = x["symbols"]["A"]
    assert a["observed"] == 60 and a["usable_minutes"] == 59 and a["zero_volume"] == 1
    assert a["invalid_taker"] == 1 and a["missing_minutes"] == 532800-60
    assert a["missing_taker"] == 1 and a["first_excluded_open_ms"] == [START_MS]
    assert a["complete_buckets"] == {"15m": 3, "1h": 0, "4h": 0, "1d": 0}
    assert a["manifest"] == "INCOMPLETE"
    assert "3201.62" not in json.dumps(x)
    assert x["execution"] == "BLOCKED" and x["returns_computed"] is False


def test_inconsistent_ohlc_unknown_quote_and_unavailable_taker(tmp_path):
    p = make_store(tmp_path, taker=False)
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("UPDATE klines_1m SET low=3300 WHERE ts=?", (START_MS,))
        db.execute("UPDATE klines_1m SET quote_volume=NULL WHERE ts=?", (START_MS+MINUTE_MS,))
        db.execute("UPDATE klines_1m SET volume=? WHERE ts=?", (float("inf"), START_MS+2*MINUTE_MS))
        db.execute("UPDATE klines_1m SET high='bad' WHERE ts=?", (START_MS+3*MINUTE_MS,))
    a = minute_quality(tmp_path)["symbols"]["A"]
    assert a["invalid_price"] == 2 and a["invalid_quote"] == 1 and a["invalid_base"] == 1
    assert a["invalid_taker"] == 60 and a["usable_minutes"] == 56
    assert a["missing_taker"] == 60


def test_taker_out_of_range_is_distinct_from_missing_and_does_not_block_prices(tmp_path):
    p = make_store(tmp_path)
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("UPDATE klines_1m SET taker_buy_volume=volume+1 WHERE ts=?", (START_MS,))
        db.execute("INSERT INTO files VALUES ('X','2026-05-01','daily',1,1,0)")
    records = minute_quality(tmp_path)["symbols"]
    assert set(records) == {"A"}
    assert records["A"]["invalid_taker"] == 1 and records["A"]["missing_taker"] == 0
    assert records["A"]["usable_minutes"] == 60


def test_only_in_window_clocks_and_flags_bind_the_evidence(tmp_path):
    p = make_store(tmp_path)
    base = minute_quality(tmp_path)
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("INSERT INTO klines_1m(symbol,ts) VALUES ('A',?)", (END_MS,))
        db.execute("INSERT INTO files VALUES ('Z','2026-12','bad',-1,0,5)")
    assert base == minute_quality(tmp_path)
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("UPDATE files SET sha256='broken' WHERE symbol='A'")
    changed = minute_quality(tmp_path)
    assert changed["metadata_sha256"] != base["metadata_sha256"]
    assert changed["symbols"]["A"]["manifest"] == "INVALID"
    assert changed["symbols"]["A"]["complete_buckets"]["1h"] == 1
    with closing(sqlite3.connect(p)) as db, db:
        db.execute("UPDATE klines_1m SET ts=ts+1 WHERE ts=?", (START_MS,))
    with pytest.raises(ValueError, match="MISALIGNED"):
        minute_quality(tmp_path)
