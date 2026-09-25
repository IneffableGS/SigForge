"""Append-only canonical Candidate Registry and lifecycle store."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.contracts.candidate import Candidate

CANDIDATE_LIFECYCLE = ("FORMED", "INVALID", "RETIRED")
_LIFECYCLE_TRANSITIONS = {
    None: {"FORMED"},
    "FORMED": {"INVALID", "RETIRED"},
    "INVALID": {"RETIRED"},
    "RETIRED": set(),
}


class CandidateRegistryError(RuntimeError):
    """Fail-closed Candidate registry error."""


class CandidateRegistry:
    """Canonical-only JSONL registry with exact lookup and collision checks."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    def _rows(self) -> list[dict[str, Any]]:
        if not self._path.is_file():
            return []
        rows: list[dict[str, Any]] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except Exception as exc:  # noqa: BLE001
                raise CandidateRegistryError("CANDIDATE_STORE_CORRUPT") from exc
            if not isinstance(row, dict) or row.get("kind") != "candidate":
                raise CandidateRegistryError("CANDIDATE_ARTIFACT_NON_CANONICAL")
            rows.append(row)
        return rows

    def register(self, candidate: Candidate) -> Candidate:
        candidate_id = candidate.candidate_id
        if not candidate_id:
            raise CandidateRegistryError("CANDIDATE_ID_MISSING")
        rows = self._rows()
        matches = [
            Candidate.model_validate(row.get("candidate"))
            for row in rows
            if row.get("candidate", {}).get("candidate_id") == candidate_id
        ]
        if matches:
            if all(item.canonical_payload() == candidate.canonical_payload() for item in matches):
                return matches[0]
            raise CandidateRegistryError("CANDIDATE_ID_COLLISION")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        row = {"kind": "candidate", "candidate": candidate.model_dump(mode="json")}
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        return candidate

    def find_by_id(self, candidate_id: str) -> Candidate:
        if not candidate_id:
            raise CandidateRegistryError("CANDIDATE_REF_MISSING")
        matches = [
            Candidate.model_validate(row["candidate"])
            for row in self._rows()
            if row["candidate"].get("candidate_id") == candidate_id
        ]
        if not matches:
            raise CandidateRegistryError("CANDIDATE_NOT_FOUND")
        if len(matches) > 1:
            raise CandidateRegistryError("CANDIDATE_AMBIGUOUS")
        return matches[0]

    def all(self) -> tuple[Candidate, ...]:
        return tuple(Candidate.model_validate(row["candidate"]) for row in self._rows())


@dataclass(frozen=True)
class CandidateLifecycleRecord:
    candidate_id: str
    status: str
    reason: str
    recorded_at_utc: str


class CandidateLifecycleStore:
    """Append-only lifecycle event log; lifecycle is independent of certification."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    def _records(self) -> list[CandidateLifecycleRecord]:
        if not self._path.is_file():
            return []
        out: list[CandidateLifecycleRecord] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if row.get("kind") != "candidate_lifecycle":
                    raise CandidateRegistryError("CANDIDATE_LIFECYCLE_CORRUPT")
                out.append(CandidateLifecycleRecord(**row["record"]))
        return out

    def append(self, candidate_id: str, status: str, *, reason: str) -> CandidateLifecycleRecord:
        if not candidate_id:
            raise CandidateRegistryError("CANDIDATE_ID_MISSING")
        if status not in CANDIDATE_LIFECYCLE:
            raise CandidateRegistryError("CANDIDATE_LIFECYCLE_UNKNOWN")
        records = self._records()
        current = next((r.status for r in reversed(records) if r.candidate_id == candidate_id), None)
        if status not in _LIFECYCLE_TRANSITIONS.get(current, set()):
            raise CandidateRegistryError(
                f"CANDIDATE_LIFECYCLE_TRANSITION:{current}->{status}"
            )
        from datetime import datetime, timezone

        record = CandidateLifecycleRecord(
            candidate_id=candidate_id,
            status=status,
            reason=reason,
            recorded_at_utc=datetime.now(timezone.utc).isoformat(),
        )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {"kind": "candidate_lifecycle", "record": record.__dict__},
                    sort_keys=True,
                )
                + "\n"
            )
        return record

    def current(self, candidate_id: str) -> CandidateLifecycleRecord:
        for record in reversed(self._records()):
            if record.candidate_id == candidate_id:
                return record
        raise CandidateRegistryError("CANDIDATE_LIFECYCLE_NOT_FOUND")
