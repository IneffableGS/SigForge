"""Append-only evidence persistence for the HG-1 declaration-driven measurement.

One bounded real measurement must leave a durable, inspectable record of what the
venue actually did — even when the measurement fails.  This module owns exactly
two things:

* the canonical evidence *record* shape for one attempt (declaration identity,
  authorization, account scope, venue truth of both legs, arrival-BBO binding,
  funding, flat verification, sample/sequence status, timestamps), and
* an append-only JSONL writer for it (never rewrite, never truncate, fsync each
  append).

It adds no authority: the record reports what the canonical runtime already
reconciled.  A persistence failure is never swallowed — the caller raises
``EVIDENCE_PERSISTENCE_FAILURE`` and the measurement does not report success.

Fail-closed rules:
* a record that cannot be written raises :class:`FuturesMeasurementEvidenceError`;
* missing values stay missing (``None`` / ``""``), never invented;
* nothing here submits, cancels or mutates anything on a venue.
"""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

EVIDENCE_VERSION = "futures-measurement-evidence-v1"

#: Root of the measurement-plane state (one directory per research unit).
EVIDENCE_ROOT = Path("data/futures_measurement")
EVIDENCE_FILENAME = "evidence.jsonl"

REASON_PERSISTENCE_FAILED = "EVIDENCE_PERSISTENCE_FAILURE"


class FuturesMeasurementEvidenceError(RuntimeError):
    """Fail-closed evidence persistence error (message starts with a code)."""


