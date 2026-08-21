"""P0: append-only pilot evidence namespace (physically isolated)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


class PilotEvidenceError(ValueError):
    """Pilot evidence contract violation (fail-closed)."""


# Certification fields must be present AND explicitly None.
REQUIRED_NONE_CERTIFICATION_FIELDS: tuple[str, ...] = (
    "candidate_id",
    "evidence_id",
    "dataset_fingerprint",
    "snapshot_manifest_id",
    "certification_status",
)

# Any attempt to write these keys is rejected outright.
FORBIDDEN_KEYS: frozenset[str] = frozenset(
    {
        "promotion_stage",
        "promotion_state",
        "real_trading_eligible",
        "certified",
        "certification_evidence",
    }
)

_SECRET_KEY_HINTS: tuple[str, ...] = (
    "api_key",
    "api_secret",
    "secret",
    "authorization",
    "credential",
    "password",
    "private_key",
    "token",
)

_ALLOWED_TOP_LEVEL: frozenset[str] = frozenset(
    {
        "pilot_run_id",
        "phase",
        "timestamp",
        "symbol",
        "side",
        "requested_notional",
        "actual_notional",
        "intent_source",
        "execution_truth",
        "fill_truth",
        "reconciliation_result",
        "tca",
        "watchdog_state",
        "safety_state",
        "approval_state",
        "stop_reason",
        "kind",
        "record_id",
    }
)


def _contains_secret_key(record: dict[str, Any]) -> str | None:
    for key in record:
        lowered = str(key).lower()
        if any(hint in lowered for hint in _SECRET_KEY_HINTS):
            return str(key)
        value = record[key]
        if isinstance(value, dict):
            nested = _contains_secret_key(value)
            if nested is not None:
                return nested
    return None


class PilotEvidenceStore:
    """Append-only JSONL evidence under ``<root>/pilot/evidence/<run_id>.jsonl``.

    Never writes to certification/promotion paths; rejects any record that
    attempts to carry certification values, promotion state, or secrets
    (rejection-only mentions of the promotion domain).
    """

    def __init__(self, root: str | Path, namespace: str = "pilot") -> None:
        if namespace != "pilot":
            raise PilotEvidenceError(f"evidence namespace must be 'pilot', got {namespace!r}")
        self._root = Path(root)
        self._dir = self._root / "pilot" / "evidence"
        self._dir.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def assert_isolation(self) -> None:
        """Evidence must live under pilot/ and never promotion/certification."""
        rel = self._dir.relative_to(self._root).as_posix()
        if not rel.startswith("pilot/") or "promotion" in rel:
            raise PilotEvidenceError(f"evidence path isolation broken: {rel}")

    def append(self, run_id: str, record: dict[str, Any]) -> dict[str, Any]:
        self.assert_isolation()
        if not run_id or not str(run_id).strip():
            raise PilotEvidenceError("run_id required")
        if not isinstance(record, dict):
            raise PilotEvidenceError("evidence record must be a dict")
        caller_namespace = record.get("namespace", "pilot")
        if caller_namespace != "pilot":
            raise PilotEvidenceError(
                f"evidence namespace must be 'pilot', got {caller_namespace!r}"
            )
        forbidden = FORBIDDEN_KEYS.intersection(record)
        if forbidden:
            raise PilotEvidenceError(
                f"forbidden key(s) in pilot evidence: {sorted(forbidden)}"
            )
        missing = [
            f
            for f in REQUIRED_NONE_CERTIFICATION_FIELDS
            if f not in record or record[f] is not None
        ]
        if missing:
            raise PilotEvidenceError(
                "certification fields must be present and None: "
                + ", ".join(missing)
            )
        secret_key = _contains_secret_key(record)
        if secret_key is not None:
            raise PilotEvidenceError(
                f"secret-like key rejected in pilot evidence: {secret_key}"
            )
        stored = dict(record)
        stored.setdefault("kind", "pilot_event")
        stored["record_id"] = f"pev-{uuid4().hex[:16]}"
        stored["timestamp"] = stored.get(
            "timestamp", datetime.now(timezone.utc).isoformat()
        )
        stored["namespace"] = "pilot"
        path = self._dir / f"{run_id}.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(stored, ensure_ascii=False, sort_keys=True) + "\n")
        return stored

    def records(self, run_id: str) -> list[dict[str, Any]]:
        path = self._dir / f"{run_id}.jsonl"
        if not path.exists():
            return []
        out: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as exc:  # pragma: no cover
                raise PilotEvidenceError(f"corrupt pilot evidence line: {exc}") from exc
        return out
