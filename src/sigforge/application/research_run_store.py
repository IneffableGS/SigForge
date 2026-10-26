"""HG-13 ResearchRun + CanonicalSequence persistence (C3).

Append-only, canonical-only store for the HG-13 substrate. Conventions mirror
``DecisionStore`` / ``QualificationResultStore``:

* locating requires EXACTLY one canonical match (0 -> NOT_FOUND,
  >1 -> AMBIGUOUS; both fail closed)
* files that are not canonical ``research_run`` artifacts are invisible
* writes are append-only: the same ``research_run_id`` is idempotent when the
  payload is identical, and refused when it differs

``BLOCK`` semantics (HG-13 A4 / section 8): a blocked sequence is NOT a
canonical sequence. :meth:`ResearchRunStore.save_run` refuses it, and blocked
sequences may only be recorded as clearly non-canonical block records that the
canonical loader never reads.

This store is substrate only: it writes no evidence, no ``alpha_validation``,
no QualificationResult and no CertificationDecision.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sigforge.contracts.canonical_sequence import CanonicalSequence
from sigforge.contracts.research_run import ResearchRun

RUN_KIND = "research_run"
BLOCK_KIND = "canonical_sequence_block"

DEFAULT_RESEARCH_RUN_ROOT = "data/research_runs"


class ResearchRunStoreError(RuntimeError):
    """Fail-closed store error (machine-readable reason)."""


def verify_run_binding(
    run: ResearchRun,
    sequence: CanonicalSequence,
    *,
    admission: Any | None = None,
    requirement: Any | None = None,
    replay_manifest: Any | None = None,
) -> tuple[bool, tuple[str, ...]]:
    """Recompute run/sequence and canonical admission/replay bindings."""
    reasons: list[str] = []
    if not sequence.is_canonical:
        reasons.append("SEQUENCE_BLOCKED")
    if run.sequence_ref.sequence_id != sequence.sequence_id:
        reasons.append("SEQUENCE_ID_MISMATCH")
    if run.sequence_ref.sequence_fingerprint != sequence.sequence_fingerprint:
        reasons.append("SEQUENCE_FINGERPRINT_MISMATCH")
    if run.research_run_id != sequence.research_run_id:
        reasons.append("RUN_ID_MISMATCH")
    has_binding_context = any(
        value is not None for value in (admission, requirement, replay_manifest)
    )
    if has_binding_context or run.admission is not None:
        refs_ok, refs_reasons = verify_run_references(
            run,
            admission=admission,
            requirement=requirement,
            replay_manifest=replay_manifest,
        )
        if not refs_ok:
            reasons.extend(refs_reasons)
    return (not reasons), tuple(reasons)


# ---------------------------------------------------------------------------
# Research-unit layer canonical class + reference immutability (Slice 2 / L2-I21)
# ---------------------------------------------------------------------------

CANONICAL_BOUND = "CANONICAL_BOUND"
LEGACY_UNBOUND = "LEGACY_UNBOUND"

REASON_RUN_LEGACY_UNBOUND = "RUN_LEGACY_UNBOUND_NOT_CANONICAL"
REASON_REFERENCE_UNRESOLVED = "REFERENCE_UNRESOLVED"
REASON_REFERENCE_DRIFT = "REFERENCE_DRIFT"
REASON_REFERENCE_CONFLICT = "REFERENCE_CONFLICT"
REASON_REFERENCE_INCOMPLETE = "REFERENCE_INCOMPLETE"
REASON_REPLAY_MISMATCH = "REPLAY_MISMATCH"
REASON_REPLAY_DATASET_MISMATCH = "REPLAY_DATASET_MISMATCH"


def classify_run_canonical_class(run: ResearchRun) -> str:
    """``CANONICAL_BOUND`` vs ``LEGACY_UNBOUND`` (B1: the two are never equal).

    A legacy/unbound run stays readable and auditable, but it is not a
    canonical consumption input.
    """
    if run.has_admission_binding:
        return CANONICAL_BOUND
    return LEGACY_UNBOUND


def verify_run_references(
    run: ResearchRun,
    *,
    admission: Any | None = None,
    requirement: Any | None = None,
    replay_manifest: Any | None = None,
) -> tuple[bool, tuple[str, ...]]:
    """Re-resolve the run's identity-external references and detect drift.

    L2-I21: a reference is not identity, but it is immutable. Anything that
    cannot be resolved, or that resolves to a different subject than the one the
    run was created with, fails closed. Nothing here mutates a run or a store.
    """
    from sigforge.contracts.research_eligibility import ResearchDataAdmission
    from sigforge.contracts.replay_manifest import ReplayManifest
    from sigforge.contracts.research_data_requirement import ResearchRequirement

    refs_present = any(
        (
            run.admission is not None,
            run.admission_dataset_ref,
            run.admission_requirement_id,
            run.replay_manifest_ref,
        )
    )
    if not refs_present:
        reason = (
            REASON_REFERENCE_INCOMPLETE
            if any(
                value is not None for value in (admission, requirement, replay_manifest)
            )
            else REASON_RUN_LEGACY_UNBOUND
        )
        return (False, (reason,))
    if classify_run_canonical_class(run) == LEGACY_UNBOUND:
        return (False, (REASON_REFERENCE_INCOMPLETE,))

    persisted_admission = run.admission
    if not isinstance(persisted_admission, ResearchDataAdmission):
        return (False, (REASON_REFERENCE_INCOMPLETE,))
    if admission is None:
        admission = persisted_admission
    if (
        not isinstance(admission, ResearchDataAdmission)
        or not isinstance(requirement, ResearchRequirement)
        or not isinstance(replay_manifest, ReplayManifest)
    ):
        return (False, (REASON_REFERENCE_UNRESOLVED,))

    reasons: list[str] = []
    if admission != persisted_admission:
        reasons.append(REASON_REFERENCE_CONFLICT)
    if not admission.admitted:
        reasons.append("ADMISSION_NOT_ADMITTED")
    if admission.dataset_ref != run.admission_dataset_ref:
        reasons.append(REASON_REFERENCE_DRIFT)
    if admission.dataset_ref != run.dataset_identity.dataset_ref:
        reasons.append(REASON_REFERENCE_CONFLICT)
    if (
        admission.requirement_id != run.admission_requirement_id
        or requirement.requirement_id != run.admission_requirement_id
    ):
        reasons.append(REASON_REFERENCE_DRIFT)
    if (
        admission.dataset_truth.dataset_identity_fingerprint
        != run.dataset_identity.dataset_identity_fingerprint
    ):
        reasons.append(REASON_REFERENCE_CONFLICT)
    if requirement.research_unit_ref != run.research_unit_ref:
        reasons.append(REASON_REFERENCE_DRIFT)
    if not requirement.required_replay_semantics:
        reasons.append(REASON_REPLAY_MISMATCH)
    if (
        not admission.replay_manifest_ref
        or admission.replay_manifest_ref != run.replay_manifest_ref
        or replay_manifest.replay_ref != run.replay_manifest_ref
    ):
        reasons.append(REASON_REPLAY_MISMATCH)
    if replay_manifest.dataset_ref != run.dataset_identity.dataset_ref:
        reasons.append(REASON_REPLAY_DATASET_MISMATCH)
    if (
        replay_manifest.dataset_byte_identity is not None
        and replay_manifest.dataset_byte_identity != run.dataset_identity.dataset_sha256
    ):
        reasons.append(REASON_REPLAY_DATASET_MISMATCH)
    if (
        replay_manifest.dataset_logical_identity is not None
        and replay_manifest.dataset_logical_identity
        != run.dataset_identity.dataset_identity_fingerprint
    ):
        reasons.append(REASON_REPLAY_DATASET_MISMATCH)
    if (
        replay_manifest.requirement_ref is not None
        and replay_manifest.requirement_ref != requirement.requirement_id
    ):
        reasons.append(REASON_REFERENCE_DRIFT)
    return (not reasons, tuple(dict.fromkeys(reasons)))


class ResearchRunStore:
    """Append-only store for canonical ResearchRun + CanonicalSequence pairs."""

    def __init__(self, roots: Sequence[Path | str]) -> None:
        self._roots = tuple(Path(r) for r in roots)
        if not self._roots:
            raise ResearchRunStoreError("RESEARCH_RUN_STORE_EMPTY")

    @classmethod
    def from_root(cls, root: Path | str) -> "ResearchRunStore":
        return cls([Path(root)])

    @classmethod
    def default(cls) -> "ResearchRunStore":
        """Conventional production root (nothing is created until a write)."""
        return cls([Path(DEFAULT_RESEARCH_RUN_ROOT)])

    # -- discovery ------------------------------------------------------------

    def _iter_files(self) -> list[Path]:
        files: list[Path] = []
        for root in self._roots:
            if root.is_file():
                files.append(root)
                continue
            if root.is_dir():
                files.extend(sorted(p for p in root.rglob("*.json") if p.is_file()))
        seen: set[Path] = set()
        unique: list[Path] = []
        for path in files:
            if path not in seen:
                seen.add(path)
                unique.append(path)
        return unique

    def _load_pair(
        self,
        path: Path,
        *,
        admission: Any | None = None,
        requirement: Any | None = None,
        replay_manifest: Any | None = None,
    ) -> tuple[ResearchRun, CanonicalSequence] | None:
        """Canonical schema only; anything else is invisible (fail-closed)."""
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or doc.get("kind") != RUN_KIND:
                return None
            run = ResearchRun.model_validate(doc["run"])
            sequence = CanonicalSequence.model_validate(doc["sequence"])
        except Exception:  # noqa: BLE001 - unparsable artifact is invisible
            return None
        ok, _reasons = verify_run_binding(
            run,
            sequence,
            admission=admission,
            requirement=requirement,
            replay_manifest=replay_manifest,
        )
        if not ok:
            return None
        return run, sequence

    # -- reads ----------------------------------------------------------------

    def find_run(
        self,
        research_run_id: str,
        *,
        admission: Any | None = None,
        requirement: Any | None = None,
        replay_manifest: Any | None = None,
    ) -> ResearchRun:
        if not research_run_id or not research_run_id.strip():
            raise ResearchRunStoreError("RESEARCH_RUN_REF_MISSING")
        run, _sequence = self._find_pair_by_run_id(
            research_run_id,
            admission=admission,
            requirement=requirement,
            replay_manifest=replay_manifest,
        )
        return run

    def load_sequence(
        self,
        sequence_id: str,
        *,
        admission: Any | None = None,
        requirement: Any | None = None,
        replay_manifest: Any | None = None,
    ) -> CanonicalSequence:
        if not sequence_id or not sequence_id.strip():
            raise ResearchRunStoreError("SEQUENCE_REF_MISSING")
        matches: list[tuple[ResearchRun, CanonicalSequence]] = []
        for path in self._iter_files():
            pair = self._load_pair(
                path,
                admission=admission,
                requirement=requirement,
                replay_manifest=replay_manifest,
            )
            if pair is not None and pair[1].sequence_id == sequence_id:
                matches.append(pair)
        if not matches:
            raise ResearchRunStoreError("SEQUENCE_NOT_FOUND")
        if len(matches) > 1:
            raise ResearchRunStoreError("SEQUENCE_AMBIGUOUS")
        return matches[0][1]

    def _find_pair_by_run_id(
        self,
        research_run_id: str,
        *,
        admission: Any | None = None,
        requirement: Any | None = None,
        replay_manifest: Any | None = None,
    ) -> tuple[ResearchRun, CanonicalSequence]:
        matches: list[tuple[ResearchRun, CanonicalSequence]] = []
        for path in self._iter_files():
            pair = self._load_pair(
                path,
                admission=admission,
                requirement=requirement,
                replay_manifest=replay_manifest,
            )
            if pair is not None and pair[0].research_run_id == research_run_id:
                matches.append(pair)
        if not matches:
            raise ResearchRunStoreError("RESEARCH_RUN_NOT_FOUND")
        if len(matches) > 1:
            raise ResearchRunStoreError("RESEARCH_RUN_AMBIGUOUS")
        return matches[0]

    # -- writes ---------------------------------------------------------------

    def save_run(
        self,
        run: ResearchRun,
        sequence: CanonicalSequence,
        *,
        admission: Any | None = None,
        requirement: Any | None = None,
        replay_manifest: Any | None = None,
    ) -> Path:
        """Persist one canonical run/sequence pair (append-only, fail-closed)."""
        if run.admission is None and any(
            (
                run.admission_dataset_ref,
                run.admission_requirement_id,
                run.replay_manifest_ref,
            )
        ):
            raise ResearchRunStoreError(
                "RUN_SEQUENCE_BINDING_INVALID:REFERENCE_INCOMPLETE"
            )
        ok, reasons = verify_run_binding(
            run,
            sequence,
            admission=admission,
            requirement=requirement,
            replay_manifest=replay_manifest,
        )
        if not ok:
            if "SEQUENCE_BLOCKED" in reasons:
                raise ResearchRunStoreError("BLOCKED_SEQUENCE_IS_NOT_CANONICAL")
            raise ResearchRunStoreError(
                "RUN_SEQUENCE_BINDING_INVALID:" + ",".join(reasons)
            )

        document = {
            "kind": RUN_KIND,
            "run": run.model_dump(mode="json"),
            "sequence": sequence.model_dump(mode="json"),
        }
        payload = json.dumps(document, sort_keys=True, indent=2)
        target = Path(self._roots[0]) / f"{run.research_run_id}.json"
        if target.exists():
            # Append-only, but metadata (produced_at_utc / producer_identity) is
            # explicitly NOT identity: a re-save of the same run+sequence is
            # idempotent even when only metadata differs. A different
            # run_fingerprint under the same run id is a real conflict.
            stored = self._load_pair(
                target,
                admission=admission,
                requirement=requirement,
                replay_manifest=replay_manifest,
            )
            if stored is None:
                raise FileExistsError(
                    f"refusing to overwrite non-canonical artifact: {target}"
                )
            if stored[0].run_fingerprint == run.run_fingerprint:
                return target  # idempotent (same identity inputs + same sequence)
            raise FileExistsError(
                f"append-only violation: {target} holds a different research run"
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(payload, encoding="utf-8")
        return target

    def save_block_record(self, sequence: CanonicalSequence) -> Path:
        """Record a BLOCKed sequence as a NON-canonical diagnostic artifact.

        The canonical loader ignores these files (their ``kind`` is not
        ``research_run``), so a blocked run can never become consumable.
        """
        if not sequence.blocked:
            raise ResearchRunStoreError("ONLY_BLOCKED_SEQUENCES_MAY_BE_RECORDED_AS_BLOCK")
        document: dict[str, Any] = {
            "kind": BLOCK_KIND,
            "non_authoritative": True,
            "sequence": sequence.model_dump(mode="json"),
        }
        target = (
            Path(self._roots[0])
            / "blocks"
            / f"{sequence.sequence_id}.json"
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            existing = json.loads(target.read_text(encoding="utf-8"))
            if existing == document:
                return target
            raise FileExistsError(f"append-only violation: {target}")
        target.write_text(json.dumps(document, sort_keys=True, indent=2), encoding="utf-8")
        return target

    def runs(self) -> tuple[ResearchRun, ...]:
        """Every canonical, binding-verified run (read-only; invalid files are invisible)."""
        return tuple(
            pair[0] for path in self._iter_files() if (pair := self._load_pair(path)) is not None
        )

    def files(self) -> list[Path]:
        return self._iter_files()

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return "ResearchRunStore(roots=" + repr([str(r) for r in self._roots]) + ")"
