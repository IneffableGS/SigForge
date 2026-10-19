"""Production Strategy Registry — durable production authorization plane.

Answers exactly ONE question: which certified strategy version is currently
authorized to bind into the production strategy path. It is NOT an execution
engine, never produces intents, and never touches the execution seam.

Canonical ownership (Production Governance Hardening, GAP-A / GAP-C):

* CertificationDecision stays an append-only artifact with an issue timestamp
  (``decision_timestamp_utc``); it never carries a guessed business lifetime.
* FRESHNESS lives here and ONLY here: a production-authorized binding is a
  registry record with status ACTIVE whose validity window
  (``effective_from`` .. ``expires_at``, both REQUIRED, both UTC) contains
  now. There is exactly one freshness rule in this module; no caller may
  implement its own expiry check.
* ``expires_at`` is chosen by the human-authorized registration act and
  recorded in the durable record — never invented by code.
* All time comparisons use timezone-aware UTC. Naive timestamps, missing
  window bounds, inverted windows and future-dated records fail closed.

Record statuses: ACTIVE (stored), SUPERSEDED (stored), REVOKED (stored);
EXPIRED is derived from the validity window, never a stored state.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STATUS_ACTIVE = "ACTIVE"
STATUS_SUPERSEDED = "SUPERSEDED"
STATUS_REVOKED = "REVOKED"

_STORED_STATUSES = (STATUS_ACTIVE, STATUS_SUPERSEDED, STATUS_REVOKED)


class ProductionStrategyRegistryError(RuntimeError):
    """Fail-closed registry error (machine-readable reason)."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_utc(value: str, reason: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception as exc:  # noqa: BLE001 - malformed input fails closed
        raise ProductionStrategyRegistryError(reason) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ProductionStrategyRegistryError(reason)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class ProductionStrategyRecord:
    """One durable production authorization of a certified strategy version."""

    # Legacy registry carrier; C02-C05 canonical identity is
    # ``strategy_identity`` and must not be inferred from this field.
    strategy_id: str
    strategy_version: str
    candidate_id: str
    certification_decision_ref: str
    certification_decision_fingerprint: str
    evidence_fingerprint: str
    status: str = STATUS_ACTIVE
    effective_from: str = ""
    expires_at: str = ""
    superseded_by: str = ""
    created_at_utc: str = ""
    updated_at_utc: str = ""
    record_fingerprint: str = field(default="")
    authority_id: str = ""
    strategy_identity: str = ""
    granted_by: str = ""

    def canonical_payload(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.pop("record_fingerprint", None)
        payload.pop("created_at_utc", None)
        payload.pop("updated_at_utc", None)
        return payload

    def compute_fingerprint(self) -> str:
        canonical = json.dumps(
            self.canonical_payload(), sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def authority_identity_payload(self) -> dict[str, Any]:
        return {
            "fingerprint_target": "production_strategy_authority_v1",
            "candidate_id": self.candidate_id,
            "certification_decision_ref": self.certification_decision_ref,
            "certification_decision_fingerprint": self.certification_decision_fingerprint,
            "strategy_identity": self.strategy_identity,
            "strategy_version": self.strategy_version,
            "effective_from": self.effective_from,
            "expires_at": self.expires_at,
            "granted_by": self.granted_by,
        }

    def compute_authority_id(self) -> str:
        canonical = json.dumps(
            self.authority_identity_payload(),
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def evaluate_record_status(
    record: ProductionStrategyRecord,
    now: datetime | None = None,
) -> str:
    """THE canonical freshness/status rule (single authority, UTC, fail-closed).

    Returns one of ACTIVE / EXPIRED / NOT_YET_EFFECTIVE / SUPERSEDED / REVOKED,
    or raises ProductionStrategyRegistryError for malformed records (missing
    window bounds, naive timestamps, inverted window, tampered fingerprint,
    unknown stored status).
    """
    if record.status not in _STORED_STATUSES:
        raise ProductionStrategyRegistryError("REGISTRY_STATUS_UNKNOWN")
    if record.record_fingerprint != record.compute_fingerprint():
        raise ProductionStrategyRegistryError("REGISTRY_RECORD_TAMPERED")
    if record.authority_id and record.authority_id != record.compute_authority_id():
        raise ProductionStrategyRegistryError("REGISTRY_AUTHORITY_ID_TAMPERED")
    if record.status in (STATUS_SUPERSEDED, STATUS_REVOKED):
        return record.status
    if not record.effective_from or not record.expires_at:
        raise ProductionStrategyRegistryError("REGISTRY_WINDOW_MISSING")
    effective = _parse_utc(record.effective_from, "REGISTRY_WINDOW_MALFORMED")
    expires = _parse_utc(record.expires_at, "REGISTRY_WINDOW_MALFORMED")
    if effective > expires:
        raise ProductionStrategyRegistryError("REGISTRY_WINDOW_INVERTED")
    if now is None:
        moment = _utc_now()
    else:
        # Naive 'now' would silently fall back to machine-local time — forbidden.
        if now.tzinfo is None or now.utcoffset() is None:
            raise ProductionStrategyRegistryError("REGISTRY_NOW_NAIVE")
        moment = now.astimezone(timezone.utc)
    if moment < effective:
        return "NOT_YET_EFFECTIVE"
    if moment > expires:
        return "EXPIRED"
    return STATUS_ACTIVE


class ProductionStrategyRegistry:
    """Durable JSON-backed registry (default: config/production/)."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @classmethod
    def default(cls) -> "ProductionStrategyRegistry":
        """Production default: repo-root config (working dir), mirroring DecisionStore."""
        return cls(Path("config") / "production" / "strategy_registry.json")

    @property
    def path(self) -> Path:
        return self._path

    def records(self) -> tuple[ProductionStrategyRecord, ...]:
        if not self._path.is_file():
            # Missing registry = no production authorization (fail closed).
            return ()
        try:
            doc = json.loads(self._path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - corrupt store fails closed
            raise ProductionStrategyRegistryError("REGISTRY_STORE_CORRUPT") from exc
        if not isinstance(doc, dict) or doc.get("kind") != "production_strategy_registry":
            raise ProductionStrategyRegistryError("REGISTRY_STORE_CORRUPT")
        rows = doc.get("records")
        if not isinstance(rows, list):
            raise ProductionStrategyRegistryError("REGISTRY_STORE_CORRUPT")
        out: list[ProductionStrategyRecord] = []
        for row in rows:
            try:
                out.append(ProductionStrategyRecord(**row))
            except Exception as exc:  # noqa: BLE001 - malformed record fails closed
                raise ProductionStrategyRegistryError("REGISTRY_RECORD_MALFORMED") from exc
        return tuple(out)

    def upsert(self, record: ProductionStrategyRecord) -> ProductionStrategyRecord:
        """Persist a record append-only; lifecycle transitions append a new row."""
        if record.status not in _STORED_STATUSES:
            raise ProductionStrategyRegistryError("REGISTRY_STATUS_UNKNOWN")
        now_iso = _utc_now().isoformat()
        stamped = record
        if not record.created_at_utc:
            stamped = replace(stamped, created_at_utc=now_iso)
        stamped = replace(stamped, updated_at_utc=now_iso)
        if not stamped.authority_id:
            stamped = replace(stamped, authority_id=stamped.compute_authority_id())
        stamped = replace(stamped, record_fingerprint=stamped.compute_fingerprint())
        # Re-verify integrity of the stored form before persisting.
        evaluate_record_status(stamped, _utc_now())
        existing = list(self.records())
        identity = stamped.authority_id or (
            stamped.strategy_id,
            stamped.strategy_version,
            stamped.candidate_id,
            stamped.certification_decision_ref,
        )
        matching = [
            row for row in existing if (row.authority_id or (
                row.strategy_id,
                row.strategy_version,
                row.candidate_id,
                row.certification_decision_ref,
            )) == identity
        ]
        if matching:
            latest = matching[-1]
            if latest.canonical_payload() == stamped.canonical_payload():
                return latest
            if (
                latest.candidate_id == stamped.candidate_id
                and latest.strategy_id == stamped.strategy_id
                and latest.strategy_version == stamped.strategy_version
                and latest.certification_decision_ref == stamped.certification_decision_ref
                and latest.status == STATUS_ACTIVE
                and stamped.status in (STATUS_SUPERSEDED, STATUS_REVOKED)
            ):
                pass
            else:
                raise ProductionStrategyRegistryError("REGISTRY_ID_COLLISION")
        out = [asdict(row) for row in existing]
        out.append(asdict(stamped))
        self._write(out)
        return stamped

    def find_active(
        self,
        *,
        strategy_id: str,
        strategy_version: str,
        candidate_id: str,
        certification_decision_ref: str,
        certification_decision_fingerprint: str,
        evidence_fingerprint: str,
        strategy_identity: str | None = None,
        now: datetime | None = None,
    ) -> ProductionStrategyRecord | None:
        """Resolve exactly one ACTIVE exact binding; ambiguity fails closed.

        Multiple lifecycle rows for one authority ID are a single grant whose
        latest row is authoritative. Distinct active grants matching the same
        requested binding are ambiguous and are never selected by registry order.
        """
        latest_by_authority: dict[Any, ProductionStrategyRecord] = {}
        for record in self.records():
            identity: Any = record.authority_id or (
                record.strategy_id,
                record.strategy_version,
                record.candidate_id,
                record.certification_decision_ref,
            )
            latest_by_authority[identity] = record

        matches: list[ProductionStrategyRecord] = []
        for record in latest_by_authority.values():
            if (
                record.strategy_id != strategy_id
                or record.candidate_id != candidate_id
                or record.strategy_version != strategy_version
                or record.certification_decision_ref != certification_decision_ref
                or record.certification_decision_fingerprint
                != certification_decision_fingerprint
                or record.evidence_fingerprint != evidence_fingerprint
                or (
                    strategy_identity is not None
                    and record.strategy_identity != strategy_identity
                )
            ):
                continue
            if not record.authority_id:
                raise ProductionStrategyRegistryError("REGISTRY_AUTHORITY_ID_MISSING")
            if evaluate_record_status(record, now) == STATUS_ACTIVE:
                matches.append(record)

        if len(matches) > 1:
            raise ProductionStrategyRegistryError(
                "REGISTRY_ACTIVE_AUTHORITY_AMBIGUOUS"
            )
        return matches[0] if matches else None

    def find_by_authority_id(
        self,
        authority_id: str,
        *,
        now: datetime | None = None,
        require_active: bool = True,
    ) -> ProductionStrategyRecord:
        if not authority_id:
            raise ProductionStrategyRegistryError("AUTHORITY_REF_MISSING")
        matches = [row for row in self.records() if row.authority_id == authority_id]
        if not matches:
            raise ProductionStrategyRegistryError("AUTHORITY_NOT_FOUND")
        # Lifecycle transitions append a new row for the same authority id;
        # the latest row is the authoritative projection.
        record = matches[-1]
        if require_active and evaluate_record_status(record, now) != STATUS_ACTIVE:
            raise ProductionStrategyRegistryError("AUTHORITY_NOT_ACTIVE")
        return record

    def _write(self, rows: list[dict[str, Any]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        doc = {
            "kind": "production_strategy_registry",
            "version": 1,
            "records": rows,
        }
        self._path.write_text(
            json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
