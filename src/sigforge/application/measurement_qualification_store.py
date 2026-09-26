"""Append-only canonical store for MeasurementQualificationResult artifacts.

Mirrors the existing ``QualificationResultStore`` contract: canonical-only,
append-only, foreign or conflicting artifacts are never overwritten.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from sigforge.contracts.measurement_qualification_result import (
    FINGERPRINT_TARGET,
    MeasurementQualificationResult,
)

MEASUREMENT_QUALIFICATION_KIND = "measurement_qualification_result"


class MeasurementQualificationStoreError(RuntimeError):
    """Fail-closed measurement qualification store error."""


class MeasurementQualificationStore:
    """Canonical-only, append-only store with independent artifact identity."""

    def __init__(self, roots: Sequence[Path | str]) -> None:
        self._roots = tuple(Path(root) for root in roots)
        if not self._roots:
            raise MeasurementQualificationStoreError("MEASUREMENT_QUALIFICATION_STORE_EMPTY")

    @classmethod
    def from_root(cls, root: Path | str) -> "MeasurementQualificationStore":
        return cls([root])

    @classmethod
    def default(cls) -> "MeasurementQualificationStore":
        return cls([Path("docs/audits")])

    def _iter_files(self) -> list[Path]:
        paths: list[Path] = []
        for root in self._roots:
            if root.is_file():
                paths.append(root)
            elif root.is_dir():
                paths.extend(
                    sorted(p for p in root.rglob("measurement_qualification_result.json") if p.is_file())
                )
        return list(dict.fromkeys(paths))

    def _load(self, path: Path) -> MeasurementQualificationResult | None:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(document, dict):
                return None
            if document.get("kind") != MEASUREMENT_QUALIFICATION_KIND:
                return None
            if document.get("schema_version") != FINGERPRINT_TARGET:
                return None
            result = MeasurementQualificationResult.model_validate(document["result"])
            if document.get("measurement_qualification_result_id") != (
                result.measurement_qualification_result_id
            ):
                return None
            return result
        except Exception:  # noqa: BLE001 - malformed artifacts are invisible
            return None

    def find_by_id(self, measurement_qualification_result_id: str) -> MeasurementQualificationResult:
        ref = str(measurement_qualification_result_id or "").strip()
        if not ref:
            raise MeasurementQualificationStoreError("MEASUREMENT_QUALIFICATION_REF_MISSING")
        matches = [
            result
            for path in self._iter_files()
            if (result := self._load(path)) is not None
            and result.measurement_qualification_result_id == ref
        ]
        if not matches:
            raise MeasurementQualificationStoreError("MEASUREMENT_QUALIFICATION_NOT_FOUND")
        if len(matches) > 1:
            raise MeasurementQualificationStoreError("MEASUREMENT_QUALIFICATION_AMBIGUOUS")
        return matches[0]

    def find_by_unit(self, research_unit_ref: str) -> tuple[MeasurementQualificationResult, ...]:
        return tuple(
            result
            for path in self._iter_files()
            if (result := self._load(path)) is not None
            and result.research_unit_ref == research_unit_ref
        )

    def write(self, result: MeasurementQualificationResult, target: Path | str) -> Path:
        target = Path(target)
        if target.exists():
            existing = self._load(target)
            if existing is None:
                raise FileExistsError(
                    f"refusing to overwrite non-canonical artifact: {target}"
                )
            if existing.measurement_qualification_result_id == (
                result.measurement_qualification_result_id
            ):
                return target
            raise FileExistsError(
                f"append-only violation: {target} holds a different measurement qualification"
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        document = {
            "kind": MEASUREMENT_QUALIFICATION_KIND,
            "schema_version": FINGERPRINT_TARGET,
            "measurement_qualification_result_id": result.measurement_qualification_result_id,
            "result": result.model_dump(mode="json"),
        }
        target.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        return target

    def files(self) -> list[Path]:
        return self._iter_files()
