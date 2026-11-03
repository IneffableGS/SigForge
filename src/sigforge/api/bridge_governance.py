"""Governance status bridge for the React frontend (master contract).

``GET /api/governance/status`` keeps the real kill-switch fields
(``kill_switch_active`` / ``kill_switch`` / ``source``) and fills master's
``authorizations[]`` / ``attempt_ledger[]`` from the real append-only stores:

* Production execution authorizations: ``ProductionExecutionAuthorizationStore.records()``,
  projected to the LATEST record per ``authorization_id`` (a revocation is an
  append-only superseding row; history stays in the store).
* Attempts: ``ProductionExecutionAttemptLedger.records()``, projected to the
  latest state row per ``attempt_id``.

Both are resolved through the same composition as the authorization issue/revoke routes
(``sf`` attributes when wired, else the cold-start provenance assembly under
``<data_dir>/canonical``). Records carry both the bridge field names and the
master aliases the UI reads (``maximum_notional_usdt``, ``valid_until_utc``,
``is_revoked``, ...). Fields the authorization contract does not define (``maximum_position_pct``) are
``null``. Read-only: nothing here writes, revokes or evaluates eligibility.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["frontend-bridge-governance"])


def _governance_stores(request: Request) -> tuple[Any, Any]:
    """(authorization_store, attempt_ledger) from the runtime or the assembly."""
    sf = request.app.state.sf
    store = getattr(sf, "production_authorization_store", None)
    ledger = getattr(sf, "production_attempt_ledger", None)
    if store is not None and ledger is not None:
        return store, ledger
    data_dir = getattr(sf, "data_dir", None)
    if data_dir is None:
        raise RuntimeError("GOVERNANCE_DATA_DIR_MISSING: server runtime has no data_dir")
    from sigforge.application.production_provenance_assembly import (
        build_production_provenance_assembly,
    )

    assembly = build_production_provenance_assembly(data_dir=str(data_dir))
    return store or assembly.authorization_store, ledger or assembly.attempt_ledger


def _latest_by(rows: Any, key: str) -> list[Any]:
    """Latest row per identity, in first-seen order (append-only projection)."""
    latest: dict[str, Any] = {}
    for row in rows:
        latest[str(getattr(row, key))] = row
    return list(latest.values())


def _float_or_none(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def authorization_view(record: Any, *, history: int, consumed: int | None, now: datetime) -> dict[str, Any]:
    """Authorization record (bridge names) + master aliases + derived lifecycle state."""
    from sigforge.contracts.production_execution_authorization import (
        STATUS_REVOKED,
        evaluate_authorization_state,
    )

    doc = record.model_dump(mode="json")
    try:
        state: str | None = evaluate_authorization_state(record, now=now)
    except Exception as exc:  # noqa: BLE001 - a tampered record is reported, never trusted
        state = f"INVALID:{exc}"
    risk = doc.get("risk_scope") or {}
    doc.update(
        {
            "state": state,
            "is_revoked": record.status == STATUS_REVOKED,
            "account_scope_id": doc.get("account_scope"),
            "maximum_notional_usdt": _float_or_none(doc.get("maximum_notional")),
            "maximum_capital_usdt": _float_or_none(doc.get("maximum_capital")),
            "maximum_leverage": risk.get("maximum_leverage"),
            "maximum_position_pct": None,
            "valid_from_utc": doc.get("valid_from"),
            "valid_until_utc": doc.get("valid_until"),
            "attempts_consumed": consumed,
            "record_count": history,
        }
    )
    return doc


def attempt_view(record: Any) -> dict[str, Any]:
    row = dict(record.__dict__)
    row["status"] = record.state
    row["timestamp_utc"] = record.recorded_at_utc
    return row


@router.get("/governance/status")
async def bridge_governance_status(request: Request) -> dict[str, Any]:
    """Kill switch (SafetyStateMachine) + real production authorizations and attempt ledger.

    An unreadable kill-switch state is ``None`` (UNKNOWN), never a fail-open
    ``False``; unreadable stores give empty lists plus ``*_error``.
    """
    from sigforge.api.frontend_bridge import _kill_switch

    try:
        kill_switch: dict[str, Any] | None = _kill_switch(request).status()
        active: bool | None = bool(kill_switch["kill_switch"])
        source = "safety-state-machine"
    except Exception as exc:  # noqa: BLE001
        logger.warning("bridge governance status error: %s", exc)
        kill_switch, active, source = None, None, "frontend-bridge:error"

    authorizations: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    payload: dict[str, Any] = {}
    try:
        store, ledger = _governance_stores(request)
    except Exception as exc:  # noqa: BLE001
        store = ledger = None
        payload["authorizations_error"] = payload["attempt_ledger_error"] = str(exc)
    now = datetime.now(timezone.utc)
    if store is not None:
        try:
            rows = store.records()
            counts: dict[str, int] = {}
            for row in rows:
                counts[row.authorization_id] = counts.get(row.authorization_id, 0) + 1
            for record in _latest_by(rows, "authorization_id"):
                try:
                    consumed = ledger.consumed_count(record.authorization_id) if ledger is not None else None
                except Exception:  # noqa: BLE001 - unknown consumption stays null
                    consumed = None
                authorizations.append(
                    authorization_view(
                        record, history=counts[record.authorization_id], consumed=consumed, now=now
                    )
                )
        except Exception as exc:  # noqa: BLE001 - corrupt store fails closed (no records)
            authorizations = []
            payload["authorizations_error"] = f"{type(exc).__name__}: {exc}"
    if ledger is not None:
        try:
            attempts = [attempt_view(r) for r in _latest_by(ledger.records(), "attempt_id")]
        except Exception as exc:  # noqa: BLE001
            attempts = []
            payload["attempt_ledger_error"] = f"{type(exc).__name__}: {exc}"

    eligibility_status = {
        "real_trading_eligible": False,
        "fail_closed": True,
        "note": "status view only; eligibility is evaluated per intent by POST /api/governance/production-execution-eligibility/evaluate",
    }
    return {
        "kill_switch_active": active,
        "kill_switch": kill_switch,
        "authorizations": authorizations,
        "attempt_ledger": attempts,
        "active_authorizations_count": sum(1 for a in authorizations if a.get("state") == "VALID"),
        "production_eligibility_status": eligibility_status,
        # master contract alias of production_eligibility_status (kept until origin/master switches)
        "d8_status": eligibility_status,
        "source": source,
        "authorizations_source": "production-execution-authorization-store",
        "attempt_ledger_source": "production-execution-attempt-ledger",
        **payload,
    }
