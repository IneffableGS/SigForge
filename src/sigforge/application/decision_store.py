"""Canonical CertificationDecision store (DEC-CERTAUTH-2026-09-16).

Read-only immutable artifact reader. This is NOT a certification authority:
it only locates, parses (canonical schema only) and persists decisions.

* locating by ref requires EXACTLY one canonical match
  (0 -> NOT_FOUND, >1 -> AMBIGUOUS; both fail closed)
* artifacts that are not canonical ``CertificationDecision`` JSON (e.g.
  legacy private decision-tree reports) are invisible to the store
* ``write`` is append-only: same decision_id is idempotent, a different
  decision id at the same target is refused (never overwritten)
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.canonical_serialization import is_hex64

DEFAULT_CERTIFICATION_GLOB = "docs/audits/**/certification_decision.json"


class DecisionStoreError(RuntimeError):
    """Fail-closed store error (carries a machine-readable reason)."""


class DecisionStore:
    def __init__(self, roots: Sequence[Path | str]) -> None:
        self._roots = tuple(Path(r) for r in roots)
        if not self._roots:
            raise DecisionStoreError("DECISION_STORE_EMPTY")

    @classmethod
    def from_root(cls, root: Path | str) -> "DecisionStore":
        return cls([Path(root)])

    @classmethod
    def default(cls) -> "DecisionStore":
        """Production default: repo-root certification glob (working dir)."""
        return cls([Path.cwd()])

    def _iter_files(self) -> list[Path]:
        files: list[Path] = []
        for root in self._roots:
            if root.is_file():
                files.append(root)
                continue
            if root.is_dir():
                files.extend(sorted(p for p in root.rglob("certification_decision.json") if p.is_file()))
                continue
            # glob-style patterns (e.g. docs/audits/**/certification_decision.json)
            pattern = str(root)
            if "*" in pattern or "?" in pattern:
                base = Path(pattern.split("**")[0] or ".")
                if not base.is_dir():
                    base = Path(".")
                files.extend(sorted(base.glob(pattern)))
        # de-duplicate, keep order
        seen: set[Path] = set()
        unique: list[Path] = []
        for f in files:
            if f not in seen:
                seen.add(f)
                unique.append(f)
        return unique

    def _load_canonical(self, path: Path) -> CertificationDecision | None:
        """Canonical schema only; anything else is invisible (fail-closed)."""
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            decision = CertificationDecision.model_validate(doc)
            self._assert_integrity(decision)
            return decision
        except Exception:
            return None

    @staticmethod
    def _assert_integrity(decision: CertificationDecision) -> None:
        if not is_hex64(decision.decision_id):
            raise DecisionStoreError("DECISION_ID_MALFORMED")
        if not is_hex64(decision.decision_fingerprint):
            raise DecisionStoreError("DECISION_FINGERPRINT_MALFORMED")
        if decision.computed_decision_id != decision.decision_id:
            raise DecisionStoreError("DECISION_ID_TAMPERED")
        if decision.computed_decision_fingerprint != decision.decision_fingerprint:
            raise DecisionStoreError("DECISION_FINGERPRINT_TAMPERED")

    def find_by_ref(self, ref: str) -> CertificationDecision:
        if not ref or not ref.strip():
            raise DecisionStoreError("DECISION_REF_MISSING")
        matches: list[CertificationDecision] = []
        for path in self._iter_files():
            decision = self._load_canonical(path)
            if decision is not None and decision.decision_id == ref:
                matches.append(decision)
        if not matches:
            raise DecisionStoreError("DECISION_ARTIFACT_NOT_FOUND")
        if len(matches) > 1:
            raise DecisionStoreError("DECISION_ARTIFACT_AMBIGUOUS")
        return matches[0]

    def write(self, decision: CertificationDecision, target: Path | str) -> Path:
        """Append-only persistence: same id is idempotent, different id refused."""
        target = Path(target)
        try:
            self._assert_integrity(decision)
        except DecisionStoreError:
            # Preserve append-only collision semantics for an already persisted
            # identity while still rejecting malformed/mismatched new writes.
            if target.exists():
                try:
                    existing = CertificationDecision.model_validate_json(
                        target.read_text(encoding="utf-8")
                    )
                    if existing.decision_id == decision.decision_id:
                        raise FileExistsError(
                            f"append-only collision: {target} holds a different decision payload"
                        )
                except FileExistsError:
                    raise
                except Exception:
                    pass
            raise
        if target.exists():
            try:
                existing = CertificationDecision.model_validate_json(
                    target.read_text(encoding="utf-8")
                )
                self._assert_integrity(existing)
            except Exception as exc:  # noqa: BLE001 - foreign artifact never overwritten
                raise FileExistsError(
                    f"refusing to overwrite non-canonical artifact: {target}"
                ) from exc
            if existing.decision_id == decision.decision_id:
                if existing.canonical_payload() == decision.canonical_payload():
                    return target
                raise FileExistsError(
                    f"append-only collision: {target} holds a different decision payload"
                )
            raise FileExistsError(
                f"append-only violation: {target} holds a different decision"
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(decision.model_dump_json(indent=2), encoding="utf-8")
        return target

    def files(self) -> list[Path]:
        return self._iter_files()

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        roots = [str(r) for r in self._roots]
        return "DecisionStore(roots=" + repr(roots) + ")"


def load_decision_document(path: Path | str) -> Any:
    """Raw JSON document (diagnostics only; never an authority input)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))
