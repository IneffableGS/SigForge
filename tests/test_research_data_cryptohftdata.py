"""Unit tests for the pinned CryptoHFTData research adapter (no network)."""

from __future__ import annotations

import datetime

import pandas as pd
import pytest

chd = pytest.importorskip("cryptohftdata")

from sigforge.research_data.cryptohftdata import (  # noqa: E402
    DEFAULT_API_BASE,
    PINNED_SDK_VERSION,
    CryptoHFTDataSource,
    FundingObjectProof,
    MissingDataError,
    SdkCompatibilityError,
)
from sigforge.research_data.errors import CryptoHFTDataError  # noqa: E402


def test_pinned_sdk_version_constant() -> None:
    assert PINNED_SDK_VERSION == "0.7.0"


def test_default_base_url_workaround() -> None:
    source = CryptoHFTDataSource()
    assert source._client.base_url == DEFAULT_API_BASE  # noqa: SLF001
    assert not source._client.base_url.endswith("/v1")


def test_base_url_v1_is_normalized() -> None:
    source = CryptoHFTDataSource(base_url="https://api.cryptohftdata.com/v1")
    assert source._client.base_url == "https://api.cryptohftdata.com"


def test_sdk_version_mismatch_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chd, "__version__", "9.9.9")
    with pytest.raises(SdkCompatibilityError):
        CryptoHFTDataSource()


def test_transport_defaults_to_api_without_key() -> None:
    source = CryptoHFTDataSource()
    assert source.has_api_key is False
    assert source.transport == "api"


def test_transport_s3_with_key() -> None:
    source = CryptoHFTDataSource(api_key="dummy-key")
    assert source.has_api_key is True
    assert source.transport == "s3"


def test_funding_object_key_format() -> None:
    source = CryptoHFTDataSource()
    key = source.funding_object_key("BTCUSDT", datetime.date(2026, 8, 20), 8)
    assert key == "binance_futures/2026-08-20/08/BTCUSDT_mark_price.parquet"


def test_funding_boundaries_window() -> None:
    source = CryptoHFTDataSource()
    start = int(datetime.datetime(2026, 8, 20, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    end = int(datetime.datetime(2026, 8, 20, 20, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    boundaries = source.funding_boundaries(start, end, hours=(0, 8, 16))
    hours = [h for _, h, _ in boundaries]
    assert hours == [0, 8, 16]


def test_fetch_funding_missing_object_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    source = CryptoHFTDataSource()

    def missing(*args, **kwargs):
        return None

    monkeypatch.setattr(source._client, "_download_single_file", missing)  # noqa: SLF001
    start = int(datetime.datetime(2026, 8, 20, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    with pytest.raises(MissingDataError):
        source.fetch_funding_rows("BTCUSDT", start_ms=start, end_ms=start, hours=[0])


def test_fetch_funding_rows_extracts_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    source = CryptoHFTDataSource()
    boundary = int(
        datetime.datetime(2026, 8, 20, tzinfo=datetime.timezone.utc).timestamp() * 1000
    )
    frame = pd.DataFrame(
        {
            "event_time": [boundary, boundary + 1],
            "next_funding_time": [boundary, boundary + 28_800_000],
            "funding_rate": [0.0001, 0.000123],
        }
    )

    def fake_download(key, *args, **kwargs):
        return frame

    monkeypatch.setattr(source._client, "_download_single_file", fake_download)  # noqa: SLF001
    rows = source.fetch_funding_rows("BTCUSDT", start_ms=boundary, end_ms=boundary, hours=[0])
    assert rows == [(boundary, 0.000123)]


def test_fetch_funding_boundary_returns_exact_object_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = CryptoHFTDataSource()
    boundary = int(
        datetime.datetime(2026, 8, 20, tzinfo=datetime.timezone.utc).timestamp() * 1000
    )
    frame = pd.DataFrame(
        {
            "event_time": [boundary],
            "next_funding_time": [boundary + 28_800_000],
            "funding_rate": [0.000123],
        }
    )
    seen: list[str] = []

    def fake_download(key, *args, **kwargs):
        seen.append(key)
        return frame

    monkeypatch.setattr(source._client, "_download_single_file", fake_download)  # noqa: SLF001
    result = source.fetch_funding_boundary("BTCUSDT", boundary_ms=boundary)
    assert result == (
        "binance_futures/2026-08-20/00/BTCUSDT_mark_price.parquet",
        boundary,
        0.000123,
    )
    assert seen == [result[0]]


def test_s3_funding_proof_requires_key() -> None:
    source = CryptoHFTDataSource()
    with pytest.raises(CryptoHFTDataError, match="requires an API key"):
        source.prove_funding_objects_s3(
            boundaries=[],
            symbols=("BTC",),
        )


def test_funding_object_proof_evidence_has_no_secret_surface() -> None:
    proof = FundingObjectProof(
        object_key="binance_futures/2026-08-20/00/BTCUSDT_mark_price.parquet",
        boundary_ms=1_775_923_200_000,
        symbol="BTCUSDT",
        listed_size_bytes=123,
        downloaded_size_bytes=123,
        parsed_size_bytes=123,
        sha256="a" * 64,
        source_rows=10,
        funding_time_ms=1_775_923_200_000,
        funding_rate=0.0001,
    )
    evidence = proof.evidence()
    assert evidence["object_key"].endswith("BTCUSDT_mark_price.parquet")
    assert evidence["sha256"] == "a" * 64
    assert set(evidence).isdisjoint({"api_key", "credentials", "secret", "token"})


def test_fetch_funding_rows_wrong_interval_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    source = CryptoHFTDataSource()
    boundary = int(
        datetime.datetime(2026, 8, 20, tzinfo=datetime.timezone.utc).timestamp() * 1000
    )
    frame = pd.DataFrame(
        {
            "event_time": [boundary],
            "next_funding_time": [boundary + 999_999],  # not 8h ahead
            "funding_rate": [0.0001],
        }
    )

    def fake_download(key, *args, **kwargs):
        return frame

    monkeypatch.setattr(source._client, "_download_single_file", fake_download)  # noqa: SLF001
    with pytest.raises(CryptoHFTDataError):
        source.fetch_funding_rows("BTCUSDT", start_ms=boundary, end_ms=boundary, hours=[0])
