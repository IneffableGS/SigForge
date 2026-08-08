"""Audited fill correction service (G6 recovery).

Solves the G6 residual: a fill that was recorded but does not represent a real
venue execution (e.g. ``28529624801:1`` from an idempotency-collision close)
double-counts in the OMS projection. The original fill row is NEVER deleted or
updated; a ``VOID`` correction is persisted instead and the position projection
switches to "effective fills" (raw fills minus voided fills).

Flow: audit-approval (operator invokes with source/reason/evidence) -> create
correction -> recompute OMS position -> run reconciliation (the SAME
ExecutionTruthStartup path; never bypasses the safety gate).
"""

from __future__ import annotations

from typing import Any, Callable


class FillCorrectionService:
    """Orchestrates audited fill corrections (VOID) and reconciliation."""

    def __init__(
        self,
        repository: Any,
        *,
        oms: Any | None = None,
        audit: Any | None = None,
        reconciliation_fn: Callable[[], dict] | None = None,
    ) -> None:
        self.repository = repository
        self.oms = oms
        self.audit = audit
        self.reconciliation_fn = reconciliation_fn

    def void_fill(
        self,
        *,
        original_fill_id: str,
        reason: str,
        source: str,
        evidence: str = "",
        correction_id: str | None = None,
    ) -> dict:
        """Void a fill: persist correction, audit, recompute, reconcile."""

        fill = self.repository.get_fill(original_fill_id)
        if fill is None:
            raise ValueError(f"unknown fill_id={original_fill_id!r}")
        symbol = str(fill["symbol"])
        correction = self.repository.create_fill_correction(
            original_fill_id=original_fill_id,
            correction_type="VOID",
            reason=reason,
            source=source,
            evidence=evidence,
            correction_id=correction_id,
        )
        if self.audit is not None:
            self.audit.log_fill_correction(
                correction_id=correction["correction_id"],
                original_fill_id=original_fill_id,
                correction_type="VOID",
                reason=reason,
                source=source,
                evidence=evidence,
            )
        recompute: str | None = None
        if self.oms is not None:
            pos = self.oms.recompute_position(symbol)
            recompute = None if pos is None else f"{pos.side} {pos.size}"
        reconciliation: dict | None = None
        if self.reconciliation_fn is not None:
            reconciliation = self.reconciliation_fn()
        return {
            "correction": correction,
            "symbol": symbol,
            "recompute_position": recompute,
            "reconciliation": reconciliation,
        }
