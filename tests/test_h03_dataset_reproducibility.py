"""STOP-02 fact lock: H03 frozen dataset carries an in-progress final candle.

READ-ONLY. No production code is touched and no network call is made: every
assertion is derived from artifacts already stored in the run root.
"""

from __future__ import annotations

import json
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.application.dataset_manifest import (
    build_dataset_identity,
    verify_dataset_identity,
)
from sigforge.application.canonical_research_measurement import (
    measure_event_direction_oos,
)
from sigforge.layer2_factor.ma_crossover import detect_crossover_events

RUN_ROOT = Path("data/foundation_runs/vs02b-h03")
BARS_PATH = RUN_ROOT / "dataset" / "bars.jsonl"
REPLAY_PATH = RUN_ROOT / "replay_manifest.json"
REQUIREMENTS_PATH = Path("config/research/requirements.jsonl")
RUNS_DIR = RUN_ROOT / "research_runs"
CONTRACT_PATH = RUN_ROOT / "statistical_contract" / "statistical_contract.json"

LOCKED_DATASET_REF = "binance-spot-btcusdt-1h-1787000400000-1790596800000"
LOCKED_DATASET_SHA256 = "8484801bb3d9045f6dd03297ea12b6d591ceeb662ca1a5c332b9898495643cff"
LOCKED_LOGICAL_IDENTITY = "f0c87c50f7c929e81040e9b5644249e38dd003ae7a649b5a7e45445a103f599b"
LOCKED_LOCK_SHA256 = "ac8f51f47d0ec0e35f864ea46e959199e5ea393e937472dff5618b644d4df0aa"
FINAL_CANDLE_MS = 1790596800000
WINDOW = {"first": "2026-08-17T21:00:00+00:00", "last": "2026-09-28T12:00:00+00:00"}
HORIZON = 9


def _need() -> None:
    if not BARS_PATH.is_file():
        pytest.skip("H03 run artifacts not present in this checkout")


