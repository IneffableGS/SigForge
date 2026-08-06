"""First-Live Bootstrap Exception — frozen-spec implementation (Option B).

Single-use, explicitly human-authorized, expiring admission token that relaxes
ONLY the ops-gate Phase-2 soft-block for the first live order. It never touches
kill switch / safety state / truth / recovery / ExecutionQuote / RiskGuard /
capital / venue / HITL / OMS / adapter semantics.

State machine (frozen):
    requested -> authorized -> in_flight -> consumed (permanent tombstone)
    authorized | in_flight -> expired | invalidated (terminal)
    in_flight -> authorized only via explicit human release after proof of no fill.

Claim is an atomic SQLite CAS (BEGIN IMMEDIATE): at most one concurrent claim
succeeds. Consumption happens only on a real OMS fill (including partial fills).
"""

from __future__ import annotations

import getpass
import json
import os
import secrets
import sqlite3
import string
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.audit.logger import AuditLogger
from sigforge.contracts.intent import TradeIntent

STATE_KEY = "first_live_bootstrap"
REQUEST_TTL_SEC = 600  # request itself expires after 10 minutes
DEFAULT_TTL_MIN = 1440
MAX_TTL_MIN = 10080

_NONCE_ALPHABET = string.ascii_lowercase + string.digits


class BootstrapDenied(Exception):
    """Bootstrap authorization is not valid for the requested action."""


