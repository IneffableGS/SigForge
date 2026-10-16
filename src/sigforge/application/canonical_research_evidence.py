"""Canonical admitted ResearchRun -> verified, persisted AlphaEvidence."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from sigforge.application.alpha_evidence_store import (
    AlphaEvidenceStore,
    AlphaEvidenceStoreError,
)
from sigforge.application.canonical_research_entry import (
    RequirementResolutionError,
    resolve_research_requirement_reference,
)
from sigforge.application.canonical_research_measurement import (
    MeasurementResult,
    measure_admitted_run,
)
from sigforge.application.research_run_store import (
    RUN_KIND,
    ResearchRunStore,
    ResearchRunStoreError,
)
from sigforge.contracts.canonical_serialization import is_hex64
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.l1_replay_manifest import ReplayManifest
from sigforge.contracts.research_run import ResearchRun
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence


class CanonicalResearchEvidenceError(RuntimeError):
    """Canonical evidence could not be bound, measured, or persisted."""


@dataclass(frozen=True)
class CanonicalResearchEvidenceResult:
    run: ResearchRun
    measurement: MeasurementResult
    evidence: AlphaEvidence
    identity: EvidenceIdentityV1
    store_path: Path


def _load_run_seed(run_root: Path, research_run_id: str) -> ResearchRun:
    if not is_hex64(research_run_id):
        raise CanonicalResearchEvidenceError("EVIDENCE_RESEARCH_RUN_REF_INVALID")
    path = run_root / "research_runs" / f"{research_run_id}.json"
    if not path.is_file():
        raise CanonicalResearchEvidenceError("EVIDENCE_RESEARCH_RUN_NOT_FOUND")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(document, dict) or document.get("kind") != RUN_KIND:
            raise ValueError("not a canonical ResearchRun artifact")
        run = ResearchRun.model_validate(document["run"])
        if run.research_run_id != research_run_id:
            raise ValueError("ResearchRun key does not match artifact")
        if not run.has_admission_binding:
            raise ValueError("ResearchRun has no canonical admission binding")
        return run
    except CanonicalResearchEvidenceError:
        raise
    except Exception as exc:  # noqa: BLE001 - malformed run artifacts fail closed
        raise CanonicalResearchEvidenceError("EVIDENCE_RESEARCH_RUN_INVALID") from exc


def _load_manifest(run_root: Path) -> ReplayManifest:
    path = run_root / "replay_manifest.json"
    try:
        return ReplayManifest.model_validate(
            json.loads(path.read_text(encoding="utf-8"))
        )
    except Exception as exc:  # noqa: BLE001 - exact artifact must resolve
        raise CanonicalResearchEvidenceError("EVIDENCE_REPLAY_MANIFEST_INVALID") from exc


def _same_measurement(left: MeasurementResult, right: Any) -> bool:
    left_record = {k: v for k, v in left.record.items() if k != "timestamp"}
    right_record = {k: v for k, v in right.record.items() if k != "timestamp"}
    left_evidence = asdict(left.evidence)
    right_evidence = asdict(right.evidence)
    for evidence in (left_evidence, right_evidence):
        evidence.pop("validated_at", None)
        provenance = evidence.get("provenance")
        if isinstance(provenance, dict):
            provenance.pop("validation_timestamp", None)
    return (
        left.identity == right.identity
        and left_record == right_record
        and left_evidence == right_evidence
    )


def produce_canonical_research_evidence(
    *,
    research_run_id: str,
    dataset_ref: str,
    hypothesis_id: str,
    run_root: Path | str,
    requirements_path: Path | str | None = None,
) -> CanonicalResearchEvidenceResult:
    """Reload and verify every explicit binding before measuring an admitted run."""
    root = Path(run_root)
    try:
        seed = _load_run_seed(root, research_run_id)
        if seed.dataset_identity.dataset_ref != dataset_ref:
            raise CanonicalResearchEvidenceError("EVIDENCE_DATASET_REFERENCE_MISMATCH")
        if seed.hypothesis_identity.research_hypothesis_ref != hypothesis_id:
            raise CanonicalResearchEvidenceError("EVIDENCE_HYPOTHESIS_MISMATCH")
        if seed.admission is None or not seed.admission.admitted:
            raise CanonicalResearchEvidenceError("EVIDENCE_ADMISSION_NOT_ADMITTED")

        requirement = resolve_research_requirement_reference(
            requirement_id=seed.admission_requirement_id,
            hypothesis_id=seed.hypothesis_identity.research_hypothesis_ref,
            research_unit_ref=seed.research_unit_ref,
            requirements_path=requirements_path,
        )
        manifest = _load_manifest(root)
        if manifest.replay_ref != seed.replay_manifest_ref:
            raise CanonicalResearchEvidenceError("EVIDENCE_REPLAY_REFERENCE_MISMATCH")

        run = ResearchRunStore.from_root(root / "research_runs").find_run(
            research_run_id,
            admission=seed.admission,
            requirement=requirement,
            replay_manifest=manifest,
        )
        if run != seed:
            raise CanonicalResearchEvidenceError("EVIDENCE_RESEARCH_RUN_RELOAD_MISMATCH")

        measurement = measure_admitted_run(
            run=run,
            dataset_dir=root / "dataset",
            run_root=root,
            hypothesis_id=hypothesis_id,
            dataset_ref=dataset_ref,
            persist_artifacts=False,
        )
        stored = AlphaEvidenceStore(
            root / "evidence" / "store",
            run_root=root,
        ).append(
            measurement,
            run=run,
        )
        if not _same_measurement(measurement, stored):
            raise CanonicalResearchEvidenceError("EVIDENCE_RELOAD_MISMATCH")
        return CanonicalResearchEvidenceResult(
            run=run,
            measurement=measurement,
            evidence=stored.evidence,
            identity=stored.identity,
            store_path=stored.path,
        )
    except CanonicalResearchEvidenceError:
        raise
    except (RequirementResolutionError, ResearchRunStoreError, AlphaEvidenceStoreError) as exc:
        raise CanonicalResearchEvidenceError(f"EVIDENCE_BINDING_OR_STORE_FAILED:{exc}") from exc
    except Exception as exc:  # noqa: BLE001 - no partial evidence on any failure
        raise CanonicalResearchEvidenceError(f"EVIDENCE_PRODUCTION_FAILED:{exc}") from exc
