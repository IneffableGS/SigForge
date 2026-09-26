"""Measurement vs market-data identity tests (C-L1-07 / HG-L1-3 / Q-07)."""

from __future__ import annotations

import pytest

from sigforge.contracts.l1_dataset_identity_kind import (
    DatasetIdentityKind,
    MeasurementDatasetBinding,
)

DECLARATION = "c" * 64
BYTES = "d" * 64


def test_bound_binding_names_both_sides_separately() -> None:
    binding = MeasurementDatasetBinding(
        measurement_dataset_ref="BM-EDGE-FUTURES-ROUNDTRIP-1-MEASUREMENT-DATASET",
        declaration_identity=DECLARATION,
        binds_market_data=True,
        market_data_dataset_ref="book-ticker-solusdt-20260926",
        market_data_byte_identity=BYTES,
        market_data_provider_id="binance-ws",
    )
    answers = binding.answers()
    assert answers["q1_what_is_the_declaration"] == DECLARATION
    assert answers["q2_which_market_data_was_used"] == BYTES
    assert binding.declaration_is_not_byte_identity is True


def test_declaration_identity_may_never_be_the_byte_identity() -> None:
    with pytest.raises(ValueError, match="must never equal the market-data byte"):
        MeasurementDatasetBinding(
            measurement_dataset_ref="unit-measurement",
            declaration_identity=DECLARATION,
            binds_market_data=True,
            market_data_dataset_ref="ds",
            market_data_byte_identity=DECLARATION,
            market_data_provider_id="binance-ws",
        )


def test_bound_binding_requires_the_full_market_data_reference() -> None:
    with pytest.raises(ValueError, match="must name"):
        MeasurementDatasetBinding(
            measurement_dataset_ref="unit-measurement",
            declaration_identity=DECLARATION,
            binds_market_data=True,
            market_data_dataset_ref="ds",
        )


def test_unbound_declaration_carries_no_market_data_reference() -> None:
    unbound = MeasurementDatasetBinding(
        measurement_dataset_ref="unit-measurement",
        declaration_identity=DECLARATION,
        binds_market_data=False,
        note="real market data lives in the execution/arrival-BBO plane",
    )
    assert unbound.answers()["q2_which_market_data_was_used"] is None

    with pytest.raises(ValueError, match="must not carry market data references"):
        MeasurementDatasetBinding(
            measurement_dataset_ref="unit-measurement",
            declaration_identity=DECLARATION,
            binds_market_data=False,
            market_data_byte_identity=BYTES,
        )


def test_identity_kinds_are_explicit_and_distinct() -> None:
    kinds = {kind.value for kind in DatasetIdentityKind}
    assert kinds == {
        "MARKET_DATA_BYTE",
        "MARKET_DATA_LOGICAL",
        "MEASUREMENT_DATASET",
        "RESEARCH_DATASET",
        "REPLAY",
    }


def test_byte_identity_must_be_hex64() -> None:
    with pytest.raises(ValueError, match="64-char lowercase hex"):
        MeasurementDatasetBinding(
            measurement_dataset_ref="unit-measurement",
            declaration_identity="not-a-hash",
            binds_market_data=False,
        )
