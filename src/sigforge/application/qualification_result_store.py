"""QualificationResultStore (HG-QR-08): append-only canonical artifact store.

Mirrors the DecisionStore contract:

* canonical-only parsing (foreign/private JSON is invisible)
* find_by_id requires exactly one match (0 -> NOT_FOUND, >1 -> AMBIGUOUS)
* write is append-only: same result_id is idempotent, a different result at
  the same target is refused (never overwritten)
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from sigforge.contracts.qualification_result import QualificationResult

DEFAULT_QUALIFICATION_GLOB = "docs/audits/**/qualification_result.json"


class QualificationResultStoreError(RuntimeError):
    """Fail-closed store error (machine-readable reason)."""


class QualificationResultStore:
    def __init__(self, roots: Sequence[Path | str]) -> None:
        self._roots = tuple(Path(r) for r in roots)
        if not self._roots:
            raise QualificationResultStoreError("QUALIFICATION_STORE_EMPTY")

    @classmethod
    def from_root(cls, root: Path | str) -> "QualificationResultStore":
        return cls([Path(root)])

    @classmethod
    def default(cls) -> "QualificationResultStore":
        """Production default: repo-root qualification glob (working dir)."""
        return cls([Path.cwd()])

    def _iter_files(self) -> list[Path]:
        files: list[Path] = []
        for root in self._roots:
            if root.is_file():
                files.append(root)
                continue
            if root.is_dir():
                files.extend(
                    sorted(p for p in root.rglob("qualification_result.json") if p.is_file())
                )
                continue
            pattern = str(root)
            if "*" in pattern or "?" in pattern:
                base = Path(pattern.split("**")[0] or ".")
                if not base.is_dir():
                    base = Path(".")
                files.extend(sorted(base.glob(pattern)))
        seen: set[Path] = set()
        unique: list[Path] = []
        for f in files:
            if f not in seen:
                seen.add(f)
                unique.append(f)
        return unique

    def _load_canonical(self, path: Path) -> QualificationResult | None:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or doc.get("kind") != "qualification_result":
                return None
            return QualificationResult.model_validate(doc["result"])
        except Exception:
            return None

    def find_by_id(self, result_id: str) -> QualificationResult:
        if not result_id or not result_id.strip():
            raise QualificationResultStoreError("QUALIFICATION_REF_MISSING")
        matches: list[QualificationResult] = []
        for path in self._iter_files():
            result = self._load_canonical(path)
            if result is not None and result.result_id == result_id:
                matches.append(result)
        if not matches:
            raise QualificationResultStoreError("QUALIFICATION_ARTIFACT_NOT_FOUND")
        if len(matches) > 1:
            raise QualificationResultStoreError("QUALIFICATION_ARTIFACT_AMBIGUOUS")
        return matches[0]

    def write(self, result: QualificationResult, target: Path | str) -> Path:
        target = Path(target)
        if target.exists():
            try:
                doc = json.loads(target.read_text(encoding="utf-8"))
                existing = QualificationResult.model_validate(doc["result"])
            except Exception as exc:  # noqa: BLE001 - foreign artifact never overwritten
                raise FileExistsError(
                    f"refusing to overwrite non-canonical artifact: {target}"
                ) from exc
            if existing.result_id == result.result_id:
                return target
            raise FileExistsError(
                f"append-only violation: {target} holds a different qualification result"
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        doc = {"kind": "qualification_result", "result": result.model_dump(mode="json")}
        target.write_text(json.dumps(doc, sort_keys=True, indent=2), encoding="utf-8")
        return target

    def files(self) -> list[Path]:
        return self._iter_files()
