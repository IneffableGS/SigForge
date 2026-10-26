"""Research-unit layer canonical entry tests (Slice 1: admission required, dataset bound).

Contract: L2-I01 (valid admission), L2-I02 (dataset equality), L2-I03 (a path is
not an admission), L2-I05b (constraints carried), plus B1's rule that a
legacy/unbound run is never a canonical entry.

The canonical entry also requires the resolved ``ResearchRequirement`` and the
Data layer ``ReplayManifest`` (RESEARCH-RUN-BINDING-CONTRACT, commit 1c2b07b), exactly
as ``canonical_research_entry`` supplies them.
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
    REASON_ADMISSION_NOT_AN_OBJECT,
    REASON_ADMISSION_NOT_ADMITTED,
    REASON_DATASET_IDENTITY_MISMATCH,
    REASON_REQUIREMENT_MISMATCH,
    ResearchRunBlockedError,
    ResearchRunRequest,
    ResearchRunRequestError,
    build_canonical_research_run,
    build_research_run,
    validate_dataset_binding,
)
from sigforge.application.dataset_state import build_day_state_record
from sigforge.application.research_eligibility import produce_admission
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_run_store import (
    REASON_REFERENCE_CONFLICT,
    ResearchRunStore,
)
from sigforge.contracts.hypothesis_identity import HypothesisMappingRecord
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.replay_manifest import ReplayManifest
from sigforge.contracts.research_data_requirement import ResearchRequirement

H1 = "a" * 64
UNIT = "RG-L2-SLICE1"
HYP = "SEQ-DIR-3"
PROD = "H01"
TS = "2026-09-27T00:00:00.000000Z"
DATASET_REF = "binance-usdm-1h"
REPLAY_REF = "replay-1"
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
        producer_identity="l2-slice1",
    )
    base.update(kw)
    return ResearchRunRequest(**base)


def _dataset_identity_fingerprint(tmp_path) -> str:
    identity = build_dataset_identity(
        dataset_ref=DATASET_REF,
        files=("data/sol/klines_1h.csv",),
        lock_sha256=H1,
        root=tmp_path,
    )
    return identity.dataset_identity_fingerprint


def _requirement(**kw) -> ResearchRequirement:
    base = dict(
        requirement_id="req-1",
        research_unit_ref=UNIT,
        required_provider="binance-ws",
    )
    base.update(kw)
    return ResearchRequirement(**base)


def _replay_manifest(tmp_path) -> ReplayManifest:
    """The data layer replay authority over the materialized dataset bytes."""
    identity = build_dataset_identity(
        dataset_ref=DATASET_REF,
        files=("data/sol/klines_1h.csv",),
        lock_sha256=H1,
        root=tmp_path,
    )
    return ReplayManifest(
        replay_ref=REPLAY_REF,
        dataset_ref=DATASET_REF,
        dataset_byte_identity=identity.dataset_sha256,
        dataset_logical_identity=identity.dataset_identity_fingerprint,
        provider_id="binance-ws",
        requirement_ref="req-1",
        replay_source=("data/sol/klines_1h.csv",),
        produced_at_utc=TS,
        producer_identity="l2-slice1",
    )


def _admission(tmp_path, *, admitted: bool = True, milestone: str | None = None):
    state = build_day_state_record(
        dataset_ref=DATASET_REF,
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="l2-slice1",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )
    truth = DatasetTruth(
        dataset_ref=DATASET_REF,
        dataset_sha256="c" * 64,
        dataset_identity_fingerprint=(
            milestone or _dataset_identity_fingerprint(tmp_path)
        ),
        provider_id="binance-ws" if admitted else "gate.io",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref=REPLAY_REF,
        state_record=state,
    )
    return produce_admission(
        truth=truth,
        requirement=_requirement(),
        produced_at_utc=TS,
        producer_identity="l2-slice1",
        replay_manifest_ref=REPLAY_REF,
    )


# ---------------------------------------------------------------------------
# entry gate
# ---------------------------------------------------------------------------


def test_canonical_entry_requires_an_admission(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    with pytest.raises(ResearchRunRequestError, match=REASON_ADMISSION_MISSING):
        build_canonical_research_run(
            _request(),
            admission=None,
            mapping_store=_mapping_store(tmp_path),
            requirement=_requirement(),
            replay_manifest=_replay_manifest(tmp_path),
        )


def test_a_path_cannot_substitute_for_an_admission(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    with pytest.raises(ResearchRunRequestError, match=REASON_ADMISSION_NOT_AN_OBJECT):
        build_canonical_research_run(
            _request(),
            admission="docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/admission.json",
            mapping_store=_mapping_store(tmp_path),
            requirement=_requirement(),
            replay_manifest=_replay_manifest(tmp_path),
        )


def test_an_ineligible_admission_is_refused(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    with pytest.raises(ResearchRunRequestError, match=REASON_ADMISSION_NOT_ADMITTED):
        build_canonical_research_run(
            _request(),
            admission=_admission(tmp_path, admitted=False),
            mapping_store=_mapping_store(tmp_path),
            requirement=_requirement(),
            replay_manifest=_replay_manifest(tmp_path),
        )


def test_a_different_requirement_is_refused(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    with pytest.raises(ResearchRunRequestError, match=REASON_REQUIREMENT_MISMATCH):
        build_canonical_research_run(
            _request(),
            admission=_admission(tmp_path),
            requirement=_requirement(requirement_id="req-other"),
            replay_manifest=_replay_manifest(tmp_path),
            mapping_store=_mapping_store(tmp_path),
        )


def test_dataset_identity_mismatch_is_refused_and_leaves_no_artifact(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    mismatched = _admission(tmp_path, milestone="f" * 64)
    store = ResearchRunStore.from_root(tmp_path / "runs")
    # The canonical builder enforces L2-I02 through the shared run verifier
    # (commit 1c2b07b), which reports a DatasetIdentity conflict as
    # REFERENCE_CONFLICT before anything is persisted.
    with pytest.raises(
        ResearchRunRequestError,
        match=rf"^CANONICAL_ENTRY_BINDING_INVALID:{REASON_REFERENCE_CONFLICT}$",
    ):
        build_canonical_research_run(
            _request(),
            admission=mismatched,
            mapping_store=_mapping_store(tmp_path),
            requirement=_requirement(),
            replay_manifest=_replay_manifest(tmp_path),
            dataset_root=tmp_path,
            run_store=store,
        )
    assert list((tmp_path / "runs").glob("*.json")) == []

    # The standalone L2-I02 check names the same defect explicitly.
    run = build_research_run(
        _request(), mapping_store=_mapping_store(tmp_path), dataset_root=tmp_path
    ).run
    assert validate_dataset_binding(admission=mismatched, run=run) == (
        False,
        (REASON_DATASET_IDENTITY_MISMATCH,),
    )


# ---------------------------------------------------------------------------
# canonical vs legacy
# ---------------------------------------------------------------------------


def test_canonical_run_carries_the_bundle_and_keeps_its_identity(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    admission = _admission(tmp_path)
    mapping = _mapping_store(tmp_path)

    canonical = build_canonical_research_run(
        _request(),
        admission=admission,
        mapping_store=mapping,
        requirement=_requirement(),
        replay_manifest=_replay_manifest(tmp_path),
        dataset_root=tmp_path,
    )
    legacy = build_research_run(_request(), mapping_store=mapping, dataset_root=tmp_path)

    run = canonical.run
    assert run is not None
    assert run.has_admission_binding is True
    assert run.admission_dataset_ref == DATASET_REF
    assert run.admission_requirement_id == "req-1"

    # same identity inputs -> same run id: the references are NOT identity-bearing
    assert run.research_run_id == legacy.run.research_run_id

    # the unbound builder is explicit legacy, never canonical
    assert legacy.run.has_admission_binding is False


def test_byte_identity_is_verified_before_persistence(tmp_path, monkeypatch) -> None:
    """Byte identity is already enforced by the shared builder (FACT).

    The builder hashes the declared files and refuses to emit any artifact when
    they do not reproduce the identity it just built. Here the verification is
    forced to fail so the gate itself is exercised.
    """
    _materialize_dataset(tmp_path)
    monkeypatch.setattr(
        "sigforge.application.hg13_research_run_builder.verify_dataset_identity",
        lambda identity, *, root=None: (False, ("DATASET_BYTES_MISMATCH",)),
    )
    store = ResearchRunStore.from_root(tmp_path / "runs")
    with pytest.raises(ResearchRunBlockedError):
        build_canonical_research_run(
            _request(),
            admission=_admission(tmp_path),
            mapping_store=_mapping_store(tmp_path),
            requirement=_requirement(),
            replay_manifest=_replay_manifest(tmp_path),
            dataset_root=tmp_path,
            run_store=store,
        )
    assert list((tmp_path / "runs").glob("*.json")) == []
