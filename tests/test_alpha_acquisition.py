from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.acquisition import (
    acquire_sol_raw_dataset,
    fetch_binance_funding,
    fetch_binance_klines,
    fetch_binance_oi_hist,
)


def _kline(open_time_ms: int, close: str = "100.0") -> list:
    """One Binance fapi kline row: [openTime, o,h,l,c,vol,closeTime,...]."""
    return [
        open_time_ms,
        "99.0",
        "101.0",
        "98.0",
        close,
        "10.5",
        open_time_ms + 3_600_000,
        "1050.0",
        42,
        "0",
        "0",
        "0",
    ]


def test_fetch_klines_paginates_and_concatenates() -> None:
    calls: list[dict] = []

    def fake_get(params: dict) -> list:
        calls.append(params)
        start = int(params["startTime"])
        if start == 0:
            return [_kline(0), _kline(3_600_000)]
        return [_kline(7_200_000)]

    rows = fetch_binance_klines(
        "SOLUSDT", "1h", start_ms=0, end_ms=10_800_000, http_get=fake_get
    )
    assert len(rows) == 3
    assert [r["open_time_ms"] for r in rows] == [0, 3_600_000, 7_200_000]
    assert len(calls) == 2


def test_fetch_klines_filters_unclosed_candle() -> None:
    def fake_get(params: dict) -> list:
        # close_time in the future -> candle not yet closed
        return [[0, "99", "101", "98", "100", "10", 9_999_999_999_999, "1050", 1, "0", "0", "0"]]

    rows = fetch_binance_klines(
        "SOLUSDT", "1h", start_ms=0, end_ms=3_600_000, http_get=fake_get, now_ms=1_000_000
    )
    assert rows == []


def test_fetch_funding_paginates() -> None:
    def fake_get(params: dict) -> list:
        start = int(params.get("startTime") or 0)
        if start == 0:
            return [
                {"fundingTime": 0, "fundingRate": "0.0001"},
                {"fundingTime": 28_800_000, "fundingRate": "-0.0002"},
            ]
        return [{"fundingTime": 57_600_000, "fundingRate": "0.0003"}]

    rows = fetch_binance_funding(
        "SOLUSDT", start_ms=0, end_ms=86_400_000, http_get=fake_get
    )
    assert len(rows) == 3
    assert rows[-1]["funding_time_ms"] == 57_600_000


def test_fetch_oi_hist_returns_recent() -> None:
    def fake_get(params: dict) -> list:
        assert params["period"] == "1h"
        return [
            {"timestamp": 1_000_000, "sumOpenInterest": "10.0", "sumOpenInterestValue": "750.0"}
        ]

    rows = fetch_binance_oi_hist("SOLUSDT", http_get=fake_get)
    assert rows == [
        {"timestamp_utc": "1970-01-01T00:16:40+00:00", "sum_open_interest": 10.0}
    ]


def test_acquire_sol_raw_dataset_writes_csv_and_manifest(tmp_path: Path) -> None:
    def fake_get(params: dict) -> list:
        url = str(params.get("url", ""))
        if "klines" in url:
            return [_kline(1_700_000_000_000)]
        if "fundingRate" in url:
            return [{"fundingTime": 1_700_000_000_000, "fundingRate": "0.0001"}]
        return [{"timestamp": 1_700_000_000_000, "sumOpenInterest": "12.3", "sumOpenInterestValue": "900"}]

    manifest = acquire_sol_raw_dataset(
        tmp_path, end_ms=1_700_003_600_000, http_get=fake_get, now_ms=9_999_999_999_999
    )
    assert manifest["symbol"] == "SOL/USDT"
    assert manifest["series"]["klines_1h"]["rows"] == 1
    assert (tmp_path / "raw" / "klines_1h.csv").exists()
    assert (tmp_path / "raw" / "funding.csv").exists()
    assert (tmp_path / "raw" / "open_interest_1h.csv").exists()
    manifest_path = tmp_path / "manifest.json"
    assert manifest_path.exists()
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert payload["source"] == "binance_fapi"


def test_acquire_is_deterministic_and_idempotent(tmp_path: Path) -> None:
    def fake_get(params: dict) -> list:
        url = str(params.get("url", ""))
        if "klines" in url:
            return [_kline(1_700_000_000_000)]
        if "fundingRate" in url:
            return [{"fundingTime": 1_700_000_000_000, "fundingRate": "0.0001"}]
        return [{"timestamp": 1_700_000_000_000, "sumOpenInterest": "12.3", "sumOpenInterestValue": "900"}]

    m1 = acquire_sol_raw_dataset(
        tmp_path, end_ms=1_700_003_600_000, http_get=fake_get, now_ms=9_999_999_999_999
    )
    m2 = acquire_sol_raw_dataset(
        tmp_path, end_ms=1_700_003_600_000, http_get=fake_get, now_ms=9_999_999_999_999
    )
    assert m1["series"] == m2["series"]
    csv1 = (tmp_path / "raw" / "klines_1h.csv").read_text(encoding="utf-8")
    csv2 = (tmp_path / "raw" / "klines_1h.csv").read_text(encoding="utf-8")
    assert csv1 == csv2
