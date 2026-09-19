"""HG-13 internal ResearchRun orchestration (C6).

The single sanctioned internal entry point that produces a canonical
``ResearchRun`` + ``CanonicalSequence`` from declared inputs. It wires the C1-C5
substrate together and enforces the boundaries:

* the production hypothesis must come from a REGISTERED mapping (re-read and
  re-fingerprinted here, never a caller string)
* the dataset identity is recomputed from actual bytes (mismatch -> BLOCK)
* a reconstructed execution event must cite an ACTIVE registered model
* ``BLOCK`` yields NO canonical ResearchRun (nothing is persisted as canonical)

DEFERRED BOUNDARY (HG-13 Human Gate): the EvidencePackage canonical binding is
DEFERRED to DEC-CERTAUTH section 10. This module therefore never touches
``EvidencePackage.canonical_payload()``, ``evidence_fingerprint``,
``measurement_source``, ``alpha_validation``, Qualification or Certification.
Its result carries an explicit ``evidence_package_binding`` marker so no caller
can mistake the substrate for consumable evidence.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from sigforge.application.dataset_manifest import (
    build_dataset_identity,
    verify_dataset_identity,
)
from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    RealFill,
    SampleBinding,
    build_samples_and_partition,
    source_is_monotonic,
)
from sigforge.application.research_registry_store import (
    ExecutionModelStore,
    HypothesisMappingStore,
    ResearchRegistryError,
)
from sigforge.application.research_run_store import ResearchRunStore, verify_run_binding
from sigforge.contracts.canonical_sequence import (
    CanonicalSequence,
    build_canonical_sequence,
)
from sigforge.contracts.dataset_identity import DatasetIdentity
from sigforge.contracts.economic_sample import ECONOMIC_UNIT_VERSION_DEFAULT
from sigforge.contracts.execution_model_registry import ExecutionModelRef
from sigforge.contracts.hypothesis_identity import HypothesisIdentity
from sigforge.contracts.research_run import (
    ResearchRun,
    SequenceRef,
    compute_research_run_id,
)

EVIDENCE_PACKAGE_BINDING_DEFERRED = "DEFERRED_TO_DEC_CERTAUTH_SECTION_10"


class ResearchRunBlockedError(RuntimeError):
    """Run-level integrity failure: no canonical ResearchRun is produced."""

    def __init__(self, reasons: tuple[str, ...], sequence: CanonicalSequence) -> None:
        super().__init__(";".join(reasons))
        self.reasons = reasons
        self.sequence = sequence


class ResearchRunRequestError(RuntimeError):
    """The declared inputs cannot legally form a run (FAIL, not BLOCK)."""


@dataclass(frozen=True)
class ResearchRunRequest:
    """Declared inputs of one canonical research execution."""

    run_kind: str
    research_unit_ref: str
    lock_sha256: str
    dataset_ref: str
    dataset_files: tuple[str, ...]
    research_hypothesis_ref: str
    production_hypothesis_id: str
    fills: tuple[RealFill, ...]
    legs: tuple[FillLegSpec, ...]
    execution_model_ref: ExecutionModelRef | None = None
    dataset_window: Mapping[str, str] | None = None
    rows: int = 0
    economic_unit_version: str = ECONOMIC_UNIT_VERSION_DEFAULT
    produced_at_utc: str = ""
    producer_identity: str = ""


@dataclass(frozen=True)
class ResearchRunResult:
    """Outcome of one orchestration call."""

    run: ResearchRun | None
    sequence: CanonicalSequence
    dataset_identity: DatasetIdentity
    hypothesis_identity: HypothesisIdentity
    persisted_path: Path | None = None
    evidence_package_binding: str = EVIDENCE_PACKAGE_BINDING_DEFERRED


def build_research_run(
    request: ResearchRunRequest,
    *,
    mapping_store: HypothesisMappingStore,
    execution_model_store: ExecutionModelStore | None = None,
    dataset_root: Path | str | None = None,
    run_store: ResearchRunStore | None = None,
) -> ResearchRunResult:
    """Build (and optionally persist) one canonical ResearchRun."""
    # -- hypothesis identity must come from the registry ----------------------
    identity = HypothesisIdentity(
        research_unit_ref=request.research_unit_ref,
        lock_sha256=request.lock_sha256,
        research_hypothesis_ref=request.research_hypothesis_ref,
        production_hypothesis_id=request.production_hypothesis_id,
    )
    mapping_ok, mapping_reasons = mapping_store.validate(identity)
    if not mapping_ok:
        raise ResearchRunRequestError(
            "HYPOTHESIS_MAPPING_INVALID:" + ",".join(mapping_reasons)
        )

    # -- reconstructed events require an ACTIVE registered execution model ----
    if request.execution_model_ref is not None:
        if execution_model_store is None:
            raise ResearchRunRequestError("EXECUTION_MODEL_STORE_MISSING")
        model_ok, model_reasons = execution_model_store.validate(
            request.execution_model_ref
        )
        if not model_ok:
            raise ResearchRunRequestError(
                "EXECUTION_MODEL_INVALID:" + ",".join(model_reasons)
            )

    # -- dataset identity from ACTUAL bytes (mismatch/missing -> BLOCK) -------
    dataset_identity = build_dataset_identity(
        dataset_ref=request.dataset_ref,
        files=list(request.dataset_files),
        lock_sha256=request.lock_sha256,
        root=dataset_root,
        dataset_window=request.dataset_window,
        rows=request.rows,
    )
    bytes_ok, bytes_reasons = verify_dataset_identity(
        dataset_identity, root=dataset_root
    )
    if not bytes_ok:
        blocked = build_canonical_sequence(
            research_run_id=_run_id(request, dataset_identity, identity),
            samples=(),
            event_partition_proof=_empty_proof(len(request.fills)),
            source_ordered=True,
        )
        raise ResearchRunBlockedError(
            tuple(f"{'DATASET_BYTES_MISMATCH'}:{r}" for r in bytes_reasons), blocked
        )

    run_id = _run_id(request, dataset_identity, identity)
    binding = SampleBinding(
        research_unit_ref=request.research_unit_ref,
        lock_sha256=request.lock_sha256,
        dataset_identity_fingerprint=dataset_identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=identity.mapping_fingerprint,
        economic_unit_version=request.economic_unit_version,
    )
    samples, proof = build_samples_and_partition(
        fills=list(request.fills), legs=list(request.legs), binding=binding
    )
    sequence = build_canonical_sequence(
        research_run_id=run_id,
        samples=samples,
        event_partition_proof=proof,
        source_ordered=source_is_monotonic(list(request.fills)),
    )
    if sequence.blocked:
        raise ResearchRunBlockedError(sequence.block_reasons, sequence)

    run = ResearchRun(
        run_kind=request.run_kind,
        research_unit_ref=request.research_unit_ref,
        lock_sha256=request.lock_sha256,
        dataset_identity=dataset_identity,
        hypothesis_identity=identity,
        economic_unit_version=request.economic_unit_version,
        execution_model_ref=request.execution_model_ref,
        sequence_ref=SequenceRef(
            sequence_id=sequence.sequence_id,
            sequence_fingerprint=sequence.sequence_fingerprint,
        ),
        produced_at_utc=request.produced_at_utc,
        producer_identity=request.producer_identity,
    )
    ok, reasons = verify_run_binding(run, sequence)
    if not ok:  # defensive: the builder never emits a mismatched pair
        raise ResearchRegistryError("RUN_SEQUENCE_BINDING_INVALID:" + ",".join(reasons))

    persisted: Path | None = None
    if run_store is not None:
        persisted = run_store.save_run(run, sequence)
    return ResearchRunResult(
        run=run,
        sequence=sequence,
        dataset_identity=dataset_identity,
        hypothesis_identity=identity,
        persisted_path=persisted,
    )


def _run_id(
    request: ResearchRunRequest,
    dataset_identity: DatasetIdentity,
    identity: HypothesisIdentity,
) -> str:
    return compute_research_run_id(
        run_kind=request.run_kind,
        research_unit_ref=request.research_unit_ref,
        lock_sha256=request.lock_sha256,
        dataset_identity_fingerprint=dataset_identity.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=identity.mapping_fingerprint,
        economic_unit_version=request.economic_unit_version,
        execution_model_ref=request.execution_model_ref,
    )


def _empty_proof(total: int):
    from sigforge.contracts.canonical_sequence import EventPartitionProof

    return EventPartitionProof(
        total_source_events=total,
        consumed_events=0,
        excluded_events=0,
        orphan_events=tuple(sorted(fill.fill_id for fill in ())),
    )
