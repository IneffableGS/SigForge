"""RG-05 Attempt Ledger (append-only, idempotent, fail-closed).

* entries are canonical ResearchAttempt records
* same attempt_id + same payload -> IDEMPOTENT
* same attempt_id + different payload -> CONFLICT (fail-closed)
* when bound to an EnumerationResult, any attempt whose attempt_id is not in
  the enumeration is rejected (post-LOCK expansion / unregistered attempt)
* the ledger preserves FAILED/BLOCKED attempts (search history is evidence)
* runtime attempt-ledger enforcement does NOT exist inside evaluate_claim:
  this ledger is the governance-side evidence mechanism (RG-05 prerequisite)
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from sigforge.contracts.research_attempt import ResearchAttempt


class AttemptLedgerError(RuntimeError):
    """Fail-closed ledger error (machine-readable reason)."""


class AttemptLedger:
    def __init__(
        self,
        roots: Sequence[Path | str],
        enumeration: Any | None = None,
    ) -> None:
        self._roots = tuple(Path(r) for r in roots)
        if not self._roots:
            raise AttemptLedgerError("ATTEMPT_LEDGER_EMPTY")
        self.enumeration = enumeration
        self.entries: list[ResearchAttempt] = []
        self._paths: list[Path] = []
        for root in self._roots:
            p = Path(root)
            if p.is_file():
                self._paths.append(p)
                self._load_file(p)
        self._enforce_enumeration_bound()

    # -- persistence -----------------------------------------------------------

    def _load_file(self, path: Path) -> None:
        if not path.exists():
            return
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - foreign file fails closed
            raise AttemptLedgerError(f"ATTEMPT_LEDGER_UNREADABLE:{path}") from exc
        if not isinstance(doc, dict) or doc.get("kind") != "attempt_ledger":
            return
        for entry in doc.get("entries") or []:
            self.entries.append(ResearchAttempt.model_validate(entry))
            if path not in self._paths:
                self._paths.append(path)

    def _enforce_enumeration_bound(self) -> None:
        if self.enumeration is None:
            return
        allowed = set(self.enumeration.attempt_ids)
        for entry in self.entries:
            if entry.attempt_id not in allowed:
                raise AttemptLedgerError(
                    f"UNREGISTERED_ATTEMPT:{entry.attempt_id}"
                )

    def write(self, attempt: ResearchAttempt, target: Path | str) -> Path:
        """Append one attempt to the ledger file (append-only + idempotent)."""
        if self.enumeration is not None:
            allowed = set(self.enumeration.attempt_ids)
            if attempt.attempt_id not in allowed:
                raise AttemptLedgerError(
                    f"UNREGISTERED_ATTEMPT:{attempt.attempt_id}"
                )
        target = Path(target)
        entries: list[dict[str, Any]] = []
        if target.exists():
            doc = json.loads(target.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or doc.get("kind") != "attempt_ledger":
                raise AttemptLedgerError(f"FOREIGN_ARTIFACT:{target}")
            entries = list(doc.get("entries") or [])
            for row in entries:
                row_id = row.get("attempt_id")
                if row_id == attempt.attempt_id:
                    stored = ResearchAttempt.model_validate(row)
                    if stored.model_dump(mode="json") != attempt.model_dump(mode="json"):
                        raise AttemptLedgerError(
                            f"ATTEMPT_CONFLICT:{attempt.attempt_id}"
                        )
                    return target  # idempotent
        row = json.loads(attempt.model_dump_json())
        row["attempt_id"] = attempt.attempt_id
        entries.append(row)
        target.parent.mkdir(parents=True, exist_ok=True)
        doc = {
            "kind": "attempt_ledger",
            "enumeration_fingerprint": (
                self.enumeration.enumeration_fingerprint
                if self.enumeration is not None
                else None
            ),
            "entries": entries,
        }
        target.write_text(json.dumps(doc, sort_keys=True, indent=2), encoding="utf-8")
        self.entries.append(attempt)
        return target

    def find_by_id(self, attempt_id: str) -> ResearchAttempt:
        for entry in self.entries:
            if entry.attempt_id == attempt_id:
                return entry
        for path in self._paths:
            if path.exists():
                self._load_file(path)
        for entry in self.entries:
            if entry.attempt_id == attempt_id:
                return entry
        raise AttemptLedgerError(f"ATTEMPT_NOT_FOUND:{attempt_id}")

    def count(self) -> int:
        return len(self.entries)
