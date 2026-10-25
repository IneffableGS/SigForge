"""Sprint 16 Commit 1: ensemble member validation against promotion + lifecycle."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer2_forecast.ensemble_governance import (
    EnsembleGovernanceRegistry,
    EnsembleMember,
    build_ensemble_snapshot,
    record_runtime_snapshot,
    snapshot_from_weights,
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
    # bound to the members' run manifests (HG-AUDIT-1025-01)
    for mid, stage, mfp in ((MID_A, "paper", "a" * 64), (MID_B, "research", "b" * 64)):
        registry.record(
            model_id=mid,
            from_stage=None,
            to_stage=stage,
            evidence_refs={},
            manifest_fingerprint=mfp,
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


def test_snapshot_from_weights_excludes_unpromoted_and_champion_constrained(
    tmp_path,
) -> None:
    promo = _promotion(tmp_path)
    lifecycle = _lifecycle(tmp_path)
    snapshot = snapshot_from_weights(
        {MID_A: 0.4, MID_B: 0.6},  # model_b top weight but only research
        manifests={MID_A: "a" * 64, MID_B: "b" * 64},
        config_fingerprint="cfg",
        weights_source="quality",
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
        target_stage="paper",
    )
    assert [m.model_id for m in snapshot.members] == [MID_A]
    assert [e["model_id"] for e in snapshot.excluded_members] == [MID_B]
    assert snapshot.champion_rejected_reason
    # champion (top weight) excluded -> no champion claimed
    assert all(m.role != "champion" for m in snapshot.members)


def test_snapshot_from_weights_without_validation_context_unchanged() -> None:
    snapshot = snapshot_from_weights(
        {MID_A: 0.7, MID_B: 0.3},
        manifests={MID_A: "a" * 64, MID_B: "b" * 64},
        config_fingerprint="cfg",
        weights_source="quality",
    )
    assert len(snapshot.members) == 2
    assert snapshot.excluded_members == ()
    assert snapshot.champion_rejected_reason == ""
    by_id = {m.model_id: m for m in snapshot.members}
    assert by_id[MID_A].role == "champion"


def test_record_runtime_snapshot_with_governance_context(tmp_path) -> None:
    from sigforge.core.config.settings import ForecastSettings, SigForgeSettings

    import hashlib

    from sigforge.core.canonical_json import canonical_json
    from sigforge.layer2_forecast.training.manifest import RunManifest, save_run_manifest

    settings = SigForgeSettings(
        symbols=["BTC/USDT"],
        forecast=ForecastSettings(
            default_horizon=6,
            prediction={"enabled": True, "artifact_dir": str(tmp_path / "models")},
        ),
    )
    # Artifacts on disk with their run manifests; promotions bind to those
    # manifests (HG-AUDIT-1025-01), so members are judged on what is served.
    models = tmp_path / "models"
    models.mkdir()
    promo = PromotionRegistry(tmp_path / "data" / "promotion" / "promotion_registry.db")
    for mid, horizon, stage in ((MID_A, 6, "paper"), (MID_B, 12, "research")):
        artifact = models / f"btc_usdt_h{horizon}.joblib"
        artifact.write_bytes(mid.encode())
        core = {"model_id": mid, "symbol": "BTC/USDT", "horizon": horizon, "config_fingerprint": "cfg",
                "feature_schema_version": 3, "data": {},
                "artifact_fingerprints": {"model": hashlib.sha256(artifact.read_bytes()).hexdigest()}}
        mfp = hashlib.sha256(canonical_json(core).encode("utf-8")).hexdigest()
        save_run_manifest(models, RunManifest(**core, generated_at="2026-10-25T00:00:00+00:00",
                                              manifest_fingerprint=mfp))
        promo.record(model_id=mid, from_stage=None, to_stage=stage, evidence_refs={},
                     manifest_fingerprint=mfp, promoted_by="test", human_approved=False)
    lifecycle = _lifecycle(tmp_path)
    snapshot = record_runtime_snapshot(
        settings=settings,
        data_dir=tmp_path / "profile_data",
        weights={MID_A: 0.7, MID_B: 0.3},
        config_dir="config/paper",
        promotion_registry=promo,
        lifecycle_registry=lifecycle,
    )
    assert snapshot is not None
    assert [m.model_id for m in snapshot.members] == [MID_A]
    assert [e["model_id"] for e in snapshot.excluded_members] == [MID_B]
    db = tmp_path / "profile_data" / "model_governance" / "ensemble_registry.db"
    assert db.exists()
    registry = EnsembleGovernanceRegistry(db)
    latest = registry.latest()
    assert latest is not None
    assert len(latest.excluded_members) == 1


def test_cli_ensemble_snapshot_with_target_stage_validates(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    _promotion(tmp_path)
    _lifecycle(tmp_path)
    rc = cli_main(
        [
            "admin",
            "ensemble-snapshot",
            "--model-weights",
            '{"model_a": 0.4, "model_b": 0.6}',
            "--weights-source",
            "quality",
            "--config-fingerprint",
            "cfg",
            "--manifests",
            '{"model_a": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "model_b": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}',
            "--target-stage",
            "paper",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert [m["model_id"] for m in payload["members"]] == ["model_a"]
    assert [e["model_id"] for e in payload["excluded_members"]] == ["model_b"]
    assert payload["champion_rejected_reason"]
