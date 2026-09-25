"""Read-only canonical EvidenceIdentityV1 persistence."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.canonical_serialization import is_hex64
from sigforge.contracts.evidence_identity import EvidenceIdentityV1


class EvidenceIdentityStoreError(RuntimeError):
    """Fail-closed canonical EvidenceIdentity store error."""


class EvidenceIdentityStore:
    """Load exact-one candidate-free EvidenceIdentityV1 records.

    This store deliberately has no write API: production provenance assembly
    may consume canonical evidence, but it never materializes evidence truth.
    """

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def _rows(self) -> list[EvidenceIdentityV1]:
        if not self._path.is_file():
            return []
        rows: list[EvidenceIdentityV1] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if (
                    not isinstance(row, dict)
                    or row.get("kind") != "evidence_identity"
                    or row.get("version") != 1
                ):
                    raise ValueError
                identity = EvidenceIdentityV1.model_validate(row["identity"])
                stored_id = row.get("identity_id")
                if not is_hex64(stored_id):
                    raise EvidenceIdentityStoreError(
                        "EVIDENCE_IDENTITY_TAMPERED"
                    )
                if stored_id != identity.identity_id:
                    raise EvidenceIdentityStoreError(
                        "EVIDENCE_IDENTITY_TAMPERED"
                    )
                rows.append(identity)
            except EvidenceIdentityStoreError:
                raise
            except Exception as exc:  # noqa: BLE001 - malformed artifacts fail closed
                raise EvidenceIdentityStoreError(
                    "EVIDENCE_IDENTITY_STORE_CORRUPT"
                ) from exc
        return rows

    def find_by_id(self, identity_id: str) -> EvidenceIdentityV1:
        if not isinstance(identity_id, str) or not identity_id.strip():
            raise EvidenceIdentityStoreError("EVIDENCE_IDENTITY_REF_MISSING")
        matches = [row for row in self._rows() if row.identity_id == identity_id]
        if not matches:
            raise EvidenceIdentityStoreError("EVIDENCE_IDENTITY_NOT_FOUND")
        if len(matches) != 1:
            raise EvidenceIdentityStoreError("EVIDENCE_IDENTITY_AMBIGUOUS")
        return matches[0]
