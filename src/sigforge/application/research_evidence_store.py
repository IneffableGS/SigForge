"""Append-only persistence for candidate-free ResearchEvidence artifacts."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sigforge.contracts.research_evidence import FINGERPRINT_TARGET, ResearchEvidence

EVIDENCE_KIND = "research_evidence"


class ResearchEvidenceStoreError(RuntimeError):
    """Fail-closed ResearchEvidence store error."""


class ResearchEvidenceStore:
    """Canonical-only, append-only store with independent artifact identity."""

    def __init__(self, roots: Sequence[Path | str]) -> None:
        self._roots = tuple(Path(root) for root in roots)
        if not self._roots:
            raise ResearchEvidenceStoreError("RESEARCH_EVIDENCE_STORE_EMPTY")

    @classmethod
    def from_root(cls, root: Path | str) -> "ResearchEvidenceStore":
        return cls([root])

    def _iter_files(self) -> list[Path]:
        paths: list[Path] = []
        for root in self._roots:
            if root.is_file():
                paths.append(root)
            elif root.is_dir():
                paths.extend(sorted(p for p in root.rglob("*.json") if p.is_file()))
        return list(dict.fromkeys(paths))

    def _load(self, path: Path) -> ResearchEvidence | None:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                return None
            if document.get("kind") != EVIDENCE_KIND:
                return None
            if document.get("schema_version") != FINGERPRINT_TARGET:
                return None
            evidence = ResearchEvidence.model_validate(document["evidence"])
            if document.get("research_evidence_id") != evidence.research_evidence_id:
                return None
            if evidence.research_result_id != evidence.research_result_fingerprint:
                return None
            return evidence
        except Exception:  # noqa: BLE001 - malformed artifacts are invisible
            return None

    def records(self) -> tuple[ResearchEvidence, ...]:
        """Every canonical evidence artifact (read-only; malformed files are invisible)."""
        return tuple(
            evidence for path in self._iter_files() if (evidence := self._load(path)) is not None
        )

    def find_by_id(self, research_evidence_id: str) -> ResearchEvidence:
        if not str(research_evidence_id or "").strip():
            raise ResearchEvidenceStoreError("RESEARCH_EVIDENCE_REF_MISSING")
        matches = [
            evidence
            for path in self._iter_files()
            if (evidence := self._load(path)) is not None
            and evidence.research_evidence_id == research_evidence_id
        ]
        if not matches:
            raise ResearchEvidenceStoreError("RESEARCH_EVIDENCE_NOT_FOUND")
        if len(matches) > 1:
            raise ResearchEvidenceStoreError("RESEARCH_EVIDENCE_AMBIGUOUS")
        return matches[0]

    def find_by_result_id(self, research_result_id: str) -> ResearchEvidence:
        if not str(research_result_id or "").strip():
            raise ResearchEvidenceStoreError("RESEARCH_RESULT_REF_MISSING")
        matches = [
            evidence
            for path in self._iter_files()
            if (evidence := self._load(path)) is not None
            and evidence.research_result_id == research_result_id
        ]
        if not matches:
            raise ResearchEvidenceStoreError("RESEARCH_EVIDENCE_NOT_FOUND")
        if len(matches) > 1:
            raise ResearchEvidenceStoreError("RESEARCH_EVIDENCE_AMBIGUOUS")
        return matches[0]

    def save(self, evidence: ResearchEvidence) -> Path:
        target = self._roots[0] / f"{evidence.research_evidence_id}.json"
        document = {
            "kind": EVIDENCE_KIND,
            "schema_version": FINGERPRINT_TARGET,
            "research_evidence_id": evidence.research_evidence_id,
            "evidence": evidence.model_dump(mode="json"),
        }
        if target.exists():
            stored = self._load(target)
            if stored is None:
                raise ResearchEvidenceStoreError("RESEARCH_EVIDENCE_ID_CONFLICT")
            if stored.canonical_payload() == evidence.canonical_payload():
                return target
            raise ResearchEvidenceStoreError("RESEARCH_EVIDENCE_ID_CONFLICT")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(document, sort_keys=True, indent=2), encoding="utf-8")
        return target
