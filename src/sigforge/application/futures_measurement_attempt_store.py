"""Append-only attempt ledger for the HG-1 declaration-driven measurement plane.

``attempt_cap`` used to be a declaration *field* only: nothing remembered that an
attempt had already crossed the entry-execution submission boundary, so the same
authorization could be replayed.  This store is the measurement plane's own ledger —
deliberately separate from the HG-BM plane (whose caps are 50/60/1/1 and whose store
has different identities):

    data/futures_measurement/<unit>/attempts.jsonl

Consumption semantics follow the canonical procedure (HG-BM-04B, bound through
``procedure_identity``): an attempt is consumed when it enters entry execution
submission and is **never refunded**.  The ledger is append-only state rows:

    RESERVED     attempt reserved, no order submitted yet   -> NOT consumed
    SUBMITTING   written immediately BEFORE the order call  -> consumed (fail closed)
    SUBMITTED    order acknowledged (exchange order id)     -> consumed
    ABORTED      attempt ended without a complete sample    -> consumed
    COMPLETE     attempt produced the canonical sample      -> consumed

The replay guard blocks a new attempt for a ``(declaration_fingerprint,
authorization_id)`` key once the declared ``attempt_cap`` has been consumed.  A crash
before any submission leaves only ``RESERVED`` rows, which do not block a retry: no
order was sent, so nothing was consumed.  Attempt counts are always derived from the
rows — there is no mutable counter.

Nothing here submits, cancels or mutates anything on a venue.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from sigforge.application.futures_measurement_evidence import append_jsonl_record

ATTEMPT_STORE_VERSION = "futures-measurement-attempt-ledger-v1"

#: Root of the measurement-plane state (one directory per research unit).
ATTEMPT_ROOT = Path("data/futures_measurement")
ATTEMPT_FILENAME = "attempts.jsonl"

KIND_ATTEMPT_STATE = "futures_measurement_attempt_state"

STATE_RESERVED = "RESERVED"
STATE_SUBMITTING = "SUBMITTING"
STATE_SUBMITTED = "SUBMITTED"
STATE_ABORTED = "ABORTED"
STATE_COMPLETE = "COMPLETE"

#: States that prove the attempt crossed the entry-execution submission boundary.
CONSUMING_STATES: tuple[str, ...] = (
    STATE_SUBMITTING,
    STATE_SUBMITTED,
    STATE_ABORTED,
    STATE_COMPLETE,
)

PROVENANCE_RUNTIME = "runtime"
PROVENANCE_RECONSTRUCTED = "reconstructed_from_incident_record"

REASON_ALREADY_CONSUMED = "ATTEMPT_ALREADY_CONSUMED"
REASON_LEDGER_FAILURE = "ATTEMPT_LEDGER_FAILURE"
REASON_KEY_INCOMPLETE = "ATTEMPT_LEDGER_KEY_INCOMPLETE"
REASON_CAP_INVALID = "ATTEMPT_LEDGER_CAP_INVALID"

#: Reconstructed facts of HG-1 Attempt #1 (source: the incident record below).
#: They are recorded as provenance data, never as a runtime-generated original row.
INCIDENT_ATTEMPT_1: dict[str, Any] = {
    "attempt_id": "HG-1-SOLUSDT-1#1",
    "attempt_ordinal": 1,
    "authorization_id": "HG-1-SOLUSDT-1",
    "declaration_fingerprint": (
        "40a56014288be650246f190e151d8ca8c04692a3b4f97bbccef6a5942dd04705"
    ),
    "declaration_path": (
        "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-3.json"
    ),
    "unit_ref": "BM-EDGE-FUTURES-ROUNDTRIP-1",
    "symbol": "SOLUSDT",
    "state": STATE_ABORTED,
    "recorded_at_utc": "2026-09-25T15:12:18.661000Z",
    "failure": "EXECUTION_FILL_ROW_MALFORMED:entry fill projection (run_measurement)",
    "incident": {
        "source_artifact": "docs/audits/2026-09-25-hg1-attempt1-incident-record.md",
        "entry_order_id": "244405184774",
        "entry_trade_id": "3552680183",
        "exit_order_id": "244405309261",
        "exit_trade_id": "3552682854",
        "position_final_state": "FLAT",
        "economic_sample": "NOT_PRODUCED",
        "measurement_complete": False,
        "note": (
            "protective flatten used the same canonical order client; no canonical "
            "lifecycle, no arrival-BBO binding for the closing fill, funding NOT VERIFIED"
        ),
    },
}


class AttemptAlreadyConsumedError(RuntimeError):
    """The declared attempt cap for this key is already consumed (replay denied)."""


class AttemptLedgerError(RuntimeError):
    """Fail-closed attempt-ledger error (chain/write failure, incomplete key)."""


class FuturesMeasurementAttemptStore:
    """Append-only attempt state rows for one research unit."""

    def __init__(
        self,
        unit_ref: str,
        *,
        root: str | Path = ATTEMPT_ROOT,
        filename: str = ATTEMPT_FILENAME,
    ) -> None:
        if not str(unit_ref or "").strip():
            raise AttemptLedgerError(f"{REASON_LEDGER_FAILURE}:UNIT_REF_MISSING")
        self.unit_ref = str(unit_ref)
        self.path = Path(root) / self.unit_ref / filename

    # ---------------------------------------------------------------- reading

    def rows(self) -> tuple[dict[str, Any], ...]:
        """Every state row written so far (append-only, read back verbatim)."""
        if not self.path.is_file():
            return ()
        out: list[dict[str, Any]] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text:
                continue
            try:
                row = json.loads(text)
            except json.JSONDecodeError as exc:
                raise AttemptLedgerError(
                    f"{REASON_LEDGER_FAILURE}:MALFORMED_ROW:{exc}"
                ) from exc
            if isinstance(row, dict):
                out.append(row)
        return tuple(out)

    def attempts(
        self, declaration_fingerprint: str, authorization_id: str
    ) -> tuple[dict[str, Any], ...]:
        return tuple(
            row
            for row in self.rows()
            if str(row.get("declaration_fingerprint") or "") == str(declaration_fingerprint)
            and str(row.get("authorization_id") or "") == str(authorization_id)
        )

    def consumed_count(self, declaration_fingerprint: str, authorization_id: str) -> int:
        """Distinct attempts of this key that crossed the submission boundary."""
        return len(
            {
                str(row.get("attempt_id") or "")
                for row in self.attempts(declaration_fingerprint, authorization_id)
                if str(row.get("state") or "") in CONSUMING_STATES
            }
        )

    def consumed_attempt(
        self, declaration_fingerprint: str, authorization_id: str
    ) -> dict[str, Any] | None:
        for row in self.attempts(declaration_fingerprint, authorization_id):
            if str(row.get("state") or "") in CONSUMING_STATES:
                return row
        return None

    def attempt_state(self, attempt: Mapping[str, Any]) -> str:
        """Latest recorded state of one attempt (``""`` when only RESERVED exists)."""
        attempt_id = str(attempt.get("attempt_id") or "")
        state = ""
        for row in self.attempts(
            str(attempt.get("declaration_fingerprint") or ""),
            str(attempt.get("authorization_id") or ""),
        ):
            if str(row.get("attempt_id") or "") != attempt_id:
                continue
            state = str(row.get("state") or "")
        return state

    def attempt_crossed_submission(self, attempt: Mapping[str, Any]) -> bool:
        return self.attempt_state(attempt) in CONSUMING_STATES

    # ---------------------------------------------------------------- writing

    def guard(
        self,
        *,
        declaration_fingerprint: str,
        authorization_id: str,
        attempt_cap: int,
        unit_ref: str = "",
        symbol: str = "",
        declaration_path: str = "",
        recorded_at_utc: str = "",
    ) -> dict[str, Any]:
        """Reserve the next attempt, or deny it when the declared cap is spent."""
        fingerprint = str(declaration_fingerprint or "").strip()
        authorization = str(authorization_id or "").strip()
        if not fingerprint or not authorization:
            raise AttemptLedgerError(f"{REASON_KEY_INCOMPLETE}")
        if not isinstance(attempt_cap, int) or isinstance(attempt_cap, bool) or attempt_cap < 1:
            raise AttemptLedgerError(f"{REASON_CAP_INVALID}:{attempt_cap!r}")
        spent = self.consumed_count(fingerprint, authorization)
        if spent >= attempt_cap:
            raise AttemptAlreadyConsumedError(
                f"{REASON_ALREADY_CONSUMED}:{authorization}:"
                f"declaration={fingerprint[:12]}…:consumed={spent}:cap={attempt_cap}"
            )
        ordinals = {
            int(row.get("attempt_ordinal") or 0)
            for row in self.attempts(fingerprint, authorization)
        }
        ordinal = (max(ordinals) if ordinals else 0) + 1
        row = {
            "kind": KIND_ATTEMPT_STATE,
            "version": ATTEMPT_STORE_VERSION,
            "recorded_at_utc": str(recorded_at_utc or ""),
            "state": STATE_RESERVED,
            "consumed": False,
            "attempt_id": f"{authorization}#{ordinal}",
            "attempt_ordinal": ordinal,
            "authorization_id": authorization,
            "declaration_fingerprint": fingerprint,
            "declaration_path": str(declaration_path or ""),
            "unit_ref": str(unit_ref or self.unit_ref),
            "symbol": str(symbol or ""),
            "exchange_order_id": "",
            "failure": "",
            "provenance": {"source": PROVENANCE_RUNTIME},
        }
        return self._append(row)

    def mark(
        self,
        attempt: Mapping[str, Any],
        state: str,
        *,
        recorded_at_utc: str = "",
        exchange_order_id: str = "",
        failure: str = "",
        detail: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Append one state transition of an existing attempt."""
        if str(state) not in (
            STATE_RESERVED,
            STATE_SUBMITTING,
            STATE_SUBMITTED,
            STATE_ABORTED,
            STATE_COMPLETE,
        ):
            raise AttemptLedgerError(f"{REASON_LEDGER_FAILURE}:UNKNOWN_STATE:{state}")
        row = {
            "kind": KIND_ATTEMPT_STATE,
            "version": ATTEMPT_STORE_VERSION,
            "recorded_at_utc": str(recorded_at_utc or ""),
            "state": str(state),
            "consumed": str(state) in CONSUMING_STATES,
            "attempt_id": str(attempt.get("attempt_id") or ""),
            "attempt_ordinal": int(attempt.get("attempt_ordinal") or 0),
            "authorization_id": str(attempt.get("authorization_id") or ""),
            "declaration_fingerprint": str(attempt.get("declaration_fingerprint") or ""),
            "declaration_path": str(attempt.get("declaration_path") or ""),
            "unit_ref": str(attempt.get("unit_ref") or self.unit_ref),
            "symbol": str(attempt.get("symbol") or ""),
            "exchange_order_id": str(exchange_order_id or ""),
            "failure": str(failure or ""),
            "provenance": {"source": PROVENANCE_RUNTIME},
        }
        if detail:
            row["detail"] = dict(detail)
        return self._append(row)

    def _append(self, row: Mapping[str, Any]) -> dict[str, Any]:
        try:
            append_jsonl_record(self.path, row)
        except Exception as exc:  # noqa: BLE001 - an unrecorded attempt is never allowed
            raise AttemptLedgerError(
                f"{REASON_LEDGER_FAILURE}:{type(exc).__name__}:{exc}"
            ) from exc
        return dict(row)

    # ------------------------------------------------------------- backfill

    def backfill_attempt_1(self, *, recorded_at_utc: str = "") -> dict[str, Any] | None:
        """Record HG-1 Attempt #1 as ABORTED/CONSUMED from the incident record.

        Idempotent: a second call is a no-op.  The row is marked
        ``reconstructed_from_incident_record`` and carries the historical order/trade
        ids — it is never presented as a runtime-generated original row, and it can
        never express a COMPLETE sample.
        """
        source = INCIDENT_ATTEMPT_1
        existing = [
            row
            for row in self.attempts(
                str(source["declaration_fingerprint"]), str(source["authorization_id"])
            )
            if str((row.get("provenance") or {}).get("source") or "")
            == PROVENANCE_RECONSTRUCTED
            and str(row.get("attempt_id") or "") == str(source["attempt_id"])
        ]
        if existing:
            return None
        row = {
            "kind": KIND_ATTEMPT_STATE,
            "version": ATTEMPT_STORE_VERSION,
            "recorded_at_utc": str(recorded_at_utc or source["recorded_at_utc"]),
            "state": str(source["state"]),
            "consumed": True,
            "attempt_id": str(source["attempt_id"]),
            "attempt_ordinal": int(source["attempt_ordinal"]),
            "authorization_id": str(source["authorization_id"]),
            "declaration_fingerprint": str(source["declaration_fingerprint"]),
            "declaration_path": str(source["declaration_path"]),
            "unit_ref": str(source["unit_ref"]),
            "symbol": str(source["symbol"]),
            "exchange_order_id": str(source["incident"]["entry_order_id"]),
            "failure": str(source["failure"]),
            "detail": {
                "entry_trade_id": str(source["incident"]["entry_trade_id"]),
                "exit_order_id": str(source["incident"]["exit_order_id"]),
                "exit_trade_id": str(source["incident"]["exit_trade_id"]),
                "position_final_state": str(source["incident"]["position_final_state"]),
                "economic_sample": str(source["incident"]["economic_sample"]),
                "measurement_complete": bool(source["incident"]["measurement_complete"]),
                "note": str(source["incident"]["note"]),
            },
            "provenance": {
                "source": PROVENANCE_RECONSTRUCTED,
                "source_artifact": str(source["incident"]["source_artifact"]),
                "reconstructed_from_incident_record": True,
            },
        }
        return self._append(row)
