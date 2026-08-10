"""Sprint 19: runtime audit reconciliation (read-only cross-store checks)."""

from __future__ import annotations

from pathlib import Path

from sigforge.layer2_forecast.admission_receipt import AdmissionReceiptRegistry
from sigforge.layer2_forecast.ensemble_governance import (
    EnsembleGovernanceRegistry,
    EnsembleMember,
    build_ensemble_snapshot,
)
from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer2_forecast.reconciliation import reconcile_runtime_audit
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

MID = "model_abc123"
FP = "a" * 64
MFP = "b" * 64


def _promotion(tmp_path: Path, *, mid: str = MID) -> PromotionRegistry:
    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    registry.record(
        model_id=mid,
        from_stage=None,
        to_stage="paper",
        evidence_refs={},
        manifest_fingerprint="",
        promoted_by="test",
        human_approved=False,
        now="2026-08-09T00:00:00+00:00",
    )
    return registry


def _lifecycle(tmp_path: Path) -> ModelLifecycleRegistry:
    registry = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    registry.init(operator="test")
    return registry


def _receipts(tmp_path: Path) -> AdmissionReceiptRegistry:
    return AdmissionReceiptRegistry(
        tmp_path / "data" / "model_governance" / "admission_receipts.db"
    )


def _record_allow(registry: AdmissionReceiptRegistry, *, created_at: str) -> None:
    registry.record(
        model_id=MID,
        artifact_fingerprint=FP,
        manifest_fingerprint=MFP,
        target_stage="paper",
        effective_stage="paper",
        lifecycle_state="active",
        allowed=True,
        created_at=created_at,
    )


def test_reconcile_ok_when_stores_consistent(tmp_path) -> None:
    _promotion(tmp_path)
    _lifecycle(tmp_path)
    receipts = _receipts(tmp_path)
    _record_allow(receipts, created_at="2026-08-10T00:00:00+00:00")
    report = reconcile_runtime_audit(tmp_path / "data")
    assert report.ok is True
    assert report.finding_codes() == []


def test_reconcile_flags_receipt_without_promotion(tmp_path) -> None:
    _lifecycle(tmp_path)
    receipts = _receipts(tmp_path)
    _record_allow(receipts, created_at="2026-08-10T00:00:00+00:00")
    report = reconcile_runtime_audit(tmp_path / "data")
    assert report.ok is False
    assert "receipt_without_promotion" in report.finding_codes()


def test_reconcile_flags_allow_receipt_after_kill(tmp_path) -> None:
    _promotion(tmp_path)
    lifecycle = _lifecycle(tmp_path)
    lifecycle.record_event(
        MID, "KILLED", reason="falsified", operator="test",
        created_at="2026-08-09T12:00:00+00:00",
    )
    receipts = _receipts(tmp_path)
    _record_allow(receipts, created_at="2026-08-10T00:00:00+00:00")
    report = reconcile_runtime_audit(tmp_path / "data")
    assert report.ok is False
    assert "receipt_after_kill" in report.finding_codes()


def test_reconcile_flags_allow_receipt_while_suspended(tmp_path) -> None:
    _promotion(tmp_path)
    lifecycle = _lifecycle(tmp_path)
    lifecycle.record_event(
        MID, "SUSPENDED", reason="decay", operator="test",
        created_at="2026-08-09T12:00:00+00:00",
    )
    receipts = _receipts(tmp_path)
    _record_allow(receipts, created_at="2026-08-10T00:00:00+00:00")
    report = reconcile_runtime_audit(tmp_path / "data")
    assert report.ok is False
    assert "receipt_while_not_active" in report.finding_codes()


def test_reconcile_flags_unvalidated_champion(tmp_path) -> None:
    _promotion(tmp_path)
    _lifecycle(tmp_path)
    ensemble = EnsembleGovernanceRegistry(
        tmp_path / "data" / "model_governance" / "ensemble_registry.db"
    )
    snapshot = build_ensemble_snapshot(
        members=(EnsembleMember(model_id=MID, manifest_fingerprint="", weight=1.0, role="member"),),
        weights_source="quality",
        config_fingerprint="cfg",
        champion_rejected_reason="champion not admitted",
    )
    ensemble.record_snapshot(snapshot)
    report = reconcile_runtime_audit(tmp_path / "data")
    assert report.ok is False
    assert "unvalidated_champion" in report.finding_codes()


def test_reconcile_read_only(tmp_path) -> None:
    _promotion(tmp_path)
    _lifecycle(tmp_path)
    receipts = _receipts(tmp_path)
    _record_allow(receipts, created_at="2026-08-10T00:00:00+00:00")
    db = tmp_path / "data" / "model_governance" / "admission_receipts.db"
    before = db.read_bytes()
    reconcile_runtime_audit(tmp_path / "data")
    assert db.read_bytes() == before
