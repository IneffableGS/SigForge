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
    run: ResearchRun, sequence: CanonicalSequence
) -> tuple[bool, tuple[str, ...]]:
    """Recompute the run/sequence binding (never trusts stored strings)."""
    reasons: list[str] = []
    if not sequence.is_canonical:
        reasons.append("SEQUENCE_BLOCKED")
    if run.sequence_ref.sequence_id != sequence.sequence_id:
        reasons.append("SEQUENCE_ID_MISMATCH")
    if run.sequence_ref.sequence_fingerprint != sequence.sequence_fingerprint:
        reasons.append("SEQUENCE_FINGERPRINT_MISMATCH")
    if run.research_run_id != sequence.research_run_id:
        reasons.append("RUN_ID_MISMATCH")
    return (not reasons), tuple(reasons)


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

    def _load_pair(self, path: Path) -> tuple[ResearchRun, CanonicalSequence] | None:
        """Canonical schema only; anything else is invisible (fail-closed)."""
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or doc.get("kind") != RUN_KIND:
                return None
            run = ResearchRun.model_validate(doc["run"])
            sequence = CanonicalSequence.model_validate(doc["sequence"])
        except Exception:  # noqa: BLE001 - unparsable artifact is invisible
            return None
        if not sequence.is_canonical:
            return None
        return run, sequence

    # -- reads ----------------------------------------------------------------

    def find_run(self, research_run_id: str) -> ResearchRun:
        if not research_run_id or not research_run_id.strip():
            raise ResearchRunStoreError("RESEARCH_RUN_REF_MISSING")
        run, _sequence = self._find_pair_by_run_id(research_run_id)
        return run

    def load_sequence(self, sequence_id: str) -> CanonicalSequence:
        if not sequence_id or not sequence_id.strip():
            raise ResearchRunStoreError("SEQUENCE_REF_MISSING")
        matches: list[tuple[ResearchRun, CanonicalSequence]] = []
        for path in self._iter_files():
            pair = self._load_pair(path)
            if pair is not None and pair[1].sequence_id == sequence_id:
                matches.append(pair)
        if not matches:
            raise ResearchRunStoreError("SEQUENCE_NOT_FOUND")
        if len(matches) > 1:
            raise ResearchRunStoreError("SEQUENCE_AMBIGUOUS")
        return matches[0][1]

    def _find_pair_by_run_id(
        self, research_run_id: str
    ) -> tuple[ResearchRun, CanonicalSequence]:
        matches: list[tuple[ResearchRun, CanonicalSequence]] = []
        for path in self._iter_files():
            pair = self._load_pair(path)
            if pair is not None and pair[0].research_run_id == research_run_id:
                matches.append(pair)
        if not matches:
            raise ResearchRunStoreError("RESEARCH_RUN_NOT_FOUND")
        if len(matches) > 1:
            raise ResearchRunStoreError("RESEARCH_RUN_AMBIGUOUS")
        return matches[0]

    # -- writes ---------------------------------------------------------------

    def save_run(
        self, run: ResearchRun, sequence: CanonicalSequence
    ) -> Path:
        """Persist one canonical run/sequence pair (append-only, fail-closed)."""
        ok, reasons = verify_run_binding(run, sequence)
        if not ok:
            if "SEQUENCE_BLOCKED" in reasons:
                raise ResearchRunStoreError("BLOCKED_SEQUENCE_IS_NOT_CANONICAL")
            raise ResearchRunStoreError("RUN_SEQUENCE_BINDING_INVALID:" + ",".join(reasons))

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
            stored = self._load_pair(target)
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

    def files(self) -> list[Path]:
        return self._iter_files()

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return "ResearchRunStore(roots=" + repr([str(r) for r in self._roots]) + ")"
