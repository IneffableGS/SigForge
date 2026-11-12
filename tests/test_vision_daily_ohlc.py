"""The daily open / high / low / volume store (HG-RESEARCH-AUTHORING-1111, CHG-2026-11-072): the same Data Vision
files read again, a row kept only when it is the close store's bar, every file asked for recorded."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime, timezone

import pytest

from sigforge.layer1_data.sources import vision_daily_ohlc as vo
from tests.conftest import REPO_ROOT

HEADER = "open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore"


def _ms(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _line(day: str, open_=10.0, high=12.0, low=9.0, close=11.0, volume=100.0, quote=1100.0, trades=7, taker=40.0,
          taker_quote=450.0) -> str:
    return f"{_ms(day)},{open_},{high},{low},{close},{volume},{_ms(day) + 86_399_999},{quote},{trades},{taker},{taker_quote},0"


def _zip(lines: list[str], header: bool = True) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("bars.csv", "\n".join(([HEADER] if header else []) + lines) + "\n")
    return buffer.getvalue()


def test_a_kline_file_gives_every_column_with_or_without_a_header():
    body = _zip([_line("2024-01-01"), _line("2024-01-02", close=11.5, quote=1150.0)])
    rows = vo.parse_klines_1d_ohlc(body, "AUSDT")
    assert rows[0] == ("AUSDT", "2024-01-01", 10.0, 12.0, 9.0, 11.0, 100.0, 1100.0, 7, 40.0, 450.0)
    assert [r[1] for r in rows] == ["2024-01-01", "2024-01-02"]
    assert vo.parse_klines_1d_ohlc(_zip([_line("2021-05-01")], header=False), "AUSDT")[0][1] == "2021-05-01"
    micro = _line("2025-02-01").replace(str(_ms("2025-02-01")), str(_ms("2025-02-01") * 1000), 1)
    assert vo.parse_klines_1d_ohlc(_zip([micro]), "AUSDT")[0][1] == "2025-02-01"  # microsecond stamps


def test_a_rest_answer_keeps_only_the_days_asked_for():
    def bar(day):
        return [_ms(day), "10", "12", "9", "11", "100", _ms(day) + 86_399_999, "1100", 7, "40", "450", "0"]

    body = json.dumps([bar("2026-10-28"), bar("2026-10-29")]).encode()
    rows = vo.parse_rest_klines_ohlc(body, "AUSDT", ["2026-10-28"])
    assert rows == [("AUSDT", "2026-10-28", 10.0, 12.0, 9.0, 11.0, 100.0, 1100.0, 7, 40.0, 450.0)]
    assert vo.parse_rest_klines_ohlc(b"{not json", "AUSDT", ["2026-10-28"]) == []
    assert vo.parse_rest_klines_ohlc(b'{"code": -1121}', "AUSDT", ["2026-10-28"]) == []


@pytest.mark.parametrize("over, ok", [
    ({}, True), ({"high": 10.5}, False), ({"low": 10.5}, False), ({"open_": 0.0}, False), ({"volume": -1.0}, False),
    ({"taker": 101.0}, False), ({"taker_quote": 1200.0}, False), ({"close": float("nan")}, False),
    ({"taker": 100.0, "taker_quote": 1100.0}, True),
])
def test_a_bar_must_be_well_formed(over, ok):
    row = vo.parse_klines_1d_ohlc(_zip([_line("2024-01-01", **over)]), "AUSDT")[0]
    assert vo.well_formed(row) is ok


def test_only_the_close_stores_bar_is_kept():
    rows = vo.parse_klines_1d_ohlc(_zip([_line("2024-01-01"), _line("2024-01-02", close=11.5, quote=1150.0),
                                         _line("2024-01-03"), _line("2024-01-04", high=5.0)]), "AUSDT")
    bars = {"2024-01-01": (11.0, 1100.0), "2024-01-02": (11.4, 1150.0), "2024-01-04": (11.0, 1100.0)}
    kept, dropped = vo.consistent_rows(rows, bars)
    assert [r[1] for r in kept] == ["2024-01-01"]  # another close, a day the store lacks, a malformed bar
    assert dropped == 3
    assert vo.consistent_rows(rows[:1], {"2024-01-01": (11.0 * (1 + 1e-14), 1100.0)})[1] == 0  # float noise only


def test_months_and_day_starts():
    assert vo.months_of(["2024-02-01", "2024-01-31", "2024-01-30", "2024-01-31"]) == {
        "2024-01": ["2024-01-30", "2024-01-31"], "2024-02": ["2024-02-01"]}
    assert vo.day_start_ms("2024-01-01") == _ms("2024-01-01")


# --- the download ------------------------------------------------------------------------------------------------------

def _script():
    spec = importlib.util.spec_from_file_location("download_daily_ohlc", REPO_ROOT / "scripts/research/download_daily_ohlc.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _close_store(tmp_path, bars):
    root = tmp_path / "research" / "universe100"
    root.mkdir(parents=True)
    with closing(sqlite3.connect(root / "perp_daily.db")) as conn, conn:
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL)")
        conn.executemany("INSERT INTO daily_bars VALUES (?, ?, ?, ?)", bars)
    return root


class FakeVision:
    """Monthly and daily files by URL (with their checksums), and REST bars by (symbol, start)."""

    def __init__(self, files: dict[str, bytes], rest: dict[tuple[str, int], list] | None = None) -> None:
        self.files, self.rest, self.calls = files, rest or {}, []

    def __call__(self, url: str) -> tuple[int, bytes]:
        self.calls.append(url)
        if "/fapi/v1/klines" in url:
            symbol = url.split("symbol=")[1].split("&")[0]
            start = int(url.split("startTime=")[1].split("&")[0])
            return 200, json.dumps(self.rest.get((symbol, start), [])).encode()
        if url.endswith(".CHECKSUM"):
            body = self.files.get(url[:-9])
            return (200, f"{hashlib.sha256(body).hexdigest()}  file.zip".encode()) if body is not None else (404, b"")
        body = self.files.get(url)
        return (200, body) if body is not None else (404, b"")


def _url(symbol, period):
    freq = "monthly" if len(period) == 7 else "daily"
    return f"https://data.binance.vision/data/futures/um/{freq}/klines/{symbol}/1d/{symbol}-1d-{period}.zip"


def test_monthly_then_daily_then_rest_and_a_second_run_asks_for_nothing(tmp_path):
    bars = [("AUSDT", "2024-01-01", 11.0, 1100.0), ("AUSDT", "2024-01-02", 11.5, 1150.0),
            ("AUSDT", "2024-02-01", 12.0, 1200.0),  # no monthly file: comes from the daily file
            ("AUSDT", "2024-02-02", 12.5, 1250.0),  # neither: comes from REST
            ("AUSDT", "2024-02-03", 13.0, 1300.0),  # nowhere: stays missing
            ("BUSDT", "2024-01-01", 5.0, 500.0)]    # the file's bar differs from the close store's
    root = _close_store(tmp_path, bars)
    vision = FakeVision(
        files={_url("AUSDT", "2024-01"): _zip([_line("2024-01-01"), _line("2024-01-02", close=11.5, quote=1150.0)]),
               _url("AUSDT", "2024-02-01"): _zip([_line("2024-02-01", close=12.0, high=13.0, quote=1200.0)]),
               _url("BUSDT", "2024-01"): _zip([_line("2024-01-01", close=5.1, low=4.0, open_=5.0, high=6.0, quote=500.0)])},
        rest={("AUSDT", _ms("2024-02-02")): [[_ms("2024-02-02"), "12", "13", "11", "12.5", "100", 0, "1250", 9, "50", "600", "0"]]})
    module = _script()
    report = module.run(tmp_path, workers=2, all_symbols=True, get=vision)
    assert report["steps"]["monthly"] == {"files": 3, "missing": 1, "errors": 0}  # AUSDT 2024-02 has no monthly file
    assert report["steps"]["daily"]["files"] == 4 and report["steps"]["daily"]["missing"] == 3
    assert report["steps"]["rest"]["stored"] == 1 and report["steps"]["rest"]["not_served"] == 2
    assert report["bars_in_close_store"] == 6 and report["bars_stored"] == 4 and report["rows_left_out_as_differing"] == 1
    with closing(sqlite3.connect(root / vo.OHLC_DB)) as conn:
        stored = conn.execute("SELECT symbol, day, open, high, low, close FROM daily_ohlc ORDER BY symbol, day").fetchall()
        files = dict(conn.execute("SELECT kind || ':' || symbol || ':' || period, stored FROM files").fetchall())
    assert stored == [("AUSDT", "2024-01-01", 10.0, 12.0, 9.0, 11.0), ("AUSDT", "2024-01-02", 10.0, 12.0, 9.0, 11.5),
                      ("AUSDT", "2024-02-01", 10.0, 13.0, 9.0, 12.0), ("AUSDT", "2024-02-02", 12.0, 13.0, 11.0, 12.5)]
    assert files["klines:BUSDT:2024-01"] == 0 and files["klines:AUSDT:2024-02"] == 0  # differing; not published
    assert json.loads((root / "ohlc_status.json").read_text(encoding="utf-8"))["coverage"] == pytest.approx(4 / 6)

    before = len(vision.calls)
    again = module.run(tmp_path, workers=2, all_symbols=True, get=vision)
    assert len(vision.calls) == before and again["bars_stored"] == 4  # everything asked for is on record


def test_a_tampered_file_is_refused_by_its_checksum_and_asked_again_next_time(tmp_path):
    _close_store(tmp_path, [("AUSDT", "2024-01-01", 11.0, 1100.0)])
    good = _zip([_line("2024-01-01")])

    class Tampered(FakeVision):
        def __call__(self, url):
            status, body = super().__call__(url)
            return (status, body + b"x") if url.endswith(".zip") and self.broken else (status, body)

    vision = Tampered({_url("AUSDT", "2024-01"): good})
    vision.broken = True
    module = _script()
    report = module.run(tmp_path, workers=1, all_symbols=True, get=vision, rest=False)
    assert report["steps"]["monthly"]["errors"] == 1 and report["bars_stored"] == 0
    vision.broken = False
    assert module.run(tmp_path, workers=1, all_symbols=True, get=vision, rest=False)["bars_stored"] == 1
