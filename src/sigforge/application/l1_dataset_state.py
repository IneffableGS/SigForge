"""Data-layer dataset state production + append-only store (C-L1-02 producer side).

The producer derives a ``DatasetStateRecord`` from artifacts that already
exist (day manifest presence/verification, coverage audit, byte verification).
It never invents a state and never upgrades one:

* lifecycle is forward-only (a lower rank may never be appended after a higher
  one for the same dataset);
* ``PARTIAL`` / ``UNSEALED`` / ``GAPPED`` never set ``INVALID`` (HG-L1-2);
* ``INVALID`` requires a real integrity/identity failure input.

Records are appended as JSONL. They are references, not identities (Q-01).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from sigforge.contracts.l1_dataset_state import (
    INTEGRITY_REASON_CODES,
    REASON_GAP_ABOVE_REQUIREMENT,
    REASON_PARTIAL_SYMBOLS_MISSING,
    REASON_UNSEALED_NO_MANIFEST,
    DatasetStateError,
    DatasetStateRecord,
    IntegrityStatus,
    LifecycleState,
    lifecycle_rank,
)

STORE_FILENAME = "l1_dataset_state.jsonl"
ROW_VERSION = "l1-dataset-state-row-v1"

MANIFEST_INVALID = "MANIFEST_FINGERPRINT_MISMATCH"
BYTE_MISMATCH = "UNDERLYING_BYTE_MISMATCH"
GAP_PROBLEM_PREFIX = "GAP_ABOVE_THRESHOLD"


def _coverage_problems(coverage_report: Mapping[str, Any] | None) -> tuple[str, ...]:
    """Collect the audit's own problem strings verbatim (never reinterpreted)."""
    if not coverage_report:
        return ()
    problems: list[str] = []
    for entry in (coverage_report.get("per_symbol") or {}).values():
        if not isinstance(entry, Mapping):
            continue
        for problem in entry.get("problems") or ():
            problems.append(str(problem))
    return tuple(sorted(dict.fromkeys(problems)))


def build_day_state_record(
    *,
    dataset_ref: str,
    expected_symbols: Sequence[str],
    present_symbols: Sequence[str],
    observed_at_utc: str,
    producer_identity: str,
    manifest_present: bool,
    manifest_verified: bool | None = None,
    byte_verification: bool | None = None,
    coverage_report: Mapping[str, Any] | None = None,
    evidence_refs: Sequence[str] = (),
    identity_refs: Mapping[str, str] | None = None,
) -> DatasetStateRecord:
    """Derive one dataset state record from existing evidence.

    ``manifest_verified`` / ``byte_verification`` are ``None`` when the check was
    not performed -- that is ``UNKNOWN``, never a pass and never a failure.
    """
    expected = {str(s) for s in expected_symbols}
    present = {str(s) for s in present_symbols}
    missing = sorted(expected - present)

    if manifest_present:
        lifecycle = LifecycleState.SEALED
    elif coverage_report:
        lifecycle = LifecycleState.VALIDATED
    elif present:
        lifecycle = LifecycleState.NORMALIZED
    else:
        lifecycle = LifecycleState.ACQUIRED

    problems = _coverage_problems(coverage_report)
    gapped = any(p.startswith(GAP_PROBLEM_PREFIX) for p in problems)

    reasons: list[str] = []
    if missing:
        reasons.append(REASON_PARTIAL_SYMBOLS_MISSING)
    if not manifest_present:
        reasons.append(REASON_UNSEALED_NO_MANIFEST)
    if gapped:
        reasons.append(REASON_GAP_ABOVE_REQUIREMENT)
    # The audit's own problem strings are carried verbatim so a requirement can
    # decide about ordering / duplicates without re-running the audit.
    reasons.extend(problems)

    if byte_verification is False:
        integrity = IntegrityStatus.INVALID
        reasons.append(BYTE_MISMATCH)
    elif manifest_verified is False:
        integrity = IntegrityStatus.INVALID
        reasons.append(MANIFEST_INVALID)
    elif manifest_verified is True and byte_verification is not False:
        integrity = IntegrityStatus.VALID
    else:
        integrity = IntegrityStatus.UNKNOWN

    return DatasetStateRecord(
        dataset_ref=dataset_ref,
        lifecycle=lifecycle,
        qualifiers={
            "partial": bool(missing),
            "gapped": gapped,
            "unsealed": not manifest_present,
        },
        integrity=integrity,
        reasons=tuple(reasons),
        evidence_refs=tuple(evidence_refs),
        identity_refs=dict(identity_refs or {}),
        observed_at_utc=observed_at_utc,
        producer_identity=producer_identity,
    )


class DatasetStateStore:
    """Append-only JSONL store; foreign or malformed rows stay invisible."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    @classmethod
    def from_root(cls, root: Path | str) -> "DatasetStateStore":
        return cls(Path(root) / STORE_FILENAME)

    # -- reads ----------------------------------------------------------------

    def _rows(self) -> list[dict[str, Any]]:
        if not self._path.is_file():
            return []
        rows: list[dict[str, Any]] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("kind") == "l1_dataset_state":
                rows.append(row)
        return rows

    def records(self) -> tuple[DatasetStateRecord, ...]:
        out: list[DatasetStateRecord] = []
        for row in self._rows():
            try:
                out.append(DatasetStateRecord.model_validate(row["record"]))
            except Exception:  # noqa: BLE001 - a malformed row is not a record
                continue
        return tuple(out)

    def records_for(self, dataset_ref: str) -> tuple[DatasetStateRecord, ...]:
        return tuple(r for r in self.records() if r.dataset_ref == dataset_ref)

    def latest_for(self, dataset_ref: str) -> DatasetStateRecord | None:
        candidates = self.records_for(dataset_ref)
        if not candidates:
            return None
        return max(
            candidates,
            key=lambda r: (lifecycle_rank(r.lifecycle), r.observed_at_utc),
        )

    # -- writes ---------------------------------------------------------------

    def append(self, record: DatasetStateRecord) -> Path:
        """Append one record; identical re-observation is idempotent.

        A lifecycle regression (a lower rank for the same dataset) is refused:
        state is forward-only. ``INVALID`` discoveries never regress lifecycle
        because they are appended as a record with the same lifecycle plus the
        integrity finding.
        """
        payload = record.artifact_payload()
        stored = self.records_for(record.dataset_ref)
        if any(r.artifact_payload() == payload for r in stored):
            return self._path
        for existing in stored:
            if lifecycle_rank(existing.lifecycle) > lifecycle_rank(record.lifecycle):
                raise DatasetStateError(
                    "DATASET_STATE_REGRESSION: stored lifecycle "
                    f"{existing.lifecycle} > appended {record.lifecycle} "
                    f"for {record.dataset_ref}"
                )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "kind": "l1_dataset_state",
            "version": ROW_VERSION,
            "record": payload,
        }
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
        return self._path


__all__ = [
    "BYTE_MISMATCH",
    "DatasetStateError",
    "DatasetStateStore",
    "GAP_PROBLEM_PREFIX",
    "INTEGRITY_REASON_CODES",
    "MANIFEST_INVALID",
    "ROW_VERSION",
    "STORE_FILENAME",
    "build_day_state_record",
]
