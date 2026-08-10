"""Sprint 19: runtime audit reconciliation (read-only cross-store checks).

Cross-checks promotion registry, lifecycle events, ensemble snapshots and
admission receipts to surface bypass / drift / tamper signals. Never writes,
never promotes/suspends, and never changes any verdict.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ReconciliationFinding:
    severity: str  # "ok" | "warn" | "error"
    code: str
    detail: str


@dataclass(frozen=True)
class AuditReconciliationReport:
    ok: bool
    findings: tuple[ReconciliationFinding, ...]

    def finding_codes(self) -> list[str]:
        return [f.code for f in self.findings if f.severity == "error"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "findings": [
                {"severity": f.severity, "code": f.code, "detail": f.detail}
                for f in self.findings
            ],
        }


def _lifecycle_state_at(events: list[Any], ts: str) -> str:
    """Replay lifecycle events up to ts -> state at that moment."""
    state = "active"
    for event in events:
        if event.created_at > ts:
            break
        state = event.event
    if state == "KILLED":
        return "killed"
    if state == "SUSPENDED":
        return "suspended"
    if state == "DEMOTED":
        return "demoted"
    return "active"


def reconcile_runtime_audit(
    data_dir: str | Path,
    *,
    promotion_path: str | Path | None = None,
    lifecycle_path: str | Path | None = None,
    ensemble_path: str | Path | None = None,
    receipt_path: str | Path | None = None,
) -> AuditReconciliationReport:
    data_dir = Path(data_dir)
    findings: list[ReconciliationFinding] = []

    promo_db = Path(promotion_path) if promotion_path else (
        data_dir / "promotion" / "promotion_registry.db"
    )
    lifecycle_db = Path(lifecycle_path) if lifecycle_path else (
        data_dir / "model_governance" / "model_lifecycle.db"
    )
    ensemble_db = Path(ensemble_path) if ensemble_path else (
        data_dir / "model_governance" / "ensemble_registry.db"
    )
    receipt_db = Path(receipt_path) if receipt_path else (
        data_dir / "model_governance" / "admission_receipts.db"
    )

    from sigforge.layer2_forecast.admission_receipt import AdmissionReceiptRegistry
    from sigforge.layer2_forecast.ensemble_governance import EnsembleGovernanceRegistry
    from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
    from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

    promotion = PromotionRegistry(promo_db) if promo_db.exists() else None
    lifecycle = ModelLifecycleRegistry(lifecycle_db) if lifecycle_db.exists() else None
    ensemble = EnsembleGovernanceRegistry(ensemble_db) if ensemble_db.exists() else None
    receipts = AdmissionReceiptRegistry(receipt_db) if receipt_db.exists() else None

    if promotion is None:
        findings.append(
            ReconciliationFinding("warn", "promotion_registry_missing", str(promo_db))
        )
    if receipts is None:
        findings.append(
            ReconciliationFinding("warn", "receipt_registry_missing", str(receipt_db))
        )

    if receipts is not None:
        all_receipts = receipts.history()
        for receipt in all_receipts:
            if not receipt.allowed:
                continue
            if promotion is None or not promotion.history(receipt.model_id):
                findings.append(
                    ReconciliationFinding(
                        "error",
                        "receipt_without_promotion",
                        f"{receipt.model_id} allowed receipt without promotion record",
                    )
                )
                continue
            if lifecycle is not None:
                state = _lifecycle_state_at(
                    lifecycle.history(receipt.model_id), receipt.created_at
                )
                if state == "killed":
                    findings.append(
                        ReconciliationFinding(
                            "error",
                            "receipt_after_kill",
                            f"{receipt.model_id} allowed receipt after KILLED",
                        )
                    )
                elif state == "suspended":
                    findings.append(
                        ReconciliationFinding(
                            "error",
                            "receipt_while_not_active",
                            f"{receipt.model_id} allowed receipt while suspended",
                        )
                    )
                elif state == "demoted":
                    findings.append(
                        ReconciliationFinding(
                            "error",
                            "receipt_after_demotion",
                            f"{receipt.model_id} allowed receipt after DEMOTED",
                        )
                    )

    if ensemble is not None:
        latest = ensemble.latest()
        if latest is not None and latest.champion_rejected_reason:
            findings.append(
                ReconciliationFinding(
                    "error",
                    "unvalidated_champion",
                    f"ensemble v{latest.version}: {latest.champion_rejected_reason}",
                )
            )
        if latest is not None and latest.excluded_members:
            findings.append(
                ReconciliationFinding(
                    "warn",
                    "ensemble_excluded_members",
                    f"ensemble v{latest.version}: {len(latest.excluded_members)} excluded",
                )
            )

    return AuditReconciliationReport(
        ok=not any(f.severity == "error" for f in findings),
        findings=tuple(findings),
    )
