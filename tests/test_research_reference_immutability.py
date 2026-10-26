"""Research-unit layer reference immutability tests (Slice 2 / L2-I21).

Contract: a reference is not identity, but it is immutable. A legacy/unbound run
is readable yet not canonical-consumable; a canonical run whose admission,
requirement or dataset identity no longer resolves identically must fail closed.

Re-resolution takes the full bundle the run was bound with: admission,
``ResearchRequirement`` and ``ReplayManifest`` (RESEARCH-RUN-BINDING-CONTRACT,
commit 1c2b07b). A legacy run verified against such a bundle is
REFERENCE_INCOMPLETE: no binding is ever inferred for it.
"""

from __future__ import annotations

from sigforge.application.dataset_state import build_day_state_record
from sigforge.application.research_eligibility import produce_admission
from sigforge.application.research_run_store import (
    CANONICAL_BOUND,
    LEGACY_UNBOUND,
    REASON_REFERENCE_CONFLICT,
    REASON_REFERENCE_DRIFT,
    REASON_REFERENCE_INCOMPLETE,
    REASON_REFERENCE_UNRESOLVED,
    REASON_RUN_LEGACY_UNBOUND,
    classify_run_canonical_class,
    verify_run_references,
)
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.research_data_requirement import ResearchRequirement
from tests.test_canonical_research_entry import (  # noqa: F401 - shared fixtures
    DATASET_REF,
    REPLAY_REF,
    TS,
    UNIT,
    _admission,
    _dataset_identity_fingerprint,
    _materialize_dataset,
    _mapping_store,
    _replay_manifest,
    _request,
    _requirement,
    build_canonical_research_run,
    build_research_run,
)


def _variant_admission(
    tmp_path,
    *,
    requirement_id: str | None = None,
    dataset_identity_fingerprint: str | None = None,
):
    state = build_day_state_record(
        dataset_ref=DATASET_REF,
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="l2-slice2",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )
    truth = DatasetTruth(
        dataset_ref=DATASET_REF,
        dataset_sha256="c" * 64,
        dataset_identity_fingerprint=(
            dataset_identity_fingerprint or _dataset_identity_fingerprint(tmp_path)
        ),
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref=REPLAY_REF,
        state_record=state,
    )
    return produce_admission(
        truth=truth,
        requirement=_requirement(requirement_id=requirement_id or "req-1"),
        produced_at_utc=TS,
        producer_identity="l2-slice2",
        replay_manifest_ref=REPLAY_REF,
    )


def _canonical_run(tmp_path):
    _materialize_dataset(tmp_path)
    mapping = _mapping_store(tmp_path)
    result = build_canonical_research_run(
        _request(),
        admission=_admission(tmp_path),
        mapping_store=mapping,
        requirement=_requirement(),
        replay_manifest=_replay_manifest(tmp_path),
        dataset_root=tmp_path,
    )
    return result.run


def test_legacy_run_is_unbound_and_never_canonical_consumable(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    legacy = build_research_run(
        _request(), mapping_store=_mapping_store(tmp_path), dataset_root=tmp_path
    ).run
    assert classify_run_canonical_class(legacy) == LEGACY_UNBOUND
    # read as-is, a legacy run is reported as unbound / not canonical
    ok, reasons = verify_run_references(legacy)
    assert ok is False
    assert reasons == (REASON_RUN_LEGACY_UNBOUND,)
    # offered a bundle, it still never becomes canonical: no binding is inferred
    ok, reasons = verify_run_references(
        legacy,
        admission=_admission(tmp_path),
        requirement=_requirement(),
        replay_manifest=_replay_manifest(tmp_path),
    )
    assert ok is False
    assert reasons == (REASON_REFERENCE_INCOMPLETE,)


def test_canonical_run_classification_and_verification(tmp_path) -> None:
    run = _canonical_run(tmp_path)
    assert classify_run_canonical_class(run) == CANONICAL_BOUND
    ok, reasons = verify_run_references(
        run,
        admission=_admission(tmp_path),
        requirement=_requirement(),
        replay_manifest=_replay_manifest(tmp_path),
    )
    assert ok is True
    assert reasons == ()


def test_unresolved_admission_fails_closed(tmp_path) -> None:
    run = _canonical_run(tmp_path)
    ok, reasons = verify_run_references(run, admission=None)
    assert ok is False
    assert reasons == (REASON_REFERENCE_UNRESOLVED,)
    ok, reasons = verify_run_references(
        run,
        admission="docs/admission.json",
        requirement=_requirement(),
        replay_manifest=_replay_manifest(tmp_path),
    )
    assert ok is False
    assert reasons == (REASON_REFERENCE_UNRESOLVED,)


def test_requirement_drift_on_the_admission_is_detected(tmp_path) -> None:
    run = _canonical_run(tmp_path)
    drifted = _variant_admission(tmp_path, requirement_id="req-2")
    ok, reasons = verify_run_references(
        run,
        admission=drifted,
        requirement=_requirement(),
        replay_manifest=_replay_manifest(tmp_path),
    )
    assert ok is False
    assert REASON_REFERENCE_DRIFT in reasons


def test_requirement_drift_on_the_unit_requirement_is_detected(tmp_path) -> None:
    run = _canonical_run(tmp_path)
    ok, reasons = verify_run_references(
        run,
        admission=_admission(tmp_path),
        requirement=_requirement(requirement_id="req-other"),
        replay_manifest=_replay_manifest(tmp_path),
    )
    assert ok is False
    assert REASON_REFERENCE_DRIFT in reasons


def test_dataset_identity_conflict_is_detected(tmp_path) -> None:
    run = _canonical_run(tmp_path)
    conflicting = _variant_admission(
        tmp_path, dataset_identity_fingerprint="f" * 64
    )
    ok, reasons = verify_run_references(
        run,
        admission=conflicting,
        requirement=_requirement(),
        replay_manifest=_replay_manifest(tmp_path),
    )
    assert ok is False
    assert REASON_REFERENCE_CONFLICT in reasons


def test_verification_is_read_only(tmp_path) -> None:
    """Verifying a run must not create, move or rewrite any artifact."""
    run = _canonical_run(tmp_path)
    before = sorted(p.name for p in (tmp_path / "registries").rglob("*") if p.is_file())
    verify_run_references(
        run,
        admission=_admission(tmp_path),
        requirement=_requirement(),
        replay_manifest=_replay_manifest(tmp_path),
    )
    after = sorted(p.name for p in (tmp_path / "registries").rglob("*") if p.is_file())
    assert before == after
