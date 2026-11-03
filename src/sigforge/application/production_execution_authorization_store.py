"""Append-only canonical store for ProductionExecutionAuthorization.

Layout (D7 §2 item 26):

```text
<root>/authorizations.jsonl    one JSON row per record, append-only
```

Lifecycle transitions (``APPROVED`` -> ``REVOKED``) append a NEW row carrying the
SAME ``authorization_id`` and a different ``authorization_fingerprint`` — exactly
the pattern already used by ``ProductionStrategyRegistry`` for authority
lifecycle transitions. The latest row for an id is the authoritative projection;
historical rows are never rewritten or deleted.

``attempt`` consumption deliberately does NOT live here (D7 §2 item 13): the
authorization store answers "what is allowed", the production attempt ledger
answers "what has been consumed".
"""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.contracts.production_execution_authorization import (
    STATUS_APPROVED,
    STATUS_REVOKED,
    ProductionExecutionAuthorization,
    ProductionExecutionAuthorizationError,
)

ROW_KIND = "production_execution_authorization"
DEFAULT_FILENAME = "authorizations.jsonl"
DEFAULT_ROOT = Path("data") / "canonical" / "production_execution_authorization"


class ProductionExecutionAuthorizationStoreError(RuntimeError):
    """Fail-closed authorization store error."""


class ProductionExecutionAuthorizationStore:
    """Append-only, fingerprint-protected authorization store."""

    def __init__(self, path: Path | str = DEFAULT_ROOT / DEFAULT_FILENAME) -> None:
        self._path = Path(path)

    @classmethod
    def default(cls) -> "ProductionExecutionAuthorizationStore":
        return cls(DEFAULT_ROOT / DEFAULT_FILENAME)

    @property
    def path(self) -> Path:
        return self._path

    # -- read ---------------------------------------------------------------

    def _rows(self) -> list[ProductionExecutionAuthorization]:
        if not self._path.is_file():
            return []
        out: list[ProductionExecutionAuthorization] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except Exception as exc:  # noqa: BLE001 - corrupt store fails closed
                raise ProductionExecutionAuthorizationStoreError(
                    "AUTHORIZATION_STORE_CORRUPT"
                ) from exc
            if not isinstance(row, dict) or row.get("kind") != ROW_KIND:
                raise ProductionExecutionAuthorizationStoreError(
                    "AUTHORIZATION_ARTIFACT_NON_CANONICAL"
                )
            try:
                out.append(
                    ProductionExecutionAuthorization.from_document(row["authorization"])
                )
            except Exception as exc:  # noqa: BLE001 - malformed record fails closed
                raise ProductionExecutionAuthorizationStoreError(
                    "AUTHORIZATION_RECORD_MALFORMED"
                ) from exc
        return out

    def records(self) -> tuple[ProductionExecutionAuthorization, ...]:
        """Every appended row (history preserved)."""

        return tuple(self._rows())

    def latest(self, authorization_id: str) -> ProductionExecutionAuthorization:
        """Latest authoritative projection for one authorization id."""

        if not authorization_id:
            raise ProductionExecutionAuthorizationStoreError("AUTHORIZATION_REF_MISSING")
        matches = [row for row in self._rows() if row.authorization_id == authorization_id]
        if not matches:
            raise ProductionExecutionAuthorizationStoreError("AUTHORIZATION_NOT_FOUND")
        return matches[-1]

    def find_by_strategy_decision_id(
        self, strategy_decision_id: str
    ) -> ProductionExecutionAuthorization:
        """Exact-one binding lookup (production authorization Model A: 1 authorization : 1 decision)."""

        if not strategy_decision_id:
            raise ProductionExecutionAuthorizationStoreError("AUTHORIZATION_REF_MISSING")
        latest: dict[str, ProductionExecutionAuthorization] = {}
        for row in self._rows():
            latest[row.authorization_id] = row
        matches = [
            row
            for row in latest.values()
            if row.strategy_decision_id == strategy_decision_id
        ]
        if not matches:
            raise ProductionExecutionAuthorizationStoreError(
                "AUTHORIZATION_NOT_FOUND_FOR_STRATEGY_DECISION"
            )
        if len(matches) > 1:
            raise ProductionExecutionAuthorizationStoreError(
                "AUTHORIZATION_AMBIGUOUS_FOR_STRATEGY_DECISION"
            )
        return matches[0]

    # -- write --------------------------------------------------------------

    def append(
        self, record: ProductionExecutionAuthorization
    ) -> ProductionExecutionAuthorization:
        """Append one record; only the APPROVED -> REVOKED transition is legal."""

        if record.authorization_id != record.compute_authorization_id():
            raise ProductionExecutionAuthorizationStoreError("AUTHORIZATION_ID_TAMPERED")
        if record.authorization_fingerprint != record.compute_authorization_fingerprint():
            raise ProductionExecutionAuthorizationStoreError(
                "AUTHORIZATION_FINGERPRINT_TAMPERED"
            )
        existing = [row for row in self._rows() if row.authorization_id == record.authorization_id]
        if existing:
            latest = existing[-1]
            if latest.authorization_fingerprint == record.authorization_fingerprint:
                return latest
            if latest.identity_payload() != record.identity_payload():
                raise ProductionExecutionAuthorizationStoreError(
                    "AUTHORIZATION_SCOPE_IMMUTABLE"
                )
            if not (
                latest.status == STATUS_APPROVED and record.status == STATUS_REVOKED
            ):
                raise ProductionExecutionAuthorizationStoreError(
                    "AUTHORIZATION_TRANSITION_ILLEGAL"
                )
        else:
            if record.status != STATUS_APPROVED:
                raise ProductionExecutionAuthorizationStoreError(
                    "AUTHORIZATION_FIRST_WRITE_MUST_BE_APPROVED"
                )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        row = {"kind": ROW_KIND, "authorization": record.to_document()}
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        return record


def read_authorization_for_decision(
    path: Path | str,
    strategy_decision_id: str,
) -> ProductionExecutionAuthorization:
    """Read-only exact-one lookup used by the T1/T2 verification seams."""

    return ProductionExecutionAuthorizationStore(path).find_by_strategy_decision_id(
        strategy_decision_id
    )


__all__ = [
    "DEFAULT_FILENAME",
    "DEFAULT_ROOT",
    "ProductionExecutionAuthorizationStore",
    "ProductionExecutionAuthorizationStoreError",
    "ProductionExecutionAuthorization",
    "ProductionExecutionAuthorizationError",
    "read_authorization_for_decision",
]
