"""D7 — production execution attempt ledger (consumption truth).

Semantic source: ``docs/governance/2026-09-26-production-execution-authorization-decision.md``
(D7 §2 items 13, 14) and the existing measurement precedent
(``application/futures_measurement_attempt_store.py``).

```text
authorization store = "what is allowed"   (attempt_cap lives there)
attempt ledger      = "what was consumed" (states + consumption live here)
```

``RESERVED`` does not consume the authorization; ``SUBMITTING``, ``SUBMITTED``,
``ABORTED`` and ``COMPLETE`` do (a submission may have already left). Consumption
is append-only: there is no delete, no counter reset and no reuse of a consumed
``(authorization_id, attempt_ordinal)`` key.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.contracts.canonical_serialization import fingerprint

ROW_KIND = "production_execution_attempt"

STATE_RESERVED = "RESERVED"
STATE_SUBMITTING = "SUBMITTING"
STATE_SUBMITTED = "SUBMITTED"
STATE_ABORTED = "ABORTED"
STATE_COMPLETE = "COMPLETE"

_CONSUMING_STATES = (STATE_SUBMITTING, STATE_SUBMITTED, STATE_ABORTED, STATE_COMPLETE)
_ALL_STATES = (STATE_RESERVED, *_CONSUMING_STATES)

REASON_ALREADY_CONSUMED = "ATTEMPT_ALREADY_CONSUMED"
REASON_STATE_UNKNOWN = "ATTEMPT_STATE_UNKNOWN"
REASON_TRANSITION_ILLEGAL = "ATTEMPT_TRANSITION_ILLEGAL"

DEFAULT_ROOT = Path("data") / "canonical" / "production_execution_authorization"
DEFAULT_FILENAME = "attempts.jsonl"


class ProductionExecutionAttemptLedgerError(RuntimeError):
    """Fail-closed attempt ledger error."""


@dataclass(frozen=True)
class AttemptRecord:
    attempt_id: str
    authorization_id: str
    strategy_decision_id: str
    trade_intent_id: str
    attempt_ordinal: int
    state: str
    consumed: bool
    recorded_at_utc: str
    exchange_order_id: str = ""
    reason: str = ""

    def to_row(self) -> dict[str, Any]:
        return {"kind": ROW_KIND, "attempt": self.__dict__}


class ProductionExecutionAttemptLedger:
    """Append-only JSONL ledger of production execution attempts."""

    def __init__(self, path: Path | str = DEFAULT_ROOT / DEFAULT_FILENAME) -> None:
        self._path = Path(path)

    @classmethod
    def default(cls) -> "ProductionExecutionAttemptLedger":
        return cls(DEFAULT_ROOT / DEFAULT_FILENAME)

    @property
    def path(self) -> Path:
        return self._path

    def _rows(self) -> list[AttemptRecord]:
        if not self._path.is_file():
            return []
        out: list[AttemptRecord] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except Exception as exc:  # noqa: BLE001 - corrupt ledger fails closed
                raise ProductionExecutionAttemptLedgerError("ATTEMPT_LEDGER_CORRUPT") from exc
            if not isinstance(row, dict) or row.get("kind") != ROW_KIND:
                raise ProductionExecutionAttemptLedgerError(
                    "ATTEMPT_ROW_NON_CANONICAL"
                )
            try:
                out.append(AttemptRecord(**row["attempt"]))
            except Exception as exc:  # noqa: BLE001
                raise ProductionExecutionAttemptLedgerError(
                    "ATTEMPT_ROW_MALFORMED"
                ) from exc
        return out

    def records(self) -> tuple[AttemptRecord, ...]:
        return tuple(self._rows())

    def latest(self, attempt_id: str) -> AttemptRecord:
        if not attempt_id:
            raise ProductionExecutionAttemptLedgerError("ATTEMPT_REF_MISSING")
        matches = [row for row in self._rows() if row.attempt_id == attempt_id]
        if not matches:
            raise ProductionExecutionAttemptLedgerError("ATTEMPT_NOT_FOUND")
        return matches[-1]

    def consumed_count(self, authorization_id: str) -> int:
        """Distinct consumed attempt ordinals under one authorization."""

        if not authorization_id:
            raise ProductionExecutionAttemptLedgerError("ATTEMPT_REF_MISSING")
        consumed: set[int] = set()
        for row in self._rows():
            if row.authorization_id != authorization_id:
                continue
            if row.state in _CONSUMING_STATES:
                consumed.add(int(row.attempt_ordinal))
        return len(consumed)

    def attempt_available(self, authorization_id: str, attempt_cap: int) -> bool:
        return self.consumed_count(authorization_id) < int(attempt_cap)

    def reserve(
        self,
        *,
        authorization_id: str,
        strategy_decision_id: str,
        attempt_cap: int,
        trade_intent_id: str = "",
        now: datetime | None = None,
    ) -> AttemptRecord:
        """Reserve the next attempt ordinal; a consumed authorization is denied."""

        if not authorization_id or not strategy_decision_id:
            raise ProductionExecutionAttemptLedgerError("ATTEMPT_LEDGER_KEY_INCOMPLETE")
        rows = self._rows()
        # Idempotency is keyed on each attempt's LATEST state: a historical
        # RESERVED row followed by SUBMITTED/ABORTED must never resurrect.
        latest: dict[str, AttemptRecord] = {}
        for row in rows:
            latest[row.attempt_id] = row
        for row in latest.values():
            if (
                row.authorization_id == authorization_id
                and row.state == STATE_RESERVED
                and (not trade_intent_id or row.trade_intent_id == trade_intent_id)
            ):
                return row
        consumed = self.consumed_count(authorization_id)
        if consumed >= int(attempt_cap):
            raise ProductionExecutionAttemptLedgerError(
                f"{REASON_ALREADY_CONSUMED}:{authorization_id}"
            )
        ordinal = consumed + 1
        attempt_id = fingerprint(
            {"fingerprint_target": "production_execution_attempt_v1",
             "authorization_id": authorization_id,
             "attempt_ordinal": ordinal}
        )
        record = AttemptRecord(
            attempt_id=attempt_id,
            authorization_id=authorization_id,
            strategy_decision_id=strategy_decision_id,
            trade_intent_id=trade_intent_id,
            attempt_ordinal=ordinal,
            state=STATE_RESERVED,
            consumed=False,
            recorded_at_utc=_utc_text(now),
        )
        self._append(record)
        return record

    def mark(
        self,
        attempt_id: str,
        state: str,
        *,
        exchange_order_id: str = "",
        reason: str = "",
        now: datetime | None = None,
    ) -> AttemptRecord:
        """Append a new state row for one attempt (append-only transitions)."""

        if state not in _ALL_STATES:
            raise ProductionExecutionAttemptLedgerError(f"{REASON_STATE_UNKNOWN}:{state}")
        latest = self.latest(attempt_id)
        if latest.state in (STATE_COMPLETE, STATE_ABORTED):
            if latest.state == state:
                return latest
            raise ProductionExecutionAttemptLedgerError(
                f"{REASON_TRANSITION_ILLEGAL}:{latest.state}->{state}"
            )
        if state == STATE_RESERVED:
            raise ProductionExecutionAttemptLedgerError(
                f"{REASON_TRANSITION_ILLEGAL}:{latest.state}->{state}"
            )
        record = AttemptRecord(
            attempt_id=latest.attempt_id,
            authorization_id=latest.authorization_id,
            strategy_decision_id=latest.strategy_decision_id,
            trade_intent_id=latest.trade_intent_id,
            attempt_ordinal=latest.attempt_ordinal,
            state=state,
            consumed=state in _CONSUMING_STATES,
            recorded_at_utc=_utc_text(now),
            exchange_order_id=exchange_order_id or latest.exchange_order_id,
            reason=reason,
        )
        self._append(record)
        return record

    def _append(self, record: AttemptRecord) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record.to_row(), sort_keys=True) + "\n")


def _utc_text(value: datetime | None) -> str:
    moment = value or datetime.now(timezone.utc)
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ProductionExecutionAttemptLedgerError("ATTEMPT_TIMESTAMP_NAIVE")
    return moment.astimezone(timezone.utc).isoformat()


__all__ = [
    "AttemptRecord",
    "DEFAULT_FILENAME",
    "DEFAULT_ROOT",
    "ProductionExecutionAttemptLedger",
    "ProductionExecutionAttemptLedgerError",
    "REASON_ALREADY_CONSUMED",
    "STATE_ABORTED",
    "STATE_COMPLETE",
    "STATE_RESERVED",
    "STATE_SUBMITTED",
    "STATE_SUBMITTING",
]
