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


# two-stage batch 2 (HO-TAKER-4H): 4h bars with taker buy volume, spot and USD-M, monthly or daily files

def test_kline_file_urls_for_spot_and_futures_monthly_and_daily():
    from sigforge.layer1_data.sources.binance_vision import kline_file_url

    assert kline_file_url("spot", "BTCUSDT", "4h", "2020-01") == \
        "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/4h/BTCUSDT-4h-2020-01.zip"
    assert kline_file_url("um", "SOLUSDT", "4h", "2022-02-27") == \
        "https://data.binance.vision/data/futures/um/daily/klines/SOLUSDT/4h/SOLUSDT-4h-2022-02-27.zip"


def test_klines_keep_taker_buy_volume_and_normalize_microsecond_spot_stamps():
    from sigforge.layer1_data.sources.binance_vision import parse_klines

    ms = "1577836800000,7195.24,7245,7175.46,7225.01,2833.749,1577851199999,20445895.8,32476,1548.865,11176594.4,0\n"
    us = "1740787200000000,84349.95,85678.11,83824.78,85330.84,5097.797,1740801599999999,4.3e8,779615,2846.31,2.4e8,0\n"
    assert parse_klines(_zip(HEADER + ms), "BTCUSDT") == [("BTCUSDT", 1577836800000, 7225.01, 2833.749, 1548.865)]
    assert parse_klines(_zip(us), "BTCUSDT") == [("BTCUSDT", 1740787200000, 85330.84, 5097.797, 2846.31)]
