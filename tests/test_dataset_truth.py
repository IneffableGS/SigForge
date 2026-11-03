"""Data layer Dataset Truth tests: reference-only aggregation (C-L1-01 / Q-01 / R-11)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.application.dataset_state import build_day_state_record
from sigforge.contracts.dataset_truth import (
    DatasetTruth,
    relative_dataset_path,
    utc_day_bounds,
)

SHA = "a" * 64
TS = "2026-09-27T00:00:00.000000Z"


def _state():
    return build_day_state_record(
        dataset_ref="dataset-1",
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="test-producer",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )


def test_missing_fields_are_reported_not_invented() -> None:
    truth = DatasetTruth(dataset_ref="dataset-1")
    missing = truth.missing_fields()
    assert "dataset_sha256" in missing
    assert "provider_id" in missing
    assert "state_record" in missing
    assert truth.present_fields() == {"dataset_ref": "dataset-1"}
    assert truth.has_byte_identity is False


def test_present_fields_are_just_the_references_given() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA,
        provider_id="binance-ws",
        source_tag="binance-ws:binance-usds-m-futures:book_ticker",
        symbols=["SOLUSDT", "BTCUSDT"],
        window_start_utc="2026-09-26T00:00:00Z",
        window_end_utc="2026-09-26T23:59:59.999999Z",
        state_record=_state(),
    )
    present = truth.present_fields()
    assert present["dataset_sha256"] == SHA
    assert present["provider_id"] == "binance-ws"
    assert present["symbols"] == ["BTCUSDT", "SOLUSDT"]  # normalized + sorted
    assert truth.has_byte_identity is True
    assert truth.state_record is not None and truth.state_record.is_sealed


def test_no_new_identity_is_minted() -> None:
    """Q-01: the aggregation holds references and mints no fingerprint."""
    truth = DatasetTruth(dataset_ref="dataset-1", dataset_sha256=SHA)
    assert not hasattr(truth, "fingerprint")
    assert not hasattr(truth, "dataset_truth_id")
    payload = truth.artifact_payload()
    assert payload["kind"] == "l1_dataset_truth"
    assert payload["references"]["dataset_sha256"] == SHA
    hex_values = [
        value
        for value in payload["references"].values()
        if isinstance(value, str) and len(value) == 64
    ]
    assert hex_values == [SHA]  # nothing new was derived


def test_window_accepts_only_canonical_timestamps() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        window_start_utc="2026-09-26T00:00:00+00:00",
    )
    assert truth.window_start_utc == "2026-09-26T00:00:00.000000Z"
    assert truth.window() is None  # half a window is not a window

    with pytest.raises(ValueError):
        DatasetTruth(dataset_ref="dataset-1", window_start_utc="2026-09-26T00:00:00")


def test_identity_references_must_be_hex64() -> None:
    with pytest.raises(ValueError):
        DatasetTruth(dataset_ref="dataset-1", dataset_sha256="not-a-hash")


def test_relative_path_rule_is_reused_from_l0() -> None:
    assert relative_dataset_path("data/a.csv") == "data/a.csv"
    with pytest.raises(Exception):
        relative_dataset_path("/abs/a.csv")
    with pytest.raises(Exception):
        relative_dataset_path("C:/abs/a.csv")


def test_utc_day_bounds_are_canonical() -> None:
    start, end = utc_day_bounds(datetime(2026, 9, 26, 13, 5, tzinfo=timezone.utc))
    assert start == "2026-09-26T00:00:00.000000Z"
    assert end == "2026-09-26T23:59:59.999999Z"
