"""Append-only persistence for the Bootstrap Measurement plane (HG-BM).

The store is the audit substrate of the Bootstrap Measurement Authority. It
holds NO authority of its own: it never creates a candidate, never writes the
ProductionStrategyRegistry, never certifies anything and never executes.

Design rules (Human Gate HG-BM-04A / HG-BM-04B / HG-BM-06A):

* append-only JSONL; every record carries its own fingerprint
* no single mutable counter is the source of truth: attempt count, committed
  notional and the valid COMPLETE sample count are DERIVED from recorded rows
  (deterministic, auditable, tamper detectable)
* the namespace is physically isolated from the pilot evidence namespace
  (``pilot/evidence/``) - Bootstrap records must never land there
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from sigforge.contracts.bootstrap_measurement import (
    EXIT_AUTHORITIES,
    MEASUREMENT_STATES,
    MeasurementAuthorization,
)

KIND_AUTHORIZATION = "authorization"
KIND_MEASUREMENT = "measurement"
KIND_ATTEMPT = "attempt"
KIND_EXIT_PROVENANCE = "exit_provenance"
KIND_SAMPLE_EVALUATION = "sample_evaluation"
KIND_FILL_BINDING = "fill_binding"

NAMESPACE_DIR = "bootstrap_measurement"

MEASUREMENT_OPEN_STATES = (
    "ENTRY_PENDING_APPROVAL",
    "ENTRY_EXECUTED",
    "POSITION_OPEN",
    "EXIT_PENDING_APPROVAL",
)

MEASUREMENT_TERMINAL_STATES = ("COMPLETE", "EXCLUDE", "INVALID", "FAIL", "BLOCK")


class BootstrapMeasurementStoreError(RuntimeError):
    """Fail-closed store error (machine-readable reason)."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _record_fingerprint(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


