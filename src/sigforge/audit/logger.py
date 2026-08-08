from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.contracts.execution import OrderResult, PendingApproval, RiskCheckResult
from sigforge.contracts.intent import TradeIntent


class AuditLogger:
    def __init__(self, log_dir: str | Path) -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def _write(self, event: str, payload: dict, trace_id: str | None = None) -> None:
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "trace_id": trace_id,
            **payload,
        }
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        path = self.log_dir / f"audit-{day}.jsonl"
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def log_proposal(
        self, intent: TradeIntent, risk: RiskCheckResult, trace_id: str | None = None
    ) -> None:
        self._write(
            "proposal",
            {
                "intent": intent.model_dump(mode="json"),
                "risk_passed": risk.passed,
                "risk_reasons": risk.reasons,
            },
            trace_id,
        )

    def log_pending(self, approval: PendingApproval, trace_id: str | None = None) -> None:
        self._write(
            "pending_approval",
            {
                "approval_id": approval.approval_id,
                "intent": approval.intent.model_dump(mode="json"),
            },
            trace_id,
        )

    def log_execution(
        self, approval_id: str | None, result: OrderResult, trace_id: str | None = None
    ) -> None:
        self._write(
            "execution",
            {"approval_id": approval_id, "result": result.model_dump(mode="json")},
            trace_id,
        )

    def log_rejection(
        self, approval_id: str | None, reason: str, trace_id: str | None = None
    ) -> None:
        self._write("rejection", {"approval_id": approval_id, "reason": reason}, trace_id)

    def log_protector(self, report: dict, trace_id: str | None = None) -> None:
        self._write("protector", report, trace_id)

    def log_alert(self, alert_type: str, payload: dict, trace_id: str | None = None) -> None:
        self._write("alert", {"alert_type": alert_type, **payload}, trace_id)

    def log_recovery_retry(
        self,
        *,
        attempt: int,
        max_attempts: int,
        error_class: str,
        delay_sec: float,
        error: str,
        final: bool = False,
        trace_id: str | None = None,
    ) -> None:
        """Audit a bounded startup-recovery retry (G3-R)."""
        self._write(
            "recovery_retry",
            {
                "attempt": attempt,
                "max_attempts": max_attempts,
                "error_class": error_class,
                "delay_sec": delay_sec,
                "error": str(error)[:500],
                "final": bool(final),
            },
            trace_id,
        )

    def log_recovery_heal(
        self,
        *,
        phase: str,
        error_class: str,
        error: str,
        attempts_in_hour: int,
        trace_id: str | None = None,
    ) -> None:
        """Audit a controlled self-healing recovery attempt (G3-R)."""
        self._write(
            "recovery_heal",
            {
                "phase": phase,
                "error_class": error_class,
                "error": str(error)[:500],
                "attempts_in_hour": attempts_in_hour,
            },
            trace_id,
        )

    def log_risk_halting(
        self,
        *,
        kind: str,
        rule_id: str | None = None,
        verdict: str | None = None,
        kill_triggered: bool = False,
        reason: str = "",
        mode: str = "",
        trace_id: str | None = None,
    ) -> None:
        """Audit a periodic Risk Rule Engine check (Task 2).

        kind ∈ {skipped, untrusted_skip, refresh_error, evaluation_error,
        halt, noop}. Never records credentials.
        """
        self._write(
            "risk_halting",
            {
                "kind": kind,
                "rule_id": rule_id,
                "verdict": verdict,
                "kill_triggered": bool(kill_triggered),
                "reason": str(reason)[:500],
                "mode": mode,
            },
            trace_id,
        )

    def log_fill_correction(
        self,
        *,
        correction_id: str,
        original_fill_id: str,
        correction_type: str,
        reason: str,
        source: str,
        evidence: str,
        trace_id: str | None = None,
    ) -> None:
        """Audit an audited fill correction creation (G6 recovery)."""
        self._write(
            "fill_correction_created",
            {
                "correction_id": correction_id,
                "original_fill_id": original_fill_id,
                "correction_type": correction_type,
                "reason": reason,
                "source": source,
                "evidence": evidence,
            },
            trace_id,
        )
