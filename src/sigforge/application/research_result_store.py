"""Append-only canonical ResearchResult persistence."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sigforge.contracts.research_result import FINGERPRINT_TARGET, ResearchResult

RESULT_KIND = "research_result"
BLOCK_KIND = "research_result_block"


class ResearchResultStoreError(RuntimeError):
    """Fail-closed ResearchResult store error."""


class ResearchResultStore:
    """Canonical-only, append-only store for ResearchResult artifacts."""

    def __init__(
        self,
        roots: Sequence[Path | str],
        *,
        research_run_store: Any | None = None,
    ) -> None:
        self._roots = tuple(Path(root) for root in roots)
        if not self._roots:
            raise ResearchResultStoreError("RESEARCH_RESULT_STORE_EMPTY")
        self._research_run_store = research_run_store

    @classmethod
    def from_root(
        cls, root: Path | str, *, research_run_store: Any | None = None
    ) -> "ResearchResultStore":
        return cls([root], research_run_store=research_run_store)

    def _iter_files(self) -> list[Path]:
        paths: list[Path] = []
        for root in self._roots:
            if root.is_file():
                paths.append(root)
            elif root.is_dir():
                paths.extend(sorted(path for path in root.rglob("*.json") if path.is_file()))
        return list(dict.fromkeys(paths))

    def _load(self, path: Path) -> ResearchResult | None:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                return None
            if document.get("kind") != RESULT_KIND:
                return None
            if document.get("schema_version") != FINGERPRINT_TARGET:
                return None
            result = ResearchResult.model_validate(document["result"])
            if document.get("research_result_id") != result.research_result_id:
                return None
            if result.measurement_status == "BLOCKED":
                return None
            if self._research_run_store is not None:
                run = self._research_run_store.find_run(result.research_run_id)
                if run.research_unit_ref != result.research_unit_ref:
                    return None
                if (
                    run.dataset_identity.dataset_identity_fingerprint
                    != result.dataset_identity_fingerprint
                ):
                    return None
                if (
                    run.hypothesis_identity.research_hypothesis_ref
                    != result.hypothesis_ref
                ):
                    return None
        except Exception:  # noqa: BLE001 - malformed artifacts are invisible
            return None
        return result

    def find_by_id(self, research_result_id: str) -> ResearchResult:
        if not research_result_id or not str(research_result_id).strip():
            raise ResearchResultStoreError("RESEARCH_RESULT_REF_MISSING")
        matches = [
            result
            for path in self._iter_files()
            if (result := self._load(path)) is not None
            and result.research_result_id == research_result_id
        ]
        if not matches:
            raise ResearchResultStoreError("RESEARCH_RESULT_NOT_FOUND")
        if len(matches) > 1:
            raise ResearchResultStoreError("RESEARCH_RESULT_AMBIGUOUS")
        return matches[0]

    def find_by_run_and_trace(
        self, research_run_id: str, validation_trace_ids: Sequence[str]
    ) -> ResearchResult:
        wanted = tuple(sorted(dict.fromkeys(str(item) for item in validation_trace_ids)))
        matches = [
            result
            for path in self._iter_files()
            if (result := self._load(path)) is not None
            and result.research_run_id == research_run_id
            and result.validation_trace_ids == wanted
        ]
        if not matches:
            raise ResearchResultStoreError("RESEARCH_RESULT_NOT_FOUND")
        if len(matches) > 1:
            raise ResearchResultStoreError("RESEARCH_RESULT_AMBIGUOUS")
        return matches[0]

    def save(self, result: ResearchResult) -> Path:
        if result.measurement_status == "BLOCKED":
            raise ResearchResultStoreError("BLOCKED_RESULT_IS_NOT_CANONICAL")
        document = {
            "kind": RESULT_KIND,
            "schema_version": FINGERPRINT_TARGET,
            "research_result_id": result.research_result_id,
            "result": result.model_dump(mode="json"),
        }
        target = self._roots[0] / f"{result.research_result_id}.json"
        if target.exists():
            stored = self._load(target)
            if stored is None:
                raise ResearchResultStoreError("RESULT_ID_CONFLICT")
            if stored.canonical_payload() == result.canonical_payload():
                return target
            raise ResearchResultStoreError("RESULT_ID_CONFLICT")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(document, sort_keys=True, indent=2), encoding="utf-8")
        return target
