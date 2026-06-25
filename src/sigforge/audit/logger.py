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
