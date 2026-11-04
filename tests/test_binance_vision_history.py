"""Data Vision monthly history for the historical holdout (two-stage evaluation, CHG-2026-11-015):
USDT-M daily klines (headerless before 2022), funding rates, and the bucket's symbol listing,
which keeps delisted and renamed perpetuals that the exchange API no longer shows."""
from __future__ import annotations

import io
import zipfile
from datetime import date

from sigforge.layer1_data.sources.binance_vision import (
    daily_kline_url,
    list_vision_symbols,
    monthly_file_url,
    parse_funding_rates,
    parse_klines_1d,
)


def _zip(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("f.csv", text)
    return buf.getvalue()


ROW = "1598918400000,11658.11,12061.07,11531.34,11930.18,211680.828,1599004799999,2514017351.09,688502,104458.17,1240634282.61,0\n"
HEADER = "open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n"


def test_monthly_urls():
    assert monthly_file_url("klines", "BTCUSDT", "2020-09") == \
        "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2020-09.zip"
    assert monthly_file_url("fundingRate", "ADAUSDT", "2021-01") == \
        "https://data.binance.vision/data/futures/um/monthly/fundingRate/ADAUSDT/ADAUSDT-fundingRate-2021-01.zip"


def test_daily_kline_url_fills_gaps_of_truncated_monthly_files():
    # e.g. the 2022-02 monthly 1d files of ~48 perpetuals end on 2022-02-25
    assert daily_kline_url("SOLUSDT", date(2022, 2, 26)) == \
        "https://data.binance.vision/data/futures/um/daily/klines/SOLUSDT/1d/SOLUSDT-1d-2022-02-26.zip"


def test_klines_with_and_without_header_give_the_same_rows():
    expected = [("BTCUSDT", "2020-09-01", 11930.18, 2514017351.09)]
    assert parse_klines_1d(_zip(ROW), "BTCUSDT") == expected
    assert parse_klines_1d(_zip(HEADER + ROW), "BTCUSDT") == expected


def test_funding_rates():
    text = "calc_time,funding_interval_hours,last_funding_rate\n1598918400000,8,0.00068848\n1598947200000,8,-0.0001\n"
    assert parse_funding_rates(_zip(text), "ADAUSDT") == [("ADAUSDT", 1598918400000, 0.00068848),
                                                           ("ADAUSDT", 1598947200000, -0.0001)]


def test_symbol_listing_follows_pagination():
    pages = {
        "": ("<ListBucketResult><IsTruncated>true</IsTruncated>"
             "<CommonPrefixes><Prefix>data/futures/um/monthly/klines/AUSDT/</Prefix></CommonPrefixes>"
             "<CommonPrefixes><Prefix>data/futures/um/monthly/klines/MATICUSDT/</Prefix></CommonPrefixes>"
             "<NextMarker>data/futures/um/monthly/klines/MATICUSDT/</NextMarker></ListBucketResult>"),
        "data/futures/um/monthly/klines/MATICUSDT/": (
            "<ListBucketResult><IsTruncated>false</IsTruncated>"
            "<CommonPrefixes><Prefix>data/futures/um/monthly/klines/ZRXUSDT/</Prefix></CommonPrefixes>"
            "</ListBucketResult>"),
    }
    seen = []

    def get(url):
        marker = url.split("marker=")[1] if "marker=" in url else ""
        seen.append(marker)
        return 200, pages[marker].encode()

    assert list_vision_symbols(get, "data/futures/um/monthly/klines/") == ["AUSDT", "MATICUSDT", "ZRXUSDT"]
    assert seen == ["", "data/futures/um/monthly/klines/MATICUSDT/"]