def _bars() -> list[dict]:
    return [
        json.loads(line)
        for line in BARS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


# --- the frozen dataset is byte-bound and still intact ------------------------


def test_frozen_dataset_identity_recomputes_and_bytes_are_intact() -> None:
    _need()
    rows = _bars()
    identity = build_dataset_identity(
        dataset_ref=LOCKED_DATASET_REF,
        files=["bars.jsonl"],
        lock_sha256=LOCKED_LOCK_SHA256,
        root=RUN_ROOT / "dataset",
        dataset_window=WINDOW,
        rows=len(rows),
    )
    assert len(rows) == 1000
    assert identity.dataset_sha256 == LOCKED_DATASET_SHA256
    assert identity.dataset_identity_fingerprint == LOCKED_LOGICAL_IDENTITY
    ok, reasons = verify_dataset_identity(identity, root=RUN_ROOT / "dataset")
    assert ok is True
    assert reasons == ()


def test_replay_manifest_binds_the_frozen_bytes_and_never_reacquires() -> None:
    _need()
    manifest = json.loads(REPLAY_PATH.read_text(encoding="utf-8"))
    assert manifest["dataset_byte_identity"] == LOCKED_DATASET_SHA256
    assert manifest["dataset_logical_identity"] == LOCKED_LOGICAL_IDENTITY
    assert manifest["dataset_ref"] == LOCKED_DATASET_REF
    assert manifest["provider_id"] == "ccxt-binance-spot-public"
    assert manifest["replay_source"] == ["dataset/bars.jsonl"]
    assert all("://" not in entry for entry in manifest["replay_source"])


# --- the final candle was IN PROGRESS when the dataset was persisted ---------


def test_final_candle_was_open_at_persistence_instant() -> None:
    """open_time <= write_instant < close_time, from stored metadata only."""
    _need()
    rows = _bars()
    assert rows[-1]["timestamp"] == FINAL_CANDLE_MS
    assert _iso(FINAL_CANDLE_MS) == "2026-09-28T12:00:00+00:00"

    manifest = json.loads(REPLAY_PATH.read_text(encoding="utf-8"))
    written = datetime.fromisoformat(
        manifest["produced_at_utc"].replace("Z", "+00:00")
    )
    open_time = datetime.fromtimestamp(FINAL_CANDLE_MS / 1000, tz=timezone.utc)
    close_time = open_time + timedelta(hours=1)
    assert open_time <= written < close_time


def test_three_run_attempts_share_dataset_ref_but_not_bytes() -> None:
    """dataset_ref does not determine the bytes: three attempts, three sha256s."""
    if not RUNS_DIR.is_dir():
        pytest.skip("research run store not present")
    seen_refs, seen_shas = set(), set()
    for path in sorted(RUNS_DIR.glob("*.json")):
        run = json.loads(path.read_text(encoding="utf-8")).get("run") or {}
        identity = run.get("dataset_identity") or {}
        files = identity.get("files") or []
        if not files:
            continue
        seen_refs.add(identity.get("dataset_ref") or run.get("dataset_ref"))
        seen_shas.add(files[0]["sha256"])
    if not seen_shas:
        pytest.skip("no run payloads with dataset identity")
    assert seen_refs == {LOCKED_DATASET_REF}
    assert len(seen_shas) >= 2
    # the surviving dataset on disk is exactly one of those attempts
    on_disk = hashlib.sha256(BARS_PATH.read_bytes()).hexdigest()
    assert on_disk in seen_shas
    assert LOCKED_DATASET_SHA256 not in seen_shas  # run payloads store the FILE
    # sha, while LOCKED_DATASET_SHA256 is the identity manifest hash


# --- the H03 requirement is byte-identity + replay bound ----------------------


def test_h03_requirement_requires_byte_identity_and_replay() -> None:
    if not REQUIREMENTS_PATH.is_file():
        pytest.skip("requirements file not present")
    rows = [
        json.loads(line)
        for line in REQUIREMENTS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    matches = [
        row
        for row in rows
        if row.get("hypothesis_id") == "H03"
        and row.get("kind") == "registry_research_requirement"
    ]
    assert len(matches) == 1
    requirement = matches[0]["requirement"]
    assert requirement["required_byte_identity"] == "BYTE_IDENTITY_REQUIRED"
    assert requirement["required_replay_semantics"] is True
    assert requirement["required_provider"] == "ccxt_ohlcv"
    assert requirement["required_seal"] == "SEALED_REQUIRED"
    assert requirement["gaps_tolerated"] is False
    assert requirement["required_ordering"] == "MONOTONIC_REQUIRED"


# --- dropping the in-progress final candle does not change the population -----


def test_closed_candle_filter_would_not_change_the_observation_population() -> None:
    _need()
    rows = _bars()
    closes_all = [float(row["close"]) for row in rows]
    closes_closed = closes_all[:-1]  # drop the in-progress final candle
    events_all = detect_crossover_events(closes_all, fast=20, slow=50)
    events_closed = detect_crossover_events(closes_closed, fast=20, slow=50)
    assert [(e.index, e.direction) for e in events_all] == [
        (e.index, e.direction) for e in events_closed
    ]
    usable_all = [e for e in events_all if e.index + 1 + HORIZON < len(rows)]
    usable_closed = [e for e in events_closed if e.index + 1 + HORIZON < len(rows) - 1]
    assert len(usable_all) == len(usable_closed) == 26
    max_exit = max(e.index + 1 + HORIZON for e in usable_all)
    assert max_exit == 974 < 999
    long_all = measure_event_direction_oos(rows, events_all, direction=1, horizon_bars=HORIZON)
    long_closed = measure_event_direction_oos(
        rows[:-1], events_closed, direction=1, horizon_bars=HORIZON
    )
    assert [p.forward_return for p in long_all] == [p.forward_return for p in long_closed]


def test_locked_contract_is_untouched_by_this_audit() -> None:
    if not CONTRACT_PATH.is_file():
        pytest.skip("contract artifact not present")
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert contract["content_fingerprint"] == (
        "366c93e4f94037a0c8b80fd005c554b3b0614b6602eb9ef6af87c3de2ea45e64"
    )
    assert contract["dataset_ref"] == LOCKED_DATASET_REF
