"""Ledger UNKNOWN / SUBMITTING reconciliation (WP-08B).

Principle: UNKNOWN != NOT_EXECUTED.

Retry is only allowed after an explicit, successful venue query proves the
intent was NOT executed. A failed/ambiguous venue query keeps the entry
UNKNOWN (fail-closed). ``resolve_unknown`` is an atomic, idempotent,
cross-process transition owned by the WP-01 ledger; this service only provides
the production caller it was missing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from sigforge.layer5_execution.submission.ledger import (
    IntentSubmissionLedger,
    SubmissionEntry,
    SubmissionState,
)

SymbolResolver = Callable[[SubmissionEntry], str | None]


@dataclass(frozen=True)
class LedgerReconcileResult:
    intent_id: str
    previous_state: str
    resolved_state: str | None  # "submitted" | "failed" | None = still unknown
    evidence: str
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "intent_id": self.intent_id,
            "previous_state": self.previous_state,
            "resolved_state": self.resolved_state,
            "evidence": self.evidence,
            "error": self.error,
        }


class LedgerRecoveryService:
    """Reconcile in-flight ledger entries against venue evidence.

    Only SUBMITTING and UNKNOWN entries are considered. RESERVED is skipped
    (the claiming process is still in control); SUBMITTED/FAILED are terminal.

    SUBMITTING age-gate (Production Hardening P2 F-1): a SUBMITTING entry is
    only reconciled after ``min_submitting_age_sec`` has elapsed since its
    last transition. This closes the race where a venue query (order not yet
    visible) could mark an in-flight submission FAILED and enable a retry
    while the original submit is still landing. UNKNOWN semantics are
    unchanged: UNKNOWN entries are reconciled regardless of age, and any
    failed/ambiguous venue query keeps them UNKNOWN (fail-closed).
    """

    def __init__(
        self,
        ledger: IntentSubmissionLedger,
        exchange: Any,
        repository: Any | None = None,
        *,
        symbol_resolver: SymbolResolver | None = None,
        min_submitting_age_sec: int = 60,
    ) -> None:
        self._ledger = ledger
        self._exchange = exchange
        self._repository = repository
        self._symbol_resolver = symbol_resolver or self._default_symbol_resolver
        self.min_submitting_age_sec = max(0, int(min_submitting_age_sec))

    @staticmethod
    def _entry_age_sec(updated_at: str | None) -> float:
        """Age of the entry's last transition (0 when unknown -> within grace)."""

        if not updated_at:
            return 0.0
        try:
            dt = datetime.fromisoformat(updated_at)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
        except (TypeError, ValueError):
            return 0.0

    def _default_symbol_resolver(self, entry: SubmissionEntry) -> str | None:
        """Resolve the intent symbol from OMS order rows (client/exchange id)."""

        if self._repository is None:
            return None
        candidates = [entry.client_order_id, entry.exchange_order_id]
        for row in self._repository.list_orders():
            if row.get("client_order_id") in candidates and row.get("symbol"):
                return row["symbol"]
            if row.get("exchange_order_id") in candidates and row.get("symbol"):
                return row["symbol"]
        return None

    def reconcile_all(self) -> list[LedgerReconcileResult]:
        entries = [
            e
            for e in self._ledger.states()
            if e.state in (SubmissionState.SUBMITTING, SubmissionState.UNKNOWN)
        ]
        results = []
        for entry in entries:
            result = self._reconcile_entry(
                entry,
                symbol=None,
                min_submitting_age_sec=self.min_submitting_age_sec,
            )
            if result is not None:
                results.append(result)
        return results

    def reconcile(
        self,
        intent_id: str,
        *,
        symbol: str | None = None,
    ) -> LedgerReconcileResult | None:
        entry = self._ledger.get(intent_id)
        if entry is None or entry.state not in (
            SubmissionState.SUBMITTING,
            SubmissionState.UNKNOWN,
        ):
            return None
        return self._reconcile_entry(
            entry,
            symbol=symbol,
            min_submitting_age_sec=self.min_submitting_age_sec,
        )

    def _reconcile_entry(
        self,
        entry: SubmissionEntry,
        *,
        symbol: str | None,
        min_submitting_age_sec: int,
    ) -> LedgerReconcileResult | None:
        intent_id = entry.intent_id
        previous = entry.state.value
        client_order_id = entry.client_order_id or f"{intent_id}_entry"
        if (
            entry.state == SubmissionState.SUBMITTING
            and self._entry_age_sec(entry.updated_at) < min_submitting_age_sec
        ):
            # In-flight submission window: no venue query, no state change.
            return None
        resolved_symbol = symbol or self._symbol_resolver(entry)
        if not resolved_symbol:
            return LedgerReconcileResult(
                intent_id=intent_id,
                previous_state=previous,
                resolved_state=None,
                evidence="no symbol source",
                error="cannot reconcile without symbol; use --symbol",
            )

        try:
            order = self._exchange.query_order(
                resolved_symbol,
                client_order_id=client_order_id,
            )
        except Exception as exc:  # noqa: BLE001 - venue timeout/network/ambiguous
            return LedgerReconcileResult(
                intent_id=intent_id,
                previous_state=previous,
                resolved_state=None,
                evidence=f"venue query failed: {exc}",
                error=str(exc),
            )

        # Ambiguous (list of candidates) -> keep UNKNOWN, manual review required.
        if isinstance(order, list):
            return LedgerReconcileResult(
                intent_id=intent_id,
                previous_state=previous,
                resolved_state=None,
                evidence=f"ambiguous venue response: {len(order)} candidates",
                error="ambiguous venue evidence; manual review required",
            )

        if order is not None:
            if entry.state == SubmissionState.SUBMITTING:
                # mark_submitted supports SUBMITTING -> SUBMITTED (same as the
                # OMS success path); resolve_unknown only accepts UNKNOWN.
                executed = self._ledger.mark_submitted(
                    intent_id,
                    client_order_id=client_order_id,
                    exchange_order_id=order.get("id") or order.get("orderId"),
                )
            else:
                executed = self._ledger.resolve_unknown(
                    intent_id,
                    executed=True,
                    exchange_order_id=order.get("id") or order.get("orderId"),
                    client_order_id=client_order_id,
                    reason="reconciled: order found on venue",
                )
            return LedgerReconcileResult(
                intent_id=intent_id,
                previous_state=previous,
                resolved_state="submitted" if executed else None,
                evidence="venue query ok; order found",
                error=None if executed else "resolve transition lost race",
            )

        if entry.state == SubmissionState.SUBMITTING:
            executed = self._ledger.mark_failed(
                intent_id,
                reason="reconciled: no order found on venue",
            )
        else:
            executed = self._ledger.resolve_unknown(
                intent_id,
                executed=False,
                reason="reconciled: no order found on venue",
            )
        return LedgerReconcileResult(
            intent_id=intent_id,
            previous_state=previous,
            resolved_state="failed" if executed else None,
            evidence="venue query ok; no order found",
            error=None if executed else "resolve transition lost race",
        )