class BootstrapConflict(Exception):
    """Illegal state transition (e.g. reuse of a consumed authorization)."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def resolve_operator(explicit: str = "") -> str:
    """Operator identity: --operator > SIGFORGE_OPERATOR > OS user. Never hardcoded."""
    candidate = (
        explicit
        or os.environ.get("SIGFORGE_OPERATOR", "")
        or getpass.getuser()
        or ""
    )
    identity = str(candidate).strip()
    if not identity:
        raise ValueError(
            "operator identity required (--operator, SIGFORGE_OPERATOR, or OS user)"
        )
    return identity


class FirstLiveBootstrap:
    """Durable single-record lifecycle backed by the isolated app-state store.

    ``repository`` must be a ``sigforge.persistence.repository.Repository`` whose
    ``db_path`` is inside the isolated data dir (e.g. data/small_live). Claim uses
    an internal SQLite transaction on the same file for atomic single-flight.
    """

    REQUEST_TTL_SEC = REQUEST_TTL_SEC
    DEFAULT_TTL_MIN = DEFAULT_TTL_MIN
    MAX_TTL_MIN = MAX_TTL_MIN
    STATE_KEY = STATE_KEY

    def __init__(
        self,
        repository,
        *,
        audit_dir=None,
        operator: str = "",
        clock=None,
    ) -> None:
        self.repo = repository
        self.db_path = Path(repository.db_path)
        self.audit_dir = Path(audit_dir) if audit_dir else None
        self._explicit_operator = (operator or "").strip()
        self._clock = clock

    # ------------------------------------------------------------------ utils

    def _now(self) -> datetime:
        return self._clock() if self._clock is not None else _utcnow()

    def _operator(self) -> str:
        return resolve_operator(self._explicit_operator)

    def _audit(self, event: str, **payload) -> None:
        if self.audit_dir is None:
            return
        AuditLogger(self.audit_dir)._write(event, payload)

    def _load(self) -> dict | None:
        raw = self.repo.get_state(STATE_KEY, "")
        if not raw:
            return None
        try:
            record = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        return record if isinstance(record, dict) else None

    def _save(self, record: dict) -> None:
        self.repo.set_state(STATE_KEY, json.dumps(record, ensure_ascii=False))

    def _cas(self, *, expected, apply):
        """Atomic compare-and-swap inside BEGIN IMMEDIATE.

        ``apply(conn, record)`` must return a dict of updates (or None to keep the
        record unchanged). Raises BootstrapConflict on status mismatch and
        BootstrapDenied for domain-level denials raised by ``apply``.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT value FROM app_state WHERE key = ?", (STATE_KEY,)
            ).fetchone()
            record = json.loads(row[0]) if row else None
            if record is None or record.get("status") not in expected:
                current = record.get("status") if record else "none"
                raise BootstrapConflict(
                    f"bootstrap state {current} not in {sorted(expected)}"
                )
            updates = apply(conn, record)
            if updates:
                record.update(updates)
                self._save_cas(conn, record)
            conn.execute("COMMIT")
            return record
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            conn.close()

    def _save_cas(self, conn: sqlite3.Connection, record: dict) -> None:
        conn.execute(
            "INSERT OR REPLACE INTO app_state (key, value) VALUES (?, ?)",
            (STATE_KEY, json.dumps(record, ensure_ascii=False)),
        )

    def _safety_ok(self, conn: sqlite3.Connection) -> bool:
        row = conn.execute(
            "SELECT value FROM app_state WHERE key = 'safety_state'"
        ).fetchone()
        if not row:
            return False
        try:
            snap = json.loads(row[0])
        except (json.JSONDecodeError, TypeError):
            return False
        return (
            str(snap.get("state", "")).lower() == "normal"
            and not bool(snap.get("kill_switch", False))
        )

    def _truth_ok(self, conn: sqlite3.Connection) -> bool:
        row = conn.execute(
            "SELECT value FROM app_state WHERE key = 'execution_truth_state'"
        ).fetchone()
        if not row:
            return False
        try:
            snap = json.loads(row[0])
        except (json.JSONDecodeError, TypeError):
            return False
        return (
            snap.get("truth_verified") is True
            and snap.get("opens_blocked") is False
            and snap.get("reconciliation_pass") is True
        )

    def _conditions_ok(self, conn: sqlite3.Connection, symbol: str, record: dict) -> None:
        if record.get("symbol") != symbol:
            raise BootstrapDenied(
                f"bootstrap symbol {record.get('symbol')!r} != {symbol!r}"
            )
        if record.get("expires_at"):
            try:
                expires = datetime.fromisoformat(record["expires_at"])
            except ValueError:
                raise BootstrapDenied("bootstrap expires_at invalid")
            if self._now() > expires:
                raise BootstrapDenied("bootstrap authorization expired")
        if not self._safety_ok(conn):
            raise BootstrapDenied("safety state not NORMAL (kill switch active)")
        if not self._truth_ok(conn):
            raise BootstrapDenied("execution truth not verified / recovery mismatch")

    # --------------------------------------------------------------- lifecycle

    def request(self, symbol: str, *, ttl_min: int = DEFAULT_TTL_MIN, reason: str = "") -> dict:
        """Create a `requested` authorization with a single-use nonce."""
        if int(ttl_min) < 1 or int(ttl_min) > MAX_TTL_MIN:
            raise ValueError(f"ttl_min must be in [1, {MAX_TTL_MIN}]")
        now = self._now()
        self.expire()
        existing = self._load()
        if existing is not None:
            status = existing.get("status")
            if existing.get("permanent"):
                raise BootstrapConflict(
                    "bootstrap permanently invalidated (e.g. late fill); "
                    "no new authorization allowed"
                )
            if status == "consumed":
                raise BootstrapConflict("bootstrap consumed tombstone is permanent")
            if status in {"authorized", "in_flight"}:
                raise BootstrapConflict(f"bootstrap already {status}")
            if status == "requested":
                try:
                    req_expires = datetime.fromisoformat(existing["request_expires_at"])
                except (KeyError, ValueError):
                    req_expires = now
                if now <= req_expires:
                    raise BootstrapConflict("bootstrap request already pending")

        record = {
            "auth_id": f"bt-auth-{uuid.uuid4().hex[:10]}",
            "symbol": symbol,
            "status": "requested",
            "requested_at": _iso(now),
            "request_expires_at": _iso(now + timedelta(seconds=REQUEST_TTL_SEC)),
            "request_ttl_sec": REQUEST_TTL_SEC,
            "ttl_min": int(ttl_min),
            "nonce": "".join(secrets.choice(_NONCE_ALPHABET) for _ in range(6)),
            "reason": reason,
        }
        self._save(record)
        self._audit(
            "bootstrap_request",
            auth_id=record["auth_id"],
            symbol=symbol,
            requested_at=record["requested_at"],
            request_expires_at=record["request_expires_at"],
            ttl_min=record["ttl_min"],
            reason=reason,
            state_transition="none->requested",
        )
        return record

    def authorize(self, auth_id: str, nonce: str, *, operator: str = "", reason: str = "") -> dict:
        """CAS requested -> authorized. Nonce is single-use and cleared on success."""
        identity = self._operator() if not operator.strip() else resolve_operator(operator)
        now = self._now()

        def _apply(conn, record):
            if record.get("auth_id") != auth_id:
                raise BootstrapDenied(f"unknown auth_id {auth_id!r}")
            if record.get("nonce") != nonce:
                raise BootstrapDenied("nonce mismatch")
            try:
                req_expires = datetime.fromisoformat(record["request_expires_at"])
            except (KeyError, ValueError):
                raise BootstrapDenied("request_expires_at invalid")
            if now > req_expires:
                raise BootstrapDenied("bootstrap request expired")
            authorized_at = now
            return {
                "status": "authorized",
                "authorized_at": _iso(authorized_at),
                "authorized_by": identity,
                "expires_at": _iso(
                    authorized_at + timedelta(minutes=int(record.get("ttl_min", DEFAULT_TTL_MIN)))
                ),
                "nonce": None,
                "authorize_reason": reason,
            }

        try:
            record = self._cas(expected=("requested",), apply=_apply)
        except BootstrapConflict as exc:
            # Authorize is only valid from `requested`; any other state is a denial.
            raise BootstrapDenied(str(exc)) from exc
        self._audit(
            "bootstrap_authorize",
            auth_id=record["auth_id"],
            symbol=record["symbol"],
            requested_at=record["requested_at"],
            authorized_at=record["authorized_at"],
            authorized_by=record["authorized_by"],
            expires_at=record["expires_at"],
            reason=reason,
            state_transition="requested->authorized",
        )
        return record

    def claim(self, symbol: str, *, correlation_id: str | None = None) -> dict | None:
        """Atomic single-flight claim: authorized -> in_flight.

        At most one concurrent claim succeeds. Returns the record on success,
        None on any denial/conflict (no approval/order is ever created).
        """
        self.expire()
        now = self._now()

        def _apply(conn, record):
            self._conditions_ok(conn, symbol, record)
            return {
                "status": "in_flight",
                "reservation_token": uuid.uuid4().hex,
                "correlation_id": correlation_id,
                "claimed_at": _iso(now),
                "claimed_by": self._operator(),
            }

        try:
            record = self._cas(expected=("authorized",), apply=_apply)
        except (BootstrapConflict, BootstrapDenied) as exc:
            self._audit(
                "bootstrap_claim_denied",
                auth_id=(self._load() or {}).get("auth_id"),
                symbol=symbol,
                reason=str(exc),
            )
            return None
        self._audit(
            "bootstrap_claim",
            auth_id=record["auth_id"],
            symbol=record["symbol"],
            reservation_token=record["reservation_token"],
            correlation_id=record["correlation_id"],
            claimed_at=record["claimed_at"],
            claimed_by=record["claimed_by"],
            state_transition="authorized->in_flight",
        )
        return record

    def release(
        self,
        auth_id: str,
        proof,
        *,
        operator: str = "",
        reason: str = "",
    ) -> dict:
        """Explicit human release: in_flight -> authorized, gated by a
        mechanically verifiable ReleaseProof (I13). ``reason`` is audit-only and
        never authorizes the transition.

        Any missing/invalid/expired/UNKNOWN proof keeps the authorization
        in_flight (fail-closed).
        """
        identity = self._operator() if not operator.strip() else resolve_operator(operator)
        self.expire()
        now = self._now()

        def _apply(conn, record):
            if record.get("auth_id") != auth_id:
                raise BootstrapDenied(f"unknown auth_id {auth_id!r}")
            from sigforge.layer5_execution.recovery.release_proof import (
                ReleaseProofError,
                verify_release_proof,
            )

            try:
                verify_release_proof(
                    proof,
                    auth_id=auth_id,
                    symbol=record.get("symbol", ""),
                    correlation_id=record.get("correlation_id"),
                    now=now,
                )
            except ReleaseProofError as exc:
                raise BootstrapDenied(f"release proof invalid: {exc}") from exc
            return {
                "status": "authorized",
                "released_at": _iso(now),
                "released_by": identity,
                "release_reason": reason,
            }

        record = self._cas(expected=("in_flight",), apply=_apply)
        self._audit(
            "bootstrap_release",
            auth_id=record["auth_id"],
            symbol=record["symbol"],
            released_at=record["released_at"],
            released_by=record["released_by"],
            reason=reason,
            state_transition="in_flight->authorized",
        )
        return record

    def consume(self, auth_id: str, *, fill_id: str, order_id: str | None = None) -> dict:
        """in_flight -> consumed. Only a real OMS fill (incl. partial) may call this."""
        if not fill_id:
            raise ValueError("consume requires a non-empty fill_id")
        existing = self._load()
        if existing is not None and existing.get("status") == "consumed":
            # idempotent: a consumed tombstone cannot be re-consumed or changed
            if existing.get("auth_id") != auth_id:
                raise BootstrapConflict("consumed tombstone belongs to another auth")
            return existing
        now = self._now()

        def _apply(conn, record):
            if record.get("auth_id") != auth_id:
                raise BootstrapDenied(f"unknown auth_id {auth_id!r}")
            return {
                "status": "consumed",
                "consumed_at": _iso(now),
                "fill_id": fill_id,
                "order_id": order_id,
            }

        record = self._cas(expected=("in_flight",), apply=_apply)
        self._audit(
            "bootstrap_consume",
            auth_id=record["auth_id"],
            symbol=record["symbol"],
            order_id=order_id,
            fill_id=fill_id,
            consumed_at=record["consumed_at"],
            state_transition="in_flight->consumed",
        )
        return record

    def record_order(
        self,
        auth_id: str,
        *,
        order_id: str | None = None,
        client_order_id: str | None = None,
        internal_order_id: str | None = None,
    ) -> dict:
        """Record the executed order's linkage for recovery-time auth resolution.

        Idempotent (fields are only set when non-empty); meaningful while the
        authorization is in_flight (pre-fill). Without this linkage, a recovery
        fill cannot be mapped to the auth and stays fail-closed (unresolved).
        """
        now = self._now()

        def _apply(conn, record):
            if record.get("auth_id") != auth_id:
                raise BootstrapDenied(f"unknown auth_id {auth_id!r}")
            return {
                "order_id": order_id or record.get("order_id"),
                "client_order_id": client_order_id or record.get("client_order_id"),
                "internal_order_id": internal_order_id or record.get("internal_order_id"),
                "order_linked_at": _iso(now),
            }

        record = self._cas(expected=("in_flight",), apply=_apply)
        self._audit(
            "bootstrap_order_linked",
            auth_id=auth_id,
            order_id=record.get("order_id"),
            client_order_id=record.get("client_order_id"),
            internal_order_id=record.get("internal_order_id"),
        )
        return record

    def invalidate(
        self,
        auth_id: str,
        *,
        operator: str = "",
        reason: str = "",
        permanent: bool = False,
    ) -> dict:
        """Invalidation: authorized|in_flight -> invalidated (terminal).

        ``permanent=True`` additionally blocks any future bootstrap request
        (used by the late-fill safety hardening: a released bootstrap that
        later receives a fill must never be re-authorized).
        """
        identity = self._operator() if not operator.strip() else resolve_operator(operator)
        if not reason.strip():
            raise ValueError("invalidate requires a non-empty reason")
        now = self._now()

        def _apply(conn, record):
            if record.get("auth_id") != auth_id:
                raise BootstrapDenied(f"unknown auth_id {auth_id!r}")
            return {
                "status": "invalidated",
                "invalidated_at": _iso(now),
                "invalidated_by": identity,
                "invalidate_reason": reason,
                "permanent": permanent,
            }

        record = self._cas(expected=("authorized", "in_flight"), apply=_apply)
        self._audit(
            "bootstrap_invalidate",
            auth_id=record["auth_id"],
            symbol=record["symbol"],
            invalidated_at=record["invalidated_at"],
            invalidated_by=record["invalidated_by"],
            reason=reason,
            state_transition="->invalidated",
        )
        return record

    def expire(self) -> list[str]:
        """Lazily sweep authorized/in_flight records past expires_at -> expired."""
        record = self._load()
        if record is None or record.get("status") not in {"authorized", "in_flight"}:
            return []
        expires_at = record.get("expires_at")
        if not expires_at:
            return []
        try:
            expires = datetime.fromisoformat(expires_at)
        except ValueError:
            return []
        if self._now() <= expires:
            return []

        def _apply(conn, rec):
            return {
                "status": "expired",
                "expired_at": _iso(self._now()),
            }

        try:
            self._cas(expected=("authorized", "in_flight"), apply=_apply)
        except (BootstrapConflict, BootstrapDenied):
            return []
        self._audit(
            "bootstrap_expire",
            auth_id=record.get("auth_id"),
            symbol=record.get("symbol"),
            expired_at=_iso(self._now()),
            state_transition=f"{record.get('status')}->expired",
        )
        return [record.get("auth_id")]

    def status(self) -> dict | None:
        self.expire()
        return self._load()

    def allows_open(self, symbol: str) -> bool:
        """Pre-claim check used by the trade orchestration only."""
        self.expire()
        record = self._load()
        if record is None or record.get("status") != "authorized":
            return False
        conn = sqlite3.connect(self.db_path)
        try:
            self._conditions_ok(conn, symbol, record)
        except BootstrapDenied:
            return False
        finally:
            conn.close()
        return True

    def validate_for_confirm(self, auth_id: str, *, symbol: str) -> None:
        """Hard check at confirm: bootstrap must still be valid and in_flight."""
        self.expire()
        record = self._load()
        if record is None or record.get("auth_id") != auth_id:
            raise BootstrapDenied(f"unknown auth_id {auth_id!r}")
        if record.get("status") != "in_flight":
            raise BootstrapDenied(
                f"bootstrap status {record.get('status')!r} not in_flight"
            )
        conn = sqlite3.connect(self.db_path)
        try:
            self._conditions_ok(conn, symbol, record)
        finally:
            conn.close()
        self._audit(
            "bootstrap_confirm_validated",
            auth_id=auth_id,
            symbol=symbol,
        )

    def record_approval(self, auth_id: str, *, approval_id: str, symbol: str) -> None:
        """Audit link between the bootstrap authorization and its HITL approval."""
        self._audit(
            "bootstrap_approval",
            auth_id=auth_id,
            symbol=symbol,
            approval_id=approval_id,
        )

    # --------------------------------------------------------------- intent stamp

    @staticmethod
    def stamp_intent(intent: TradeIntent, auth_id: str) -> TradeIntent:
        """Attach the bootstrap authorization id to the intent (no contract change)."""
        source = dict(intent.strategy_source or {})
        source["first_live_bootstrap"] = auth_id
        return intent.model_copy(update={"strategy_source": source})

    @staticmethod
    def auth_id_from_intent(intent: TradeIntent) -> str | None:
        source = intent.strategy_source or {}
        auth_id = source.get("first_live_bootstrap")
        return str(auth_id) if auth_id else None


