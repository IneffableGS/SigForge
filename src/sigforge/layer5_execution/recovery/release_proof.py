"""Release Evidence Proof — R2-A (approved safety revision plan §3).

Produces a mechanically verifiable ``ReleaseProof`` by REUSING the existing
execution-truth / reconciliation state and the existing local fact tables plus
read-only venue queries. It does NOT re-implement recovery logic.

Verification is strict: any UNKNOWN / timeout / API unavailable / missing
evidence / truth or reconciliation mismatch / local or venue order or fill
presence denies the release. "No order found" is never treated as "proven no
order" unless the venue query succeeded and returned an empty result.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROOF_MAX_AGE_SEC = 300  # expires_at - generated_at must be <= 5 minutes
PROOF_CLOCK_SKEW_SEC = 60  # generated_at must not be in the future beyond this
VERDICT_VERIFIED = "VERIFIED_NO_FILL_NO_ORDER"
VERDICT_UNKNOWN = "UNKNOWN"

_REQUIRED_EVIDENCE = (
    "truth_verified",
    "reconciliation_pass",
    "opens_blocked",
    "local_order_absent",
    "local_fill_absent",
    "venue_order_absent",
    "venue_position_verified",
)


class ReleaseProofError(Exception):
    """ReleaseProof failed mechanical verification."""


@dataclass
class ReleaseProof:
    verdict: str
    auth_id: str
    symbol: str
    generated_at: str
    expires_at: str
    correlation_id: str | None = None
    evidence: dict = field(default_factory=dict)
    error: str | None = None

    @classmethod
    def from_dict(cls, data: dict) -> "ReleaseProof":
        return cls(
            verdict=str(data.get("verdict", "")),
            auth_id=str(data.get("auth_id", "")),
            symbol=str(data.get("symbol", "")),
            generated_at=str(data.get("generated_at", "")),
            expires_at=str(data.get("expires_at", "")),
            correlation_id=data.get("correlation_id"),
            evidence=dict(data.get("evidence") or {}),
            error=data.get("error"),
        )

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "auth_id": self.auth_id,
            "symbol": self.symbol,
            "generated_at": self.generated_at,
            "expires_at": self.expires_at,
            "correlation_id": self.correlation_id,
            "evidence": self.evidence,
            "error": self.error,
        }


def _parse_iso(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError, TypeError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def verify_release_proof(
    proof,
    *,
    auth_id: str,
    symbol: str,
    correlation_id: str | None = None,
    now: datetime | None = None,
) -> None:
    """Mechanical verification. Raises ``ReleaseProofError`` on any failure."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if isinstance(proof, dict):
        proof = ReleaseProof.from_dict(proof)
    if not isinstance(proof, ReleaseProof):
        raise ReleaseProofError("proof must be a dict or ReleaseProof")
    if proof.verdict != VERDICT_VERIFIED:
        raise ReleaseProofError(f"verdict {proof.verdict!r} != {VERDICT_VERIFIED!r}")
    if proof.auth_id != auth_id:
        raise ReleaseProofError("auth_id mismatch")
    if proof.symbol != symbol:
        raise ReleaseProofError("symbol mismatch")
    if correlation_id is not None and proof.correlation_id != correlation_id:
        raise ReleaseProofError("correlation_id mismatch")
    generated = _parse_iso(proof.generated_at)
    expires = _parse_iso(proof.expires_at)
    if generated is None or expires is None:
        raise ReleaseProofError("invalid generated_at/expires_at")
    if generated > now + timedelta(seconds=PROOF_CLOCK_SKEW_SEC):
        raise ReleaseProofError("proof generated_at is in the future")
    if expires <= now:
        raise ReleaseProofError("proof expired")
    age = (expires - generated).total_seconds()
    if age > PROOF_MAX_AGE_SEC:
        raise ReleaseProofError(f"proof freshness {age:.0f}s > {PROOF_MAX_AGE_SEC}s")
    evidence = proof.evidence or {}
    for name in _REQUIRED_EVIDENCE:
        if name not in evidence:
            raise ReleaseProofError(f"evidence missing: {name}")
    if not evidence["truth_verified"]:
        raise ReleaseProofError("truth not verified")
    if not evidence["reconciliation_pass"]:
        raise ReleaseProofError("reconciliation not pass")
    if evidence["opens_blocked"]:
        raise ReleaseProofError("opens blocked")
    if not evidence["local_order_absent"]:
        raise ReleaseProofError("local order exists")
    if not evidence["local_fill_absent"]:
        raise ReleaseProofError("local fill exists")
    if not evidence["venue_order_absent"]:
        raise ReleaseProofError("venue order exists")
    if not evidence["venue_position_verified"]:
        raise ReleaseProofError("venue position not verified")


