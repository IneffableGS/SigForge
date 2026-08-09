"""Sprint 16 Commit 1: ensemble member validation against promotion + lifecycle."""

from __future__ import annotations

from pathlib import Path

from sigforge.layer2_forecast.ensemble_governance import (
    EnsembleGovernanceRegistry,
    EnsembleMember,
    build_ensemble_snapshot,
    validate_members_against_governance,
)
from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

MID_A = "model_a"
MID_B = "model_b"


def _members() -> tuple[EnsembleMember, ...]:
    return (
        EnsembleMember(model_id=MID_A, manifest_fingerprint="a" * 64, weight=0.7, role="member"),
        EnsembleMember(model_id=MID_B, manifest_fingerprint="b" * 64, weight=0.3, role="member"),
    )


def _promotion(tmp_path: Path) -> PromotionRegistry:
    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    for mid, stage in ((MID_A, "paper"), (MID_B, "research")):
        registry.record(
            model_id=mid,
            from_stage=None,
            to_stage=stage,
            evidence_refs={},
            manifest_fingerprint="",
            promoted_by="test",
            human_approved=False,
        )
    return registry


def _lifecycle(tmp_path: Path, *, suspended: tuple[str, ...] = ()) -> ModelLifecycleRegistry:
    registry = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    registry.init(operator="test")
    for mid in suspended:
        registry.record_event(mid, "SUSPENDED", reason="decay", operator="test")
    return registry


def test_validator_validates_promoted_active_members(tmp_path) -> None:
    promo = _promotion(tmp_path)
    lifecycle = _lifecycle(tmp_path)
    validated, excluded = validate_members_against_governance(
        _members(),
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
        target_stage="paper",
    )
    assert [m.model_id for m in validated] == [MID_A]
    assert [e["model_id"] for e in excluded] == [MID_B]
    assert any("promotion stage" in e["reason"] for e in excluded)


def test_validator_excludes_suspended_member(tmp_path) -> None:
    promo = _promotion(tmp_path)
    lifecycle = _lifecycle(tmp_path, suspended=(MID_A,))
    validated, excluded = validate_members_against_governance(
        _members(),
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
        target_stage="paper",
    )
    assert [m.model_id for m in validated] == []
    assert {e["model_id"] for e in excluded} == {MID_A, MID_B}


def test_validator_fail_closed_when_lifecycle_missing_at_demo(tmp_path) -> None:
    promo = _promotion(tmp_path)
    validated, excluded = validate_members_against_governance(
        _members(),
        promotion_registry=promo,
        lifecycle_registry=None,
        target_stage="demo",
    )
    assert validated == []
    assert len(excluded) == 2
    assert any("lifecycle" in e["reason"] for e in excluded)


def test_validator_lifecycle_not_required_below_demo(tmp_path) -> None:
    promo = _promotion(tmp_path)
    validated, excluded = validate_members_against_governance(
        _members(),
        promotion_registry=promo,
        lifecycle_registry=None,
        target_stage="paper",
    )
    assert [m.model_id for m in validated] == [MID_A]
    assert [e["model_id"] for e in excluded] == [MID_B]


def test_registry_persists_excluded_and_champion_rejected(tmp_path) -> None:
    registry = EnsembleGovernanceRegistry(
        tmp_path / "data" / "model_governance" / "ensemble_registry.db"
    )
    snapshot = build_ensemble_snapshot(
        members=_members(),
        weights_source="quality",
        config_fingerprint="cfg",
        excluded_members=({"model_id": MID_B, "reason": "promotion stage insufficient"},),
        champion_rejected_reason="champion model_b not admitted",
    )
    recorded = registry.record_snapshot(snapshot)
    assert recorded.excluded_members
    assert recorded.champion_rejected_reason
    latest = registry.latest()
    assert latest is not None
    assert latest.excluded_members == recorded.excluded_members
    assert latest.champion_rejected_reason == recorded.champion_rejected_reason


def test_fingerprint_excludes_excluded_metadata() -> None:
    a = build_ensemble_snapshot(
        members=_members(),
        weights_source="quality",
        config_fingerprint="cfg",
        excluded_members=({"model_id": MID_B, "reason": "x"},),
    )
    b = build_ensemble_snapshot(
        members=_members(),
        weights_source="quality",
        config_fingerprint="cfg",
        excluded_members=(),
    )
    assert a.ensemble_fingerprint == b.ensemble_fingerprint