def _jsonable(value: Any) -> Any:
    """JSON-safe projection (Decimal/str-ified, pydantic/sequence aware)."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    dump = getattr(value, "model_dump_json", None)
    if callable(dump):
        return json.loads(dump())
    payload = getattr(value, "canonical_payload", None)
    if callable(payload):
        return _jsonable(payload())
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    return str(value)


def append_jsonl_record(path: str | Path, record: Mapping[str, Any]) -> Path:
    """Append one JSON line to ``path`` (created if absent, never rewritten)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(_jsonable(record), sort_keys=True, ensure_ascii=False)
    with open(target, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return target


def persist_evidence(
    unit_ref: str,
    record: Mapping[str, Any],
    *,
    root: str | Path = EVIDENCE_ROOT,
    filename: str = EVIDENCE_FILENAME,
) -> Path:
    """Append one attempt's evidence record; a write failure is a hard failure."""
    if not str(unit_ref or "").strip():
        raise FuturesMeasurementEvidenceError(f"{REASON_PERSISTENCE_FAILED}:UNIT_REF_MISSING")
    target = Path(root) / str(unit_ref) / filename
    try:
        return append_jsonl_record(target, record)
    except Exception as exc:  # noqa: BLE001 - a lost record is never "success"
        raise FuturesMeasurementEvidenceError(
            f"{REASON_PERSISTENCE_FAILED}:{type(exc).__name__}:{exc}"
        ) from exc


def _leg_from_row(leg: Mapping[str, Any] | None) -> dict[str, Any]:
    """Venue truth of one leg exactly as the venue returned it (no projection)."""
    data = dict(leg or {})
    return {
        "submission": _jsonable(data.get("payload")),
        "ack": _jsonable(data.get("ack_raw")),
        "venue_row": _jsonable(data.get("venue_row")),
        "submitted_at_utc": str(data.get("submitted_at") or ""),
        "acknowledged_at_utc": str(data.get("acknowledged_at") or ""),
        "received_at_utc": str(data.get("received_at") or ""),
    }


def _observation(store: Any, observation_id: str) -> Any | None:
    if not observation_id or store is None:
        return None
    iter_all = getattr(store, "iter_all", None)
    if not callable(iter_all):
        return None
    try:
        for observation in iter_all():
            if str(getattr(observation, "observation_id", "")) == str(observation_id):
                return observation
    except Exception:  # noqa: BLE001 - a diagnostic lookup never fails the run
        return None
    return None


def bbo_leg_evidence(
    store: Any,
    *,
    leg_role: str,
    fill: Any | None,
) -> dict[str, Any]:
    """Diagnostic view of one leg's bound arrival-BBO (authority: receive clock).

    ``venue_event_time`` / ``local_receive_time`` / ``arrival_age_ms`` are
    diagnostics only; the binding authority stays ``local_receive_time`` (B3).
    """

    def _ms_between(later: str, earlier: str) -> float | None:
        from sigforge.contracts.canonical_serialization import canonical_timestamp

        try:
            end = __import__("datetime").datetime.fromisoformat(
                canonical_timestamp(later).replace("Z", "+00:00")
            )
            start = __import__("datetime").datetime.fromisoformat(
                canonical_timestamp(earlier).replace("Z", "+00:00")
            )
        except Exception:  # noqa: BLE001
            return None
        return (end - start).total_seconds() * 1000.0

    observation_id = str(getattr(fill, "arrival_bbo_observation_id", "") or "")
    row = {
        "leg_role": str(leg_role).upper(),
        "fill_id": str(getattr(fill, "fill_id", "") or ""),
        "arrival_bbo_observation_id": observation_id,
        "authority_clock": "local_receive_time",
        "observation_missing": False,
        "symbol": str(getattr(fill, "symbol", "") or ""),
        "source": "",
        "source_class": "",
        "venue_event_time": "",
        "local_receive_time": "",
        "bid": "",
        "ask": "",
        "arrival_age_ms": None,
        "arrival_slippage_usdt": _jsonable(
            getattr(fill, "arrival_slippage_usdt", None)
        ),
    }
    if not observation_id:
        row["observation_missing"] = True
        return row
    observation = _observation(store, observation_id)
    if observation is None:
        row["observation_missing"] = True
        return row
    receive_time = str(getattr(observation, "received_at_utc", "") or "")
    fill_receive = str(getattr(fill, "local_timestamp", "") or "")
    row.update(
        {
            "symbol": str(getattr(observation, "symbol", "") or row["symbol"]),
            "source": str(getattr(observation, "source", "") or ""),
            "source_class": str(getattr(observation, "source_class", "") or ""),
            "venue_event_time": str(getattr(observation, "observed_at_utc", "") or ""),
            "local_receive_time": receive_time,
            "bid": _jsonable(getattr(observation, "bid", None)),
            "ask": _jsonable(getattr(observation, "ask", None)),
        }
    )
    if receive_time and fill_receive:
        row["arrival_age_ms"] = _ms_between(fill_receive, receive_time)
    return row


def measurement_evidence_record(
    *,
    scope: Any,
    account_scope: str,
    attempt_id: str,
    entry_leg: Mapping[str, Any] | None,
    exit_leg: Mapping[str, Any] | None,
    entry_fill: Any | None,
    exit_fill: Any | None,
    funding: Any | None,
    flat: Any | None,
    capture: Any,
    sample: Any | None,
    sequence: Any | None,
    research_run_id: str = "",
    projection_probe: Mapping[str, Any] | None = None,
    status: str = "",
    failure: str = "",
    recorded_at_utc: str = "",
    bbo_legs: Sequence[Mapping[str, Any]] = (),
    attempt_ledger: Mapping[str, Any] | None = None,
    flatten_report: Mapping[str, Any] | None = None,
    local_resources: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Canonical record of one measurement attempt (facts only, no invention)."""
    return {
        "kind": "futures_measurement_attempt_evidence",
        "version": EVIDENCE_VERSION,
        "recorded_at_utc": str(recorded_at_utc),
        "attempt_id": str(attempt_id),
        "status": str(status),
        "failure": str(failure),
        "declaration": {
            "path": str(getattr(scope, "declaration_path", "") or ""),
            "fingerprint": str(getattr(scope, "declaration_fingerprint", "") or ""),
            "approved_at_utc": str(getattr(scope, "declaration_approved_at_utc", "") or ""),
        },
        "identity": {
            "research_unit_ref": str(getattr(scope, "research_unit_ref", "") or ""),
            "lock_sha256": str(getattr(scope, "lock_sha256", "") or ""),
            "research_unit_identity_sha256": str(
                getattr(scope, "research_unit_identity_sha256", "") or ""
            ),
            "dataset_identity_fingerprint": str(
                getattr(scope, "dataset_identity_fingerprint", "") or ""
            ),
            "hypothesis_mapping_fingerprint": str(
                getattr(scope, "mapping_fingerprint", "") or ""
            ),
            "procedure_identity": str(getattr(scope, "procedure_identity", "") or ""),
        },
        "authorization": {
            "authorization_id": str(getattr(scope, "authorization_id", "") or ""),
            "attempt_cap": getattr(scope, "attempt_cap", None),
            "valid_sample_target": getattr(scope, "valid_sample_target", None),
            "maximum_concurrent_open_measurement": getattr(
                scope, "maximum_concurrent_open_measurement", None
            ),
        },
        "scope": {
            "symbol": str(getattr(scope, "symbol", "") or ""),
            "direction": str(getattr(scope, "measurement_direction", "") or ""),
            "maximum_notional": _jsonable(getattr(scope, "maximum_notional", None)),
            "maximum_capital": _jsonable(getattr(scope, "maximum_capital", None)),
            "window_start_utc": _jsonable(getattr(scope, "window_start", None)),
            "window_end_utc": _jsonable(getattr(scope, "window_end", None)),
            "account_scope": str(account_scope or ""),
        },
        "entry": _leg_from_row(entry_leg),
        "exit": _leg_from_row(exit_leg),
        "entry_fill": _jsonable(entry_fill),
        "exit_fill": _jsonable(exit_fill),
        "bbo": {"required_legs": ["ENTRY", "EXIT"], "legs": list(bbo_legs)},
        "attempt_ledger": _jsonable(attempt_ledger) if attempt_ledger else None,
        "flatten_report": _jsonable(flatten_report) if flatten_report else None,
        "local_resources": _jsonable(local_resources) if local_resources else None,
        "funding": _jsonable(funding),
        "flat": _jsonable(flat),
        "capture": _jsonable(capture),
        "projection_probe": _jsonable(projection_probe or {}),
        "economic_sample": _jsonable(sample),
        "canonical_sequence": _jsonable(sequence),
        "research_run_id": str(research_run_id or ""),
        "safety": {
            "real_measurement_authorized": True,
            "real_trading_eligible": False,
            "frozen_zone": "NOT_TOUCHED",
        },
    }


def evidence_recorder(
    unit_ref: str,
    *,
    root: str | Path = EVIDENCE_ROOT,
    filename: str = EVIDENCE_FILENAME,
) -> Callable[[Mapping[str, Any]], Path]:
    """Bind :func:`persist_evidence` for one unit (the runner's recorder seam)."""
    return lambda record: persist_evidence(unit_ref, record, root=root, filename=filename)
