"""HG-13 registry stores: HypothesisMappingRegistry + ExecutionModelRegistry (C5).

Append-only, canonical-only stores for the two registries HG-13 requires:

* a research→production hypothesis mapping must be registered *before* a run
  may bind it, and the verifier recomputes the mapping fingerprint
* an execution model must be registered (ACTIVE + fingerprint match) before a
  HISTORICAL_OOS_RECONSTRUCTED event may cite it

Neither store creates evidence, candidates or execution authority.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from sigforge.contracts.execution_model_registry import (
    ExecutionModelRecord,
    ExecutionModelRef,
    validate_execution_model_ref,
)
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
    validate_hypothesis_mapping,
)

MAPPING_KIND = "hypothesis_mapping"
EXECUTION_MODEL_KIND = "execution_model"

DEFAULT_REGISTRY_ROOT = "docs/registries"


class ResearchRegistryError(RuntimeError):
    """Fail-closed registry error (machine-readable reason)."""


class _JsonlRegistry:
    """Append-only JSONL registry with canonical-only parsing."""

    def __init__(self, path: Path, kind: str) -> None:
        self._path = path
        self._kind = kind

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> list[dict]:
        if not self._path.is_file():
            return []
        rows: list[dict] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text:
                continue
            try:
                doc = json.loads(text)
            except Exception:  # noqa: BLE001 - unparsable rows are invisible
                continue
            if isinstance(doc, dict) and doc.get("kind") == self._kind:
                rows.append(doc)
        return rows

    def append(self, record_fingerprint: str, payload: dict) -> Path:
        existing = {
            str(doc.get("record_fingerprint") or "") for doc in self.load()
        }
        if record_fingerprint in existing:
            return self._path  # idempotent
        document = {"kind": self._kind, "record_fingerprint": record_fingerprint, **payload}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(document, sort_keys=True) + "\n")
        return self._path


class HypothesisMappingStore:
    """Append-only research→production hypothesis mapping registry."""

    def __init__(self, roots: Sequence[Path | str]) -> None:
        if not roots:
            raise ResearchRegistryError("MAPPING_STORE_EMPTY")
        self._registries = [
            _JsonlRegistry(Path(root) / "hypothesis_mappings.jsonl", MAPPING_KIND)
            for root in roots
        ]

    @classmethod
    def from_root(cls, root: Path | str) -> "HypothesisMappingStore":
        return cls([Path(root)])

    def records(self) -> tuple[HypothesisMappingRecord, ...]:
        out: list[HypothesisMappingRecord] = []
        for registry in self._registries:
            for doc in registry.load():
                try:
                    out.append(
                        HypothesisMappingRecord.model_validate(doc.get("record") or {})
                    )
                except Exception:  # noqa: BLE001 - non-canonical rows are invisible
                    continue
        return tuple(out)

    def register(self, record: HypothesisMappingRecord) -> Path:
        registry = self._registries[0]
        return registry.append(
            record.record_fingerprint, {"record": record.model_dump(mode="json")}
        )

    def validate(self, identity: HypothesisIdentity) -> tuple[bool, tuple[str, ...]]:
        return validate_hypothesis_mapping(identity, self.records())


class ExecutionModelStore:
    """Append-only execution-model registry (contract only; no model semantics)."""

    def __init__(self, roots: Sequence[Path | str]) -> None:
        if not roots:
            raise ResearchRegistryError("EXECUTION_MODEL_STORE_EMPTY")
        self._registries = [
            _JsonlRegistry(Path(root) / "execution_models.jsonl", EXECUTION_MODEL_KIND)
            for root in roots
        ]

    @classmethod
    def from_root(cls, root: Path | str) -> "ExecutionModelStore":
        return cls([Path(root)])

    def records(self) -> tuple[ExecutionModelRecord, ...]:
        out: list[ExecutionModelRecord] = []
        for registry in self._registries:
            for doc in registry.load():
                try:
                    out.append(ExecutionModelRecord.model_validate(doc.get("record") or {}))
                except Exception:  # noqa: BLE001
                    continue
        return tuple(out)

    def register(self, record: ExecutionModelRecord) -> Path:
        registry = self._registries[0]
        return registry.append(
            record.record_fingerprint, {"record": record.model_dump(mode="json")}
        )

    def validate(
        self, ref: ExecutionModelRef | None, *, at_utc: str | None = None
    ) -> tuple[bool, tuple[str, ...]]:
        return validate_execution_model_ref(ref, self.records(), at_utc=at_utc)