class ReleaseProofService:
    """Read-only producer of ReleaseProof objects.

    Reuses: persisted ``execution_truth_state`` (truth_verified /
    reconciliation_pass / opens_blocked / sev1_count / recover_count /
    symbols_synced), local ``oms_orders`` / ``execution_fills`` tables, and the
    existing exchange adapter read-only queries (fetch_open_orders,
    fetch_position_size). No recovery logic is duplicated here.
    """

    def __init__(
        self,
        repository,
        exchange,
        *,
        clock=None,
        ttl_sec: int = PROOF_MAX_AGE_SEC,
        audit_dir=None,
    ) -> None:
        self.repo = repository
        self.db_path = Path(repository.db_path)
        self.exchange = exchange
        self._clock = clock
        self.ttl_sec = int(ttl_sec)
        self.audit_dir = Path(audit_dir) if audit_dir else None

    def _now(self) -> datetime:
        return self._clock() if self._clock is not None else datetime.now(timezone.utc)

    def _audit(self, event: str, **payload) -> None:
        if self.audit_dir is None:
            return
        from sigforge.audit.logger import AuditLogger

        AuditLogger(self.audit_dir)._write(event, payload)

    def _truth_state(self) -> dict | None:
        raw = self.repo.get_state("execution_truth_state", "")
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        return data if isinstance(data, dict) else None

    def _local_absence(self, symbol: str) -> tuple[bool, bool, str | None]:
        try:
            conn = sqlite3.connect(self.db_path)
            try:
                orders = conn.execute(
                    "SELECT COUNT(*) FROM oms_orders WHERE symbol = ?", (symbol,)
                ).fetchone()[0]
                fills = conn.execute(
                    "SELECT COUNT(*) FROM execution_fills WHERE symbol = ?", (symbol,)
                ).fetchone()[0]
            finally:
                conn.close()
            return orders == 0, fills == 0, None
        except Exception as exc:  # noqa: BLE001 — UNKNOWN must fail closed
            return False, False, f"local tables unavailable: {exc}"

    def build(
        self, auth_id: str, symbol: str, *, correlation_id: str | None = None
    ) -> dict:
        """Build a ReleaseProof (VERIFIED_NO_FILL_NO_ORDER or UNKNOWN)."""
        now = self._now()
        evidence: dict = {}
        problems: list[str] = []

        truth = self._truth_state()
        truth_verified = bool(truth and truth.get("truth_verified") is True)
        reconciliation_pass = bool(truth and truth.get("reconciliation_pass") is True)
        opens_blocked = bool(truth and truth.get("opens_blocked"))
        sev_ok = bool(
            truth
            and truth.get("sev1_count", 1) == 0
            and truth.get("recover_count", 1) == 0
        )
        symbols_ok = bool(truth and symbol in (truth.get("symbols_synced") or []))
        if not truth:
            problems.append("no execution truth state")
        if not truth_verified:
            problems.append("truth not verified")
        if not reconciliation_pass:
            problems.append("reconciliation not pass")
        if opens_blocked:
            problems.append("opens blocked")
        if not sev_ok:
            problems.append("recovery sev1/recover count nonzero")
        if not symbols_ok:
            problems.append("symbol not in synced set")
        evidence["truth_verified"] = truth_verified
        evidence["reconciliation_pass"] = reconciliation_pass
        evidence["opens_blocked"] = opens_blocked

        local_order_absent, local_fill_absent, local_err = self._local_absence(symbol)
        evidence["local_order_absent"] = local_order_absent
        evidence["local_fill_absent"] = local_fill_absent
        if local_err:
            problems.append(local_err)

        venue_order_absent = False
        venue_position_verified = False
        try:
            orders = self.exchange.fetch_open_orders(symbol)
            venue_order_absent = not bool(orders)
            if orders:
                problems.append("venue open orders exist")
        except Exception as exc:  # noqa: BLE001 — UNKNOWN must fail closed
            problems.append(f"venue open orders unavailable: {exc}")
        try:
            position = self.exchange.fetch_position_size(symbol)
            venue_position_verified = position == 0
            if position != 0:
                problems.append("venue position nonzero")
        except Exception as exc:  # noqa: BLE001 — UNKNOWN must fail closed
            problems.append(f"venue position unavailable: {exc}")
        evidence["venue_order_absent"] = venue_order_absent
        evidence["venue_position_verified"] = venue_position_verified

        verified = (
            truth_verified
            and reconciliation_pass
            and not opens_blocked
            and sev_ok
            and symbols_ok
            and local_order_absent
            and local_fill_absent
            and venue_order_absent
            and venue_position_verified
            and not problems
        )
        proof = ReleaseProof(
            verdict=VERDICT_VERIFIED if verified else VERDICT_UNKNOWN,
            auth_id=auth_id,
            symbol=symbol,
            correlation_id=correlation_id,
            generated_at=now.isoformat(),
            expires_at=(now + timedelta(seconds=self.ttl_sec)).isoformat(),
            evidence=evidence,
            error="; ".join(problems) if problems else None,
        )
        self._audit(
            "release_proof_generated",
            auth_id=auth_id,
            symbol=symbol,
            correlation_id=correlation_id,
            verdict=proof.verdict,
            generated_at=proof.generated_at,
            expires_at=proof.expires_at,
            error=proof.error,
        )
        return proof.to_dict()
