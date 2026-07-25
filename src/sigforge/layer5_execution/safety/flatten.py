"""Emergency Flatten — venue-truth reduce-only exit (Phase 2B-4).

Pipeline (frozen):
  Lock → REDUCING → Venue position → Cancel opens → Reduce-only close
  → Reconcile → HALTED

Never uses local OMS cache sizes. Never auto-resumes to NORMAL.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from sigforge.layer5_execution.safety.machine import SafetyStateMachine
from sigforge.layer5_execution.safety.state import IllegalTransitionError, SafetyState
from sigforge.layer5_execution.safety.store import save_safety_snapshot

if TYPE_CHECKING:
    from sigforge.layer5_execution.exchange.base import ExchangeClient
    from sigforge.persistence.repository import Repository

CONFIRM_FLATTEN = "FLATTEN_POSITION"

_FLATTEN_AUDIT_KEY = "flatten_audit"
_AUDIT_CAP = 100

_CONFIRM_OPTIONAL_PREFIXES = ("auto:", "library:", "truth_unrecoverable")


class FlattenConfirmError(ValueError):
    """Manual flatten requires confirm=FLATTEN_POSITION."""


class FlattenInFlightError(RuntimeError):
    """Single-flight: another flatten campaign is active."""


@dataclass
class FlattenResult:
    ok: bool
    campaign_id: str
    result: str  # ok | failed | rejected
    position_before: dict[str, str] = field(default_factory=dict)
    orders_cancelled: list[dict[str, Any]] = field(default_factory=list)
    flatten_orders: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    event: dict[str, Any] = field(default_factory=dict)
    message: str = ""


class EmergencyFlatten:
    """Single-flight emergency flatten campaign engine."""

    def __init__(
        self,
        repository: Repository,
        exchange: ExchangeClient,
        *,
        symbols: tuple[str, ...] | list[str] = (),
    ) -> None:
        self._repository = repository
        self._exchange = exchange
        self._symbols = tuple(s for s in symbols if str(s).strip())

    def request(
        self,
        *,
        reason: str,
        source: str,
        operator: str = "",
        confirm: str | None = None,
        trigger: str = "ops_manual",
    ) -> FlattenResult:
        self._require_confirm_if_manual(source=source, confirm=confirm)

        # Single-flight: reject while a campaign is mid-flight (persisted REDUCING).
        raw = self._repository.load_safety_state() or {}
        if str(raw.get("state", "")) == SafetyState.REDUCING.value:
            raise FlattenInFlightError(
                "flatten already active (state=reducing)"
            )
        if raw.get("flatten_active") and str(raw.get("state", "")) == SafetyState.REDUCING.value:
            raise FlattenInFlightError("flatten already active (lock)")

        sm = SafetyStateMachine(self._repository)
        # Interrupted lock after restart (HALTED + flatten_active): clear under confirm.
        if sm.snapshot.flatten_active and sm.state != SafetyState.REDUCING:
            sm.snapshot.flatten_active = False
            sm.snapshot.flatten_campaign_id = None
            sm.snapshot.fail_closed_on_load = False
            save_safety_snapshot(self._repository, sm.snapshot)

        campaign_id = str(uuid4())
        position_before: dict[str, str] = {}
        cancelled: list[dict[str, Any]] = []
        flatten_orders: list[dict[str, Any]] = []

        # Ensure we are on a path that can enter REDUCING
        try:
            if sm.state == SafetyState.NORMAL:
                sm.transition(
                    SafetyState.HALTED, reason="pre_flatten_halt", source=source
                )
            if sm.state in (SafetyState.EMERGENCY, SafetyState.RECOVERY):
                sm.transition(
                    SafetyState.HALTED, reason="pre_flatten_halt", source=source
                )
            sm.transition(SafetyState.REDUCING, reason=reason, source=source)
        except IllegalTransitionError as exc:
            return self._fail(
                campaign_id=campaign_id,
                reason=reason,
                source=source,
                operator=operator,
                trigger=trigger,
                position_before={},
                cancelled=[],
                flatten_orders=[],
                error=str(exc),
                sm=sm,
            )

        sm.snapshot.flatten_active = True
        sm.snapshot.flatten_campaign_id = campaign_id
        save_safety_snapshot(self._repository, sm.snapshot)

        symbols = self._symbols
        if not symbols:
            self._end_halted(sm, reason="flatten_no_symbols", source=source)
            return self._ok(
                campaign_id=campaign_id,
                reason=reason,
                source=source,
                operator=operator,
                trigger=trigger,
                position_before={},
                cancelled=[],
                flatten_orders=[],
                message="no_symbols",
            )

        # --- Venue truth sizes (no local cache) ---
        try:
            for symbol in symbols:
                size = self._exchange.fetch_position_size(symbol)
                position_before[symbol] = str(size)
        except Exception as exc:  # noqa: BLE001 — fail closed
            self._end_halted(sm, reason="flatten_truth_fail", source=source)
            return self._fail(
                campaign_id=campaign_id,
                reason=reason,
                source=source,
                operator=operator,
                trigger=trigger,
                position_before=position_before,
                cancelled=cancelled,
                flatten_orders=flatten_orders,
                error=f"venue position fetch failed: {exc}",
                sm=sm,
            )

        # --- Cancel open orders per symbol ---
        try:
            for symbol in symbols:
                opens = self._exchange.fetch_open_orders(symbol)
                for order in opens:
                    oid = str(order.get("id") or "")
                    if not oid:
                        continue
                    self._exchange.cancel_order(oid, symbol)
                    cancelled.append({"symbol": symbol, "order_id": oid})
        except Exception as exc:  # noqa: BLE001
            self._end_halted(sm, reason="flatten_cancel_fail", source=source)
            return self._fail(
                campaign_id=campaign_id,
                reason=reason,
                source=source,
                operator=operator,
                trigger=trigger,
                position_before=position_before,
                cancelled=cancelled,
                flatten_orders=flatten_orders,
                error=f"cancel failed: {exc}",
                sm=sm,
            )

        # --- Reduce-only closes ---
        try:
            for symbol in symbols:
                size = Decimal(position_before[symbol])
                if size == 0:
                    continue
                # Re-fetch immediately before submit (truth, not cache)
                size = self._exchange.fetch_position_size(symbol)
                if size == 0:
                    continue
                side = "sell" if size > 0 else "buy"
                amount = abs(size)
                amount = self._exchange.amount_to_precision(symbol, amount)
                if amount <= 0:
                    continue
                order = self._exchange.create_entry_order(
                    symbol,
                    side,
                    "market",
                    amount,
                    None,
                    client_order_id=f"flat-{campaign_id[:8]}-{symbol.replace('/', '')}",
                    reduce_only=True,
                )
                flatten_orders.append(
                    {
                        "symbol": symbol,
                        "side": side,
                        "amount": str(amount),
                        "order_id": order.get("id"),
                        "reduceOnly": True,
                        "status": order.get("status"),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            self._end_halted(sm, reason="flatten_submit_fail", source=source)
            return self._fail(
                campaign_id=campaign_id,
                reason=reason,
                source=source,
                operator=operator,
                trigger=trigger,
                position_before=position_before,
                cancelled=cancelled,
                flatten_orders=flatten_orders,
                error=f"flatten submit failed: {exc}",
                sm=sm,
            )

        # --- Reconcile: venue sizes must be flat ---
        try:
            for symbol in symbols:
                remaining = self._exchange.fetch_position_size(symbol)
                if remaining != 0:
                    raise RuntimeError(
                        f"reconcile mismatch: {symbol} remaining={remaining}"
                    )
        except Exception as exc:  # noqa: BLE001
            self._end_halted(sm, reason="flatten_recon_fail", source=source)
            return self._fail(
                campaign_id=campaign_id,
                reason=reason,
                source=source,
                operator=operator,
                trigger=trigger,
                position_before=position_before,
                cancelled=cancelled,
                flatten_orders=flatten_orders,
                error=str(exc),
                sm=sm,
            )

        self._end_halted(sm, reason="flatten_complete", source=source)
        return self._ok(
            campaign_id=campaign_id,
            reason=reason,
            source=source,
            operator=operator,
            trigger=trigger,
            position_before=position_before,
            cancelled=cancelled,
            flatten_orders=flatten_orders,
            message="flattened",
        )

    def list_flatten_audits(self) -> list[dict[str, Any]]:
        raw = self._repository.get_state(_FLATTEN_AUDIT_KEY, "")
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        return data if isinstance(data, list) else []

    def _end_halted(
        self, sm: SafetyStateMachine, *, reason: str, source: str
    ) -> None:
        sm.snapshot.flatten_active = False
        sm.snapshot.flatten_campaign_id = None
        if sm.state == SafetyState.REDUCING:
            try:
                sm.transition(SafetyState.HALTED, reason=reason, source=source)
            except IllegalTransitionError:
                sm.snapshot.state = SafetyState.HALTED
                sm.snapshot.kill_switch = True
        else:
            sm.snapshot.kill_switch = True
            if sm.state != SafetyState.HALTED:
                sm.snapshot.state = SafetyState.HALTED
        sm.snapshot.promotion_locked = True
        save_safety_snapshot(self._repository, sm.snapshot)

    def _require_confirm_if_manual(
        self, *, source: str, confirm: str | None
    ) -> None:
        src = (source or "").strip()
        if any(src.startswith(p) for p in _CONFIRM_OPTIONAL_PREFIXES):
            return
        if (confirm or "").strip() != CONFIRM_FLATTEN:
            raise FlattenConfirmError(
                f"flatten requires confirm={CONFIRM_FLATTEN!r} for source={src!r}"
            )

    def _ok(
        self,
        *,
        campaign_id: str,
        reason: str,
        source: str,
        operator: str,
        trigger: str,
        position_before: dict[str, str],
        cancelled: list[dict[str, Any]],
        flatten_orders: list[dict[str, Any]],
        message: str,
    ) -> FlattenResult:
        event = self._make_event(
            campaign_id=campaign_id,
            reason=reason,
            source=source,
            operator=operator,
            trigger=trigger,
            position_before=position_before,
            cancelled=cancelled,
            flatten_orders=flatten_orders,
            result="ok",
            error=None,
        )
        self._append_audit(event)
        return FlattenResult(
            ok=True,
            campaign_id=campaign_id,
            result="ok",
            position_before=position_before,
            orders_cancelled=cancelled,
            flatten_orders=flatten_orders,
            event=event,
            message=message,
        )

    def _fail(
        self,
        *,
        campaign_id: str,
        reason: str,
        source: str,
        operator: str,
        trigger: str,
        position_before: dict[str, str],
        cancelled: list[dict[str, Any]],
        flatten_orders: list[dict[str, Any]],
        error: str,
        sm: SafetyStateMachine,
    ) -> FlattenResult:
        event = self._make_event(
            campaign_id=campaign_id,
            reason=reason,
            source=source,
            operator=operator,
            trigger=trigger,
            position_before=position_before,
            cancelled=cancelled,
            flatten_orders=flatten_orders,
            result="failed",
            error=error,
        )
        self._append_audit(event)
        return FlattenResult(
            ok=False,
            campaign_id=campaign_id,
            result="failed",
            position_before=position_before,
            orders_cancelled=cancelled,
            flatten_orders=flatten_orders,
            error=error,
            event=event,
            message="failed",
        )

    @staticmethod
    def _make_event(
        *,
        campaign_id: str,
        reason: str,
        source: str,
        operator: str,
        trigger: str,
        position_before: dict[str, str],
        cancelled: list[dict[str, Any]],
        flatten_orders: list[dict[str, Any]],
        result: str,
        error: str | None,
    ) -> dict[str, Any]:
        return {
            "event_id": str(uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "campaign_id": campaign_id,
            "trigger": trigger,
            "reason": reason,
            "source": source,
            "operator": operator,
            "position_before": position_before,
            "orders_cancelled": cancelled,
            "flatten_orders": flatten_orders,
            "result": result,
            "error": error,
        }

    def _append_audit(self, event: dict[str, Any]) -> None:
        events = self.list_flatten_audits()
        events.append(event)
        if len(events) > _AUDIT_CAP:
            events = events[-_AUDIT_CAP:]
        self._repository.set_state(_FLATTEN_AUDIT_KEY, json.dumps(events))