def reconcile_after_fill(
    repository,
    audit_dir=None,
    *,
    symbol: str,
    fill_id: str,
    order_id: str | None = None,
    client_order_id: str | None = None,
    internal_order_id: str | None = None,
    exchange_order_id: str | None = None,
    auth_id: str | None = None,
    clock=None,
) -> None:
    """Unified bootstrap lifecycle reconciliation after ANY real fill.

    Pipeline path passes ``auth_id`` (intent stamp). Recovery path resolves the
    auth via the recorded order linkage; an unresolvable mapping is audited and
    left fail-closed (no consume / invalidate / authorize / re-claim).

    Transitions: IN_FLIGHT+fill -> CONSUMED; AUTHORIZED+late fill ->
    INVALIDATED(permanent). CONSUMED/INVALIDATED are terminal; repeated calls
    are idempotent. UNKNOWN never mutates state. Integrity errors are audited
    and never silently swallowed.
    """
    if not fill_id:
        return
    svc = FirstLiveBootstrap(repository, audit_dir=audit_dir, clock=clock)
    raw = repository.get_state(STATE_KEY, "")
    if not raw:
        return  # no bootstrap authorization
    try:
        record = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        svc._audit(
            "bootstrap_reconcile_error",
            symbol=symbol,
            fill_id=fill_id,
            error=f"corrupt bootstrap record: {exc}",
        )
        return
    if not isinstance(record, dict):
        svc._audit(
            "bootstrap_reconcile_error",
            symbol=symbol,
            fill_id=fill_id,
            error="bootstrap record is not a dict",
        )
        return
    if record.get("symbol") != symbol:
        svc._audit(
            "bootstrap_reconcile_unresolved",
            symbol=symbol,
            fill_id=fill_id,
            reason=f"symbol mismatch: fill {symbol!r} != record {record.get('symbol')!r}",
        )
        return

    resolved: str | None = None
    unresolved_reason: str | None = None
    if auth_id:
        if record.get("auth_id") == auth_id:
            resolved = auth_id
        else:
            unresolved_reason = (
                f"auth_id mismatch: provided {auth_id!r} != "
                f"record {record.get('auth_id')!r}"
            )
    else:
        rec_iid = record.get("internal_order_id")
        rec_cid = record.get("client_order_id")
        rec_oid = record.get("order_id")
        linked = (
            (rec_iid and internal_order_id and rec_iid == internal_order_id)
            or (rec_cid and client_order_id and rec_cid == client_order_id)
            or (rec_oid and exchange_order_id and rec_oid == exchange_order_id)
        )
        if linked:
            resolved = record.get("auth_id")
        else:
            unresolved_reason = (
                "no order linkage match (recovery auth resolution failed); "
                "refusing any state change"
            )

    if resolved is None:
        svc._audit(
            "bootstrap_reconcile_unresolved",
            symbol=symbol,
            fill_id=fill_id,
            auth_id=auth_id,
            order_id=order_id,
            client_order_id=client_order_id,
            internal_order_id=internal_order_id,
            exchange_order_id=exchange_order_id,
            reason=unresolved_reason,
        )
        return

    status = record.get("status")
    try:
        if status == "in_flight":
            svc.consume(resolved, fill_id=fill_id, order_id=order_id)
        elif status == "authorized":
            svc.invalidate(
                resolved,
                operator="system",
                reason=f"recovered late fill after release (fill_id={fill_id})",
                permanent=True,
            )
        # consumed / invalidated / expired / requested -> idempotent no-op
    except (BootstrapConflict, BootstrapDenied, ValueError):
        # benign CAS race or already-terminal: the state is already correct
        pass
    except Exception as exc:  # noqa: BLE001 — integrity errors must be observable
        svc._audit(
            "bootstrap_reconcile_error",
            symbol=symbol,
            fill_id=fill_id,
            auth_id=resolved,
            error=str(exc),
        )
