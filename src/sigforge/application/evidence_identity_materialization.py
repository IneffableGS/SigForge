"""Canonical EvidenceIdentityV1 materialization (CORE-CONVERGENCE-R2 SG-01).

Governed ownership::

    Research / Evidence substrate
        -> EvidenceIdentityV1
        -> QualificationResult
        -> Candidate

The identity is candidate-free and derived only from the HG-13 substrate
(verified ``ResearchRun`` + ``CanonicalSequence``), so this module never mints a
candidate, qualification, certification, authority, strategy decision or
runtime fact. The read-only :class:`EvidenceIdentityStore` keeps its read-only
contract; persistence lives here, in the exact row format that store consumes.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sigforge.application.evidence_identity_store import (
    EvidenceIdentityStore,
    EvidenceIdentityStoreError,
)
from sigforge.application.research_run_store import verify_run_binding
from sigforge.contracts.evidence_identity import EvidenceIdentityV1

ROW_KIND = "evidence_identity"
ROW_VERSION = 1
STORE_FILENAME = "evidence_identities.jsonl"


class EvidenceIdentityMaterializationError(RuntimeError):
    """Evidence identity cannot be materialized; callers must fail closed."""


class EvidenceIdentityWriter:
    """Append-only writer for the canonical EvidenceIdentityV1 store file."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    @classmethod
    def from_root(cls, root: Path | str) -> "EvidenceIdentityWriter":
        """Conventional store file under a canonical root directory."""
        return cls(Path(root) / STORE_FILENAME)

    def write(self, identity: EvidenceIdentityV1) -> Path:
        """Append one identity; identical re-materialization is idempotent."""
        if not isinstance(identity, EvidenceIdentityV1):
            raise EvidenceIdentityMaterializationError(
                "EVIDENCE_IDENTITY_NON_CANONICAL"
            )
        try:
            existing = EvidenceIdentityStore(self._path).find_by_id(
                identity.identity_id
            )
        except EvidenceIdentityStoreError as exc:
            if str(exc) != "EVIDENCE_IDENTITY_NOT_FOUND":
                # A store the canonical reader cannot resolve must never be
                # appended to: that would silently corrupt it for every reader.
                raise EvidenceIdentityMaterializationError(str(exc)) from exc
            existing = None
        if existing is not None:
            if existing.canonical_payload() != identity.canonical_payload():
                raise EvidenceIdentityMaterializationError(
                    "EVIDENCE_IDENTITY_ID_CONFLICT"
                )
            return self._path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "kind": ROW_KIND,
            "version": ROW_VERSION,
            "identity_id": identity.identity_id,
            "identity": identity.model_dump(mode="json"),
        }
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        return self._path


def materialize_evidence_identity(
    *,
    run: Any,
    sequence: Any,
    evidence_type: str,
    horizon: int,
    writer: EvidenceIdentityWriter,
    validation_trace_ids: tuple[str, ...] = (),
) -> EvidenceIdentityV1:
    """Derive, persist and re-read one canonical ``EvidenceIdentityV1``.

    Fail-closed: an unverifiable substrate, an unreadable/ambiguous store, or a
    round-trip mismatch never yields an identity.
    """
    try:
        identity = EvidenceIdentityV1.from_substrate(
            verify=verify_run_binding,
            run=run,
            sequence=sequence,
            evidence_type=evidence_type,
            horizon=horizon,
            validation_trace_ids=validation_trace_ids,
        )
    except Exception as exc:  # noqa: BLE001 - substrate refusal is BLOCK
        raise EvidenceIdentityMaterializationError(
            f"EVIDENCE_SUBSTRATE_INVALID:{exc}"
        ) from exc
    writer.write(identity)
    try:
        stored = EvidenceIdentityStore(writer.path).find_by_id(identity.identity_id)
    except EvidenceIdentityStoreError as exc:
        raise EvidenceIdentityMaterializationError(
            f"EVIDENCE_IDENTITY_ROUND_TRIP_UNRESOLVABLE:{exc}"
        ) from exc
    if stored.canonical_payload() != identity.canonical_payload():
        raise EvidenceIdentityMaterializationError(
            "EVIDENCE_IDENTITY_ROUND_TRIP_MISMATCH"
        )
    return stored
