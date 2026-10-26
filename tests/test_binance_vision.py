"""OI-36: Binance Data Vision metrics / bookDepth ingestion (checksum, 5-minute shift, sampling)."""

import hashlib
import io
import json
import sqlite3
import zipfile
from datetime import date

import pytest

from sigforge.layer1_data.sources.binance_vision import (
    METRICS_SHIFT_MS,
    ChecksumMismatch,
    VisionStore,
    cross_check_open_interest,
    file_url,
    sync,
)

DAY = date(2026, 10, 24)
T0 = 1_792_800_000_000  # 2026-10-24T00:00Z


def _zip(name: str, text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, text)
    return buf.getvalue()


METRICS = ("create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,"
           "sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio\n"
           "2026-10-24 00:00:00,BTCUSDT,100.0,8000000.0,2.1,1.6,2.0,0.74\n"
           "2026-10-24 00:05:00,BTCUSDT,101.0,8080000.0,2.2,1.7,2.1,0.80\n")
DEPTH = ("timestamp,percentage,depth,notional\n"
         "2026-10-24 00:00:01,-1.00,10,800000\n2026-10-24 00:00:01,-5.00,50,4000000\n"
         "2026-10-24 00:00:31,-1.00,11,880000\n2026-10-24 00:05:02,-1.00,12,960000\n")


def _server(files: dict[str, bytes], *, bad_checksum: bool = False):
    def get(url: str):
        if url.endswith(".CHECKSUM"):
            body = files.get(url[: -len(".CHECKSUM")])
            if body is None:
                return 404, b""
            digest = "0" * 64 if bad_checksum else hashlib.sha256(body).hexdigest()
            return 200, f"{digest}  file.zip".encode()
        return (200, files[url]) if url in files else (404, b"")
    return get


def test_metrics_are_shifted_to_the_rest_timestamp_and_depth_is_sampled(tmp_path):
    files = {file_url("metrics", "BTCUSDT", DAY): _zip("m.csv", METRICS),
             file_url("bookDepth", "BTCUSDT", DAY): _zip("d.csv", DEPTH)}
    store = VisionStore(tmp_path / "vision.db")
    report = sync(store, ["BTCUSDT"], days=1, get=_server(files), today=date(2026, 10, 25))
    assert report["saved"] == 2 and not report["errors"]
    with sqlite3.connect(store.path) as conn:
        ts = [r[0] for r in conn.execute("SELECT ts_ms FROM metrics_5m ORDER BY ts_ms")]
        depth = conn.execute("SELECT ts_ms, percentage, depth FROM book_depth_5m ORDER BY ts_ms").fetchall()
    assert ts == [T0 + METRICS_SHIFT_MS, T0 + 2 * METRICS_SHIFT_MS]
    assert depth == [(T0, "-1.00", 10.0), (T0 + 300_000, "-1.00", 12.0)]  # first per bucket, level filter
    assert sync(store, ["BTCUSDT"], days=1, get=_server(files), today=date(2026, 10, 25))["already"] == 2


def test_bad_checksum_and_unpublished_days(tmp_path):
    files = {file_url("metrics", "BTCUSDT", DAY): _zip("m.csv", METRICS)}
    store = VisionStore(tmp_path / "vision.db")
    report = sync(store, ["BTCUSDT"], days=2, kinds=["metrics"], get=_server(files, bad_checksum=True),
                  today=date(2026, 10, 25))
    assert report["not_published"] == 1 and len(report["errors"]) == 1 and "ChecksumMismatch" in report["errors"][0]
    assert not store.has_file("metrics", "BTCUSDT", DAY)
    with pytest.raises(ChecksumMismatch):
        from sigforge.layer1_data.sources.binance_vision import verified_zip
        verified_zip(_server(files, bad_checksum=True), file_url("metrics", "BTCUSDT", DAY))


def test_cross_check_against_rest_open_interest(tmp_path):
    store = VisionStore(tmp_path / "vision.db")
    sync(store, ["BTCUSDT"], days=1, kinds=["metrics"],
         get=_server({file_url("metrics", "BTCUSDT", DAY): _zip("m.csv", METRICS)}), today=date(2026, 10, 25))
    rest = tmp_path / "derivatives_history.db"
    with sqlite3.connect(rest) as conn:
        conn.execute("CREATE TABLE derivative_points (series TEXT, symbol TEXT, period TEXT, ts INTEGER, payload TEXT)")
        conn.execute("INSERT INTO derivative_points VALUES ('open_interest','BTCUSDT','5m',?,?)",
                     (T0 + METRICS_SHIFT_MS, json.dumps({"sumOpenInterest": "100.0"})))
        conn.execute("INSERT INTO derivative_points VALUES ('open_interest','BTCUSDT','5m',?,?)",
                     (T0 + 2 * METRICS_SHIFT_MS, json.dumps({"sumOpenInterest": "102.0"})))
    out = cross_check_open_interest(store, rest)
    assert out["pairs"] == 2 and out["exact"] == 1 and 0.009 < out["max_rel_diff"] < 0.011
    assert out["mismatch_days"] == {"2026-10-24": 1}


def test_zero_open_interest_is_stored_as_null(tmp_path):
    from sigforge.layer1_data.sources.binance_vision import parse_metrics

    text = METRICS.replace("100.0,8000000.0", "0.0,0.0")
    rows = parse_metrics(_zip("m.csv", text), "BTCUSDT")
    assert rows[0][2] is None and rows[0][3] is None and rows[1][2] == 101.0
