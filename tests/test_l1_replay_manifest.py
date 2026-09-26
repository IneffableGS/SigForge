"""Replay Manifest tests (C-L1-09 / Q-06): a replay never re-acquires data."""

from __future__ import annotations

import pytest

from sigforge.contracts.l1_replay_manifest import (
    REASON_REPLAY_SOURCE_NOT_LOCAL,
    ReplayManifest,
)

TS = "2026-09-27T00:00:00.000000Z"


def _manifest(**overrides) -> ReplayManifest:
    kwargs = dict(
        replay_ref="replay-1",
        dataset_ref="book-ticker-solusdt-20260926",
        dataset_byte_identity="a" * 64,
        dataset_logical_identity="b" * 64,
        provider_id="binance-ws",
        normalization_version="normalization-v1",
        clock_semantics="venue_event_time",
        state_ref="l1-dataset-state-1",
        requirement_ref="req-1",
        replay_source=(
            "data/worm/binance-futures/book_ticker/SOLUSDT/SOLUSDT-2026-09-26.csv.gz",
        ),
        produced_at_utc=TS,
        producer_identity="test-producer",
    )
    kwargs.update(overrides)
    return ReplayManifest(**kwargs)


def test_replay_manifest_binds_the_dataset_it_replays() -> None:
    manifest = _manifest()
    payload = manifest.to_payload()
    assert payload["dataset_byte_identity"] == "a" * 64
    assert payload["provider_id"] == "binance-ws"
    assert payload["normalization_version"] == "normalization-v1"
    assert payload["clock_semantics"] == "venue_event_time"
    assert payload["state_ref"] == "l1-dataset-state-1"


def test_replay_source_must_be_local() -> None:
    with pytest.raises(ValueError, match=REASON_REPLAY_SOURCE_NOT_LOCAL):
        _manifest(replay_source=("https://data.example/dataset.csv.gz",))


def test_replay_source_is_required() -> None:
    with pytest.raises(ValueError, match="REPLAY_SOURCE_REQUIRED"):
        _manifest(replay_source=())


def test_identity_references_must_be_hex64() -> None:
    with pytest.raises(ValueError, match="64-char hex"):
        _manifest(dataset_byte_identity="not-a-hash")
