"""Sprint 14 Commit 1: joint artifact_kind admission policy (multi-horizon identity)."""

from __future__ import annotations

import pytest

from sigforge.layer2_forecast.admission import ModelAdmissionGate
from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer2_forecast.training.manifest import (
    RunManifest,
    model_id as derive_model_id,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
HORIZONS = [6, 12, 24]
FIRST_HORIZON = 6
CFG = "cfg_fingerprint_v1"
FP = "f" * 64


def _joint_mid() -> str:
    return derive_model_id(SYMBOL, FIRST_HORIZON, CFG)


def _joint_metadata(*, joint: bool = True, horizons=None) -> dict:
    return {
        "model_id": _joint_mid(),
        "artifact_fingerprint": FP,
        "horizon": FIRST_HORIZON,
        "horizons": list(horizons if horizons is not None else HORIZONS),
        "symbol": SYMBOL,
        "joint": joint,
        "config_fingerprint": CFG,
    }


def _joint_manifest(*, joint: bool = True, horizon: int = FIRST_HORIZON, fp: str = FP) -> RunManifest:
    return RunManifest(
        model_id=_joint_mid(),
        symbol=SYMBOL,
        horizon=horizon,
        config_fingerprint=CFG,
        feature_schema_version=3,
        data={"joint": joint, "count": 100},
        artifact_fingerprints={"model": fp},
        generated_at="2026-08-10T00:00:00+00:00",
        manifest_fingerprint="m" * 64,
    )


def _registry(tmp_path, stage: str, mid: str | None = None) -> PromotionRegistry:
    registry = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    registry.record(
        model_id=mid if mid is not None else _joint_mid(),
        from_stage=None,
        to_stage=stage,
        evidence_refs={},
        manifest_fingerprint="m" * 64,  # bound to _manifest() (HG-AUDIT-1025-01)
        promoted_by="test",
        human_approved=stage == "small_live",
    )
    return registry


def _admit(
    gate,
    *,
    horizon: int = FIRST_HORIZON,
    metadata=None,
    manifest=None,
    target_stage="research",
):
    return gate.admit(
        symbol=SYMBOL,
        horizon=horizon,
        config_fingerprint_value=CFG,
        artifact_metadata=metadata if metadata is not None else _joint_metadata(),
        artifact_fingerprint=FP,
        manifest=manifest if manifest is not None else _joint_manifest(),
        target_stage=target_stage,
    )


def test_joint_admitted_at_research_with_covered_horizon(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    verdict = _admit(gate, horizon=12, target_stage="research")
    assert verdict.allowed is True
    assert verdict.model_id == _joint_mid()  # multi-horizon identity (first horizon)


def test_joint_not_hard_blocked_at_demo_when_promoted(tmp_path) -> None:
    # correction #1: no hardcoded demo/small_live BLOCK - stage decided by promotion
    lifecycle = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    lifecycle.init(operator="test")
    gate = ModelAdmissionGate(
        registry=_registry(tmp_path, "demo"),
        lifecycle_registry=lifecycle,
    )
    verdict = _admit(gate, horizon=24, target_stage="demo")
    assert verdict.allowed is True


def test_joint_rejected_when_manifest_not_joint(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    manifest = _joint_manifest(joint=False)
    verdict = _admit(gate, manifest=manifest, target_stage="research")
    assert verdict.allowed is False
    assert any("joint provenance mismatch" in r for r in verdict.reasons)


def test_joint_rejected_when_metadata_not_joint(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    metadata = _joint_metadata(joint=False)
    verdict = _admit(gate, metadata=metadata, target_stage="research")
    assert verdict.allowed is False
    assert any("joint provenance mismatch" in r for r in verdict.reasons)


def test_joint_rejected_when_horizon_not_covered(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    verdict = _admit(gate, horizon=48, target_stage="research")
    assert verdict.allowed is False
    assert any("horizon not covered" in r for r in verdict.reasons)


def test_joint_rejected_when_manifest_horizon_mismatch(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    manifest = _joint_manifest(horizon=12)
    verdict = _admit(gate, manifest=manifest, target_stage="research")
    assert verdict.allowed is False
    assert any("horizon mismatch" in r for r in verdict.reasons)


def test_joint_rejected_when_horizons_empty(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    metadata = _joint_metadata(horizons=[])
    verdict = _admit(gate, metadata=metadata, target_stage="research")
    assert verdict.allowed is False
    assert any("horizons" in r for r in verdict.reasons)


def test_joint_identity_chain_still_enforced(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    metadata = _joint_metadata()
    metadata["model_id"] = derive_model_id(SYMBOL, FIRST_HORIZON, "old_cfg")
    verdict = _admit(gate, metadata=metadata, target_stage="research")
    assert verdict.allowed is False
    assert any("artifact metadata model_id mismatch" in r for r in verdict.reasons)


def test_joint_fingerprint_membership_enforced(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    manifest = _joint_manifest(fp="e" * 64)
    verdict = _admit(gate, manifest=manifest, target_stage="research")
    assert verdict.allowed is False
    assert any(
        "artifact fingerprint not present in manifest" in r for r in verdict.reasons
    )


def test_joint_promotion_stage_still_enforced(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    verdict = _admit(gate, target_stage="demo")
    assert verdict.allowed is False
    assert any("promotion stage insufficient" in r for r in verdict.reasons)


def test_per_horizon_artifacts_unaffected(tmp_path) -> None:
    mid = derive_model_id(SYMBOL, 6, CFG)
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research", mid=mid))
    metadata = {
        "model_id": mid,
        "artifact_fingerprint": FP,
        "horizon": 6,
        "symbol": SYMBOL,
    }
    manifest = RunManifest(
        model_id=mid,
        symbol=SYMBOL,
        horizon=6,
        config_fingerprint=CFG,
        feature_schema_version=3,
        data={"count": 100},
        artifact_fingerprints={"model": FP},
        generated_at="2026-08-10T00:00:00+00:00",
        manifest_fingerprint="m" * 64,
    )
    verdict = _admit(
        gate, metadata=metadata, manifest=manifest, target_stage="research"
    )
    assert verdict.allowed is True
