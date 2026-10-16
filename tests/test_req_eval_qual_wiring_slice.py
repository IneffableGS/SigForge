"""Focused wiring slice: Requirement x Truth -> Eligibility -> Replay -> canonical Run.

Static fixtures only. No network, no H03 LOCK, no real evidence claim.
Covers: valid path, missing admission, requirement mismatch,
replay mismatch, dataset binding mismatch, byte-identity gate.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.dataset_manifest import build_dataset_identity
from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    RealFill,
    parse_execution_fill,
)
from sigforge.application.hg13_research_run_builder import (
    REASON_ADMISSION_MISSING,
    REASON_ADMISSION_NOT_ADMITTED,
    REASON_REQUIREMENT_MISMATCH,
    ResearchRunBlockedError,
    ResearchRunRequest,
    ResearchRunRequestError,
    build_canonical_research_run,
)
from sigforge.application.l1_dataset_state import build_day_state_record
from sigforge.application.l1_eligibility import produce_admission
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.contracts.hypothesis_identity import HypothesisMappingRecord
from sigforge.contracts.l1_dataset_truth import DatasetTruth
from sigforge.contracts.l1_replay_manifest import ReplayManifest
from sigforge.contracts.l1_research_requirement import ResearchRequirement

H1 = "a" * 64
UNIT = "RG-WIRING-SLICE"
HYP = "SEQ-DIR-3"
PROD = "H01"
TS = "2026-09-27T00:00:00.000000Z"
DATASET_REF = "binance-usdm-1h"
REPLAY_REF = "binance-usdm-1h-replay"
REQ_ID = "req-1"
NO_COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))


def _fill(fill_id: str, *, side: str = "buy", ts: str, price: str = "100") -> RealFill:
    return parse_execution_fill(
        {
            "fill_id": fill_id,
            "symbol": "SOLUSDT",
            "side": side,
            "amount": "2",
            "price": price,
            "filled_at": ts,
            "fee_usdt": "0.1",
        }
    )


def _materialize_dataset(root) -> None:
    path = root / "data" / "sol" / "klines_1h.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("ts,close\n1,100\n", encoding="utf-8")


def _mapping_store(tmp_path) -> HypothesisMappingStore:
    store = HypothesisMappingStore.from_root(tmp_path / "registries")
    store.register(
        HypothesisMappingRecord(
            research_unit_ref=UNIT,
            lock_sha256=H1,
            research_hypothesis_ref=HYP,
            production_hypothesis_id=PROD,
            effective_version="v1",
        )
    )
    return store


def _request(**kw) -> ResearchRunRequest:
    base = dict(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_ref=DATASET_REF,
        dataset_files=("data/sol/klines_1h.csv",),
        research_hypothesis_ref=HYP,
        production_hypothesis_id=PROD,
        fills=(
            _fill("e1", ts="2026-01-01T00:00:00Z"),
            _fill("x1", side="sell", ts="2026-01-01T06:00:00Z", price="105"),
        ),
        legs=(FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST),),
        produced_at_utc="2026-09-19T00:00:00Z",
        producer_identity="wiring-slice",
    )
    base.update(kw)
    return ResearchRunRequest(**base)


def _requirement(**kw) -> ResearchRequirement:
    base = dict(
        requirement_id=REQ_ID,
        research_unit_ref=UNIT,
        required_provider="binance-ws",
    )
    base.update(kw)
    return ResearchRequirement(**base)


def _dataset_fingerprint(tmp_path) -> tuple[str, str]:
    identity = build_dataset_identity(
        dataset_ref=DATASET_REF,
        files=("data/sol/klines_1h.csv",),
        lock_sha256=H1,
        root=tmp_path,
    )
    return identity.dataset_identity_fingerprint, identity.dataset_sha256


def _replay_manifest(tmp_path, *, fingerprint: str, byte_sha: str, replay_ref: str = REPLAY_REF) -> ReplayManifest:
    return ReplayManifest(
        replay_ref=replay_ref,
        dataset_ref=DATASET_REF,
        dataset_byte_identity=byte_sha,
        dataset_logical_identity=fingerprint,
        provider_id="binance-ws",
        normalization_version="none-raw-klines-v1",
        clock_semantics="venue-ms-utc",
        requirement_ref=REQ_ID,
        replay_source=("data/sol/klines_1h.csv",),
        produced_at_utc=TS,
        producer_identity="wiring-slice",
    )


def _admission(tmp_path, *, fingerprint: str, byte_sha: str, replay_ref: str = REPLAY_REF, provider: str = "binance-ws"):
    state = build_day_state_record(
        dataset_ref=DATASET_REF,
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="wiring-slice",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )
    truth = DatasetTruth(
        dataset_ref=DATASET_REF,
        dataset_sha256=byte_sha,
        dataset_identity_fingerprint=fingerprint,
        provider_id=provider,
        acquisition_manifest_ref="acq-1",
        replay_binding_ref=replay_ref,
        state_record=state,
    )
    return produce_admission(
        truth=truth,
        requirement=_requirement(),
        produced_at_utc=TS,
        producer_identity="wiring-slice",
        replay_manifest_ref=replay_ref,
    )


def _bundle(tmp_path):
    _materialize_dataset(tmp_path)
    fp, sha = _dataset_fingerprint(tmp_path)
    replay = _replay_manifest(tmp_path, fingerprint=fp, byte_sha=sha)
    admission = _admission(tmp_path, fingerprint=fp, byte_sha=sha)
    requirement = _requirement()
    mapping = _mapping_store(tmp_path)
    return fp, sha, replay, admission, requirement, mapping


def test_valid_canonical_entry_binds_and_keeps_identity(tmp_path) -> None:
    fp, sha, replay, admission, requirement, mapping = _bundle(tmp_path)
    assert admission.admitted
    result = build_canonical_research_run(
        _request(),
        admission=admission,
        mapping_store=mapping,
        requirement=requirement,
        replay_manifest=replay,
        dataset_root=tmp_path,
    )
    assert result.run is not None
    assert result.run.has_admission_binding is True
    assert result.run.admission_dataset_ref == DATASET_REF
    assert result.run.admission_requirement_id == REQ_ID
    assert result.run.replay_manifest_ref == REPLAY_REF


def test_missing_admission_fails_closed(tmp_path) -> None:
    fp, sha, replay, admission, requirement, mapping = _bundle(tmp_path)
    with pytest.raises(ResearchRunRequestError, match=REASON_ADMISSION_MISSING):
        build_canonical_research_run(
            _request(),
            admission=None,
            mapping_store=mapping,
            requirement=requirement,
            replay_manifest=replay,
            dataset_root=tmp_path,
        )


def test_requirement_mismatch_fails_closed(tmp_path) -> None:
    fp, sha, replay, admission, requirement, mapping = _bundle(tmp_path)
    with pytest.raises(ResearchRunRequestError, match=REASON_REQUIREMENT_MISMATCH):
        build_canonical_research_run(
            _request(),
            admission=admission,
            mapping_store=mapping,
            requirement=_requirement(requirement_id="req-other"),
            replay_manifest=replay,
            dataset_root=tmp_path,
        )


def test_replay_reference_mismatch_fails_closed(tmp_path) -> None:
    fp, sha, replay, admission, requirement, mapping = _bundle(tmp_path)
    bad_replay = _replay_manifest(tmp_path, fingerprint=fp, byte_sha=sha, replay_ref="other-replay")
    with pytest.raises(ResearchRunRequestError, match="REPLAY_REFERENCE_MISMATCH"):
        build_canonical_research_run(
            _request(),
            admission=admission,
            mapping_store=mapping,
            requirement=requirement,
            replay_manifest=bad_replay,
            dataset_root=tmp_path,
        )


def test_ineligible_admission_is_refused(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    fp, sha = _dataset_fingerprint(tmp_path)
    replay = _replay_manifest(tmp_path, fingerprint=fp, byte_sha=sha)
    bad_admission = _admission(tmp_path, fingerprint=fp, byte_sha=sha, provider="gate-io")
    assert not bad_admission.admitted
    with pytest.raises(ResearchRunRequestError, match=REASON_ADMISSION_NOT_ADMITTED):
        build_canonical_research_run(
            _request(),
            admission=bad_admission,
            mapping_store=_mapping_store(tmp_path),
            requirement=_requirement(),
            replay_manifest=replay,
            dataset_root=tmp_path,
        )


def test_dataset_binding_mismatch_leaves_no_artifact(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    fp, sha = _dataset_fingerprint(tmp_path)
    replay = _replay_manifest(tmp_path, fingerprint=fp, byte_sha=sha)
    bad_admission = _admission(tmp_path, fingerprint="f" * 64, byte_sha=sha)
    store = ResearchRunStore.from_root(tmp_path / "runs")
    with pytest.raises(ResearchRunRequestError, match="CANONICAL_ENTRY_BINDING_INVALID"):
        build_canonical_research_run(
            _request(),
            admission=bad_admission,
            mapping_store=_mapping_store(tmp_path),
            requirement=_requirement(),
            replay_manifest=replay,
            dataset_root=tmp_path,
            run_store=store,
        )
    assert list((tmp_path / "runs").glob("*.json")) == []


def test_byte_identity_failure_blocks_run(tmp_path, monkeypatch) -> None:
    fp, sha, replay, admission, requirement, mapping = _bundle(tmp_path)
    monkeypatch.setattr(
        "sigforge.application.hg13_research_run_builder.verify_dataset_identity",
        lambda identity, *, root=None: (False, ("DATASET_BYTES_MISMATCH",)),
    )
    store = ResearchRunStore.from_root(tmp_path / "runs")
    with pytest.raises(ResearchRunBlockedError):
        build_canonical_research_run(
            _request(),
            admission=admission,
            mapping_store=mapping,
            requirement=requirement,
            replay_manifest=replay,
            dataset_root=tmp_path,
            run_store=store,
        )
    assert list((tmp_path / "runs").glob("*.json")) == []