class BootstrapMeasurementStore:
    """Append-only JSONL store rooted at ``<root>/bootstrap_measurement``."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)
        self._dir = self._root / NAMESPACE_DIR
        self._dir.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    @property
    def directory(self) -> Path:
        return self._dir

    def assert_isolation(self) -> None:
        """Records must never be written into the pilot evidence namespace."""
        rel = self._dir.relative_to(self._root).as_posix()
        if rel != NAMESPACE_DIR or "pilot" in rel:
            raise BootstrapMeasurementStoreError(f"BOOTSTRAP_STORE_PATH_INVALID:{rel}")

    # -- append ---------------------------------------------------------------

    def append_authorization(self, authorization: MeasurementAuthorization) -> dict:
        wanted = authorization.authorization_id
        if any(
            row.get("authorization_id") == wanted
            for row in self._read(KIND_AUTHORIZATION)
        ):
            raise BootstrapMeasurementStoreError(
                f"AUTHORIZATION_ALREADY_RECORDED:{wanted}"
            )
        return self._append(
            KIND_AUTHORIZATION,
            {
                "authorization_id": wanted,
                "authorization_fingerprint": authorization.authorization_fingerprint,
                "authorization": json.loads(authorization.model_dump_json()),
            },
        )

    def append_measurement(self, record: dict[str, Any]) -> dict:
        for field in ("authorization_id", "measurement_id", "state"):
            if not str(record.get(field) or "").strip():
                raise BootstrapMeasurementStoreError(f"MEASUREMENT_FIELD_MISSING:{field}")
        if str(record["state"]) not in MEASUREMENT_STATES:
            raise BootstrapMeasurementStoreError(
                f"MEASUREMENT_STATE_UNKNOWN:{record['state']}"
            )
        return self._append(KIND_MEASUREMENT, dict(record))

    def append_attempt(self, record: dict[str, Any]) -> dict:
        for field in ("authorization_id", "measurement_id", "attempt_ordinal"):
            if record.get(field) in (None, ""):
                raise BootstrapMeasurementStoreError(f"ATTEMPT_FIELD_MISSING:{field}")
        return self._append(KIND_ATTEMPT, dict(record))

    def append_exit_provenance(self, record: dict[str, Any]) -> dict:
        authority = str(record.get("exit_authority") or "")
        if authority not in EXIT_AUTHORITIES:
            raise BootstrapMeasurementStoreError(f"EXIT_AUTHORITY_UNKNOWN:{authority}")
        return self._append(KIND_EXIT_PROVENANCE, dict(record))

    def append_sample_evaluation(self, record: dict[str, Any]) -> dict:
        if str(record.get("state") or "") not in MEASUREMENT_STATES:
            raise BootstrapMeasurementStoreError(
                f"SAMPLE_STATE_UNKNOWN:{record.get('state')}"
            )
        return self._append(KIND_SAMPLE_EVALUATION, dict(record))

    def append_fill_binding(self, record: dict[str, Any]) -> dict:
        """Declaration of which real fills belong to one measurement.

        Append-only and idempotent-refusing: the first declaration for a
        measurement is the binding; a second, different declaration fails
        closed so a lifecycle can never be re-pointed at other fills.
        """
        measurement_id = str(record.get("measurement_id") or "")
        if not measurement_id:
            raise BootstrapMeasurementStoreError("FILL_BINDING_MEASUREMENT_MISSING")
        if self.find_measurement(measurement_id) is None:
            raise BootstrapMeasurementStoreError(
                f"FILL_BINDING_MEASUREMENT_UNKNOWN:{measurement_id}"
            )
        entry_ids = tuple(str(v) for v in record.get("entry_fill_ids") or ())
        exit_ids = tuple(str(v) for v in record.get("exit_fill_ids") or ())
        if not entry_ids:
            raise BootstrapMeasurementStoreError("FILL_BINDING_ENTRY_REQUIRED")
        existing = self.fill_binding(measurement_id)
        if existing is not None:
            if (
                tuple(existing.get("entry_fill_ids") or ()) != entry_ids
                or tuple(existing.get("exit_fill_ids") or ()) != exit_ids
            ):
                raise BootstrapMeasurementStoreError(
                    f"FILL_BINDING_ALREADY_DECLARED:{measurement_id}"
                )
            return existing
        return self._append(
            KIND_FILL_BINDING,
            {
                "measurement_id": measurement_id,
                "authorization_id": str(record.get("authorization_id") or ""),
                "entry_fill_ids": list(entry_ids),
                "exit_fill_ids": list(exit_ids),
            },
        )

    # -- read / derive --------------------------------------------------------

    def authorizations(self) -> tuple[dict, ...]:
        return tuple(self._read(KIND_AUTHORIZATION))

    def find_authorization(self, authorization_id: str) -> MeasurementAuthorization | None:
        for row in self._read(KIND_AUTHORIZATION):
            if row.get("authorization_id") != authorization_id:
                continue
            body = row.get("authorization") or {}
            return MeasurementAuthorization.model_validate(body)
        return None

    def measurements(self, authorization_id: str | None = None) -> tuple[dict, ...]:
        rows = self._read(KIND_MEASUREMENT)
        if authorization_id is not None:
            rows = [r for r in rows if r.get("authorization_id") == authorization_id]
        return tuple(rows)

    def attempts(self, authorization_id: str | None = None) -> tuple[dict, ...]:
        rows = self._read(KIND_ATTEMPT)
        if authorization_id is not None:
            rows = [r for r in rows if r.get("authorization_id") == authorization_id]
        return tuple(rows)

    def exit_provenance(self, measurement_id: str | None = None) -> tuple[dict, ...]:
        rows = self._read(KIND_EXIT_PROVENANCE)
        if measurement_id is not None:
            rows = [r for r in rows if r.get("measurement_id") == measurement_id]
        return tuple(rows)

    def sample_evaluations(self, authorization_id: str | None = None) -> tuple[dict, ...]:
        rows = self._read(KIND_SAMPLE_EVALUATION)
        if authorization_id is not None:
            rows = [r for r in rows if r.get("authorization_id") == authorization_id]
        return tuple(rows)

    def fill_bindings(self) -> tuple[dict, ...]:
        return tuple(self._read(KIND_FILL_BINDING))

    def fill_binding(self, measurement_id: str) -> dict | None:
        for row in self._read(KIND_FILL_BINDING):
            if str(row.get("measurement_id") or "") == measurement_id:
                return row
        return None

    def find_measurement(self, measurement_id: str) -> dict | None:
        """Latest recorded state row of one measurement (read-only)."""
        found: dict | None = None
        for row in self._read(KIND_MEASUREMENT):
            if str(row.get("measurement_id") or "") == measurement_id:
                found = row
        return found

    def attempt_count(self, authorization_id: str) -> int:
        """Attempts are DERIVED from append-only rows, never a mutable counter."""
        return len(self.attempts(authorization_id))

    def committed_notional(self, authorization_id: str) -> Decimal:
        total = Decimal("0")
        for row in self.attempts(authorization_id):
            value = row.get("notional")
            if value in (None, ""):
                continue
            total += Decimal(str(value))
        return total

    def open_measurement(self, authorization_id: str) -> dict | None:
        """The single open measurement of this authorization, if any."""
        open_ids: list[str] = []
        for row in self.measurements(authorization_id):
            mid = str(row.get("measurement_id") or "")
            state = str(row.get("state") or "")
            if not mid:
                continue
            if state in MEASUREMENT_OPEN_STATES:
                if mid not in open_ids:
                    open_ids.append(mid)
            elif state in MEASUREMENT_TERMINAL_STATES and mid in open_ids:
                open_ids.remove(mid)
        if not open_ids:
            return None
        for row in self.measurements(authorization_id):
            if str(row.get("measurement_id") or "") == open_ids[0]:
                return row
        return None

    def valid_complete_sample_count(self, authorization_id: str) -> int:
        """valid Economic Sample n: canonical COMPLETE evaluations only."""
        return sum(
            1
            for row in self.sample_evaluations(authorization_id)
            if str(row.get("state") or "") == "COMPLETE"
        )

    def excluded_sample_count(self, authorization_id: str) -> int:
        """Samples preserved as facts but excluded from the valid population."""
        return sum(
            1
            for row in self.sample_evaluations(authorization_id)
            if str(row.get("state") or "") == "EXCLUDE"
        )

    # -- internals ------------------------------------------------------------

    def _path(self, kind: str) -> Path:
        return self._dir / f"{kind}.jsonl"

    def _append(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.assert_isolation()
        stored = dict(payload)
        stored["kind"] = kind
        stored["record_id"] = f"bm-{uuid4().hex[:16]}"
        stored["recorded_at_utc"] = stored.get("recorded_at_utc") or _utc_now_iso()
        stored["record_fingerprint"] = _record_fingerprint(stored)
        path = self._path(kind)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(stored, ensure_ascii=False, sort_keys=True) + "\n")
        return stored

    def _read(self, kind: str) -> list[dict[str, Any]]:
        path = self._path(kind)
        if not path.is_file():
            return []
        out: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text:
                continue
            try:
                row = json.loads(text)
            except json.JSONDecodeError as exc:
                raise BootstrapMeasurementStoreError(
                    f"BOOTSTRAP_STORE_CORRUPT:{kind}"
                ) from exc
            if not isinstance(row, dict):
                raise BootstrapMeasurementStoreError(f"BOOTSTRAP_STORE_CORRUPT:{kind}")
            fingerprint = row.get("record_fingerprint")
            if fingerprint:
                recomputed = _record_fingerprint(
                    {k: v for k, v in row.items() if k != "record_fingerprint"}
                )
                if recomputed != fingerprint:
                    raise BootstrapMeasurementStoreError(
                        f"BOOTSTRAP_RECORD_TAMPERED:{kind}:{row.get('record_id')}"
                    )
            out.append(row)
        return out
