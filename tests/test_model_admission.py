"""Sprint 9 Commit 1: runtime ModelAdmissionGate (pure, fail-closed)."""

from __future__ import annotations

import pytest

from sigforge.layer2_forecast.admission import (
    ModelAdmissionGate,
    resolve_target_stage,
)
from sigforge.layer2_forecast.training.manifest import (
    RunManifest,
    model_id as derive_model_id,
)
from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
HORIZON = 6
CFG = "cfg_fingerprint_v1"
FP = "f" * 64


def _mid(*, symbol: str = SYMBOL, horizon: int = HORIZON, cfg: str = CFG) -> str:
    return derive_model_id(symbol, horizon, cfg)


def _metadata(
    *,
    mid: str | None = None,
    fp: str = FP,
    horizon: int = HORIZON,
    bootstrap: bool = False,
    bootstrap_source: str | None = None,
) -> dict:
    meta = {
        "model_id": mid if mid is not None else _mid(),
        "artifact_fingerprint": fp,
        "horizon": horizon,
        "symbol": SYMBOL,
    }
    if bootstrap:
        meta["bootstrap"] = True
        if bootstrap_source:
            meta["bootstrap_source"] = bootstrap_source
    return meta


def _manifest(
    *,
    mid: str | None = None,
    fp: str = FP,
    horizon: int = HORIZON,
) -> RunManifest:
    return RunManifest(
        model_id=mid if mid is not None else _mid(),
        symbol=SYMBOL,
        horizon=horizon,
        config_fingerprint=CFG,
        feature_schema_version=3,
        data={"count": 100},
        artifact_fingerprints={"model": fp},
        generated_at="2026-08-09T00:00:00+00:00",
        manifest_fingerprint="m" * 64,
    )


def _registry(tmp_path, stage: str) -> PromotionRegistry:
    registry = PromotionRegistry(tmp_path / "promo.db")
    registry.record(
        model_id=_mid(),
        from_stage=None,
        to_stage=stage,
        evidence_refs={},
        manifest_fingerprint="m" * 64,  # bound to _manifest() (HG-AUDIT-1025-01)
        promoted_by="test",
        human_approved=stage == "small_live",
    )
    return registry


def _admit(gate, *, metadata=None, manifest="__default__", target_stage="research", **kw):
    if manifest == "__default__":
        manifest = _manifest()
    return gate.admit(
        symbol=SYMBOL,
        horizon=HORIZON,
        config_fingerprint_value=CFG,
        artifact_metadata=metadata if metadata is not None else _metadata(),
        artifact_fingerprint=FP,
        manifest=manifest,
        target_stage=target_stage,
        **kw,
    )


def test_happy_path_allowed_at_research(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    verdict = _admit(gate, target_stage="research")
    assert verdict.allowed is True
    assert verdict.reasons == ()
    assert verdict.model_id == _mid()


def test_happy_path_allowed_at_demo_when_promoted(tmp_path) -> None:
    lifecycle = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    lifecycle.init(operator="test")
    gate = ModelAdmissionGate(
        registry=_registry(tmp_path, "demo"),
        lifecycle_registry=lifecycle,
    )
    verdict = _admit(gate, target_stage="demo")
    assert verdict.allowed is True


def test_lifecycle_registry_missing_fails_closed_at_demo(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "demo"))
    verdict = _admit(gate, target_stage="demo")
    assert verdict.allowed is False
    assert any("lifecycle registry unavailable" in r for r in verdict.reasons)


def test_lifecycle_not_required_below_demo(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    verdict = _admit(gate, target_stage="research")
    assert verdict.allowed is True


def test_suspended_model_blocked_at_demo(tmp_path) -> None:
    lifecycle = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    lifecycle.init(operator="test")
    lifecycle.record_event(
        _mid(), "SUSPENDED", reason="decay breach", operator="test"
    )
    gate = ModelAdmissionGate(
        registry=_registry(tmp_path, "demo"),
        lifecycle_registry=lifecycle,
    )
    verdict = _admit(gate, target_stage="demo")
    assert verdict.allowed is False
    assert any("lifecycle state: suspended" in r for r in verdict.reasons)


def test_revalidated_model_allowed_at_demo(tmp_path) -> None:
    lifecycle = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    lifecycle.init(operator="test")
    lifecycle.record_event(
        _mid(), "SUSPENDED", reason="decay breach", operator="test"
    )
    lifecycle.record_event(
        _mid(), "REVALIDATED", reason="passed", operator="test"
    )
    gate = ModelAdmissionGate(
        registry=_registry(tmp_path, "demo"),
        lifecycle_registry=lifecycle,
    )
    verdict = _admit(gate, target_stage="demo")
    assert verdict.allowed is True


def test_killed_model_blocked_even_at_research(tmp_path) -> None:
    lifecycle = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    lifecycle.init(operator="test")
    lifecycle.record_event(_mid(), "KILLED", reason="falsified", operator="test")
    gate = ModelAdmissionGate(
        registry=_registry(tmp_path, "research"),
        lifecycle_registry=lifecycle,
    )
    verdict = _admit(gate, target_stage="research")
    assert verdict.allowed is False
    assert any("killed" in r for r in verdict.reasons)


def test_suspended_model_blocked_even_at_research_when_lifecycle_present(tmp_path) -> None:
    lifecycle = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    lifecycle.init(operator="test")
    lifecycle.record_event(_mid(), "SUSPENDED", reason="decay", operator="test")
    gate = ModelAdmissionGate(
        registry=_registry(tmp_path, "research"),
        lifecycle_registry=lifecycle,
    )
    verdict = _admit(gate, target_stage="research")
    assert verdict.allowed is False
    assert any("suspended" in r for r in verdict.reasons)


def test_demoted_model_blocked_until_repromotion(tmp_path) -> None:
    lifecycle = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    lifecycle.init(operator="test")
    registry = PromotionRegistry(
        tmp_path / "data" / "promotion" / "promotion_registry.db"
    )
    registry.record(
        model_id=_mid(),
        from_stage=None,
        to_stage="small_live",
        evidence_refs={},
        manifest_fingerprint="m" * 64,  # bound to _manifest() (HG-AUDIT-1025-01)
        promoted_by="test",
        human_approved=True,
        now="2026-08-09T00:00:00+00:00",
    )
    demotion_ts = "2026-08-10T12:00:00+00:00"
    lifecycle.record_event(
        _mid(), "DEMOTED", reason="regression", operator="test", to_stage="backtest",
        created_at=demotion_ts,
    )
    gate = ModelAdmissionGate(registry=registry, lifecycle_registry=lifecycle)
    # demotion after promotion -> blocked even at research (no stage granted)
    verdict = _admit(gate, target_stage="research")
    assert verdict.allowed is False
    assert any("demoted" in r and "re-promotion required" in r for r in verdict.reasons)

    # re-promotion AFTER the demotion restores qualification
    repromo_ts = "2026-08-11T00:00:00+00:00"
    registry.record(
        model_id=_mid(),
        from_stage=None,
        to_stage="paper",
        evidence_refs={},
        manifest_fingerprint="m" * 64,  # bound to _manifest() (HG-AUDIT-1025-01)
        promoted_by="test",
        human_approved=False,
        now=repromo_ts,
    )
    verdict = _admit(gate, target_stage="research")
    assert verdict.allowed is True
    # but not beyond the re-promoted stage
    verdict = _admit(gate, target_stage="demo")
    assert verdict.allowed is False
    assert any("promotion stage insufficient" in r for r in verdict.reasons)


def test_unknown_target_stage_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    verdict = _admit(gate, target_stage="production")
    assert verdict.allowed is False
    assert any("unknown target stage" in r for r in verdict.reasons)


def test_registry_unavailable_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=None)
    verdict = _admit(gate, target_stage="research")
    assert verdict.allowed is False
    assert any("promotion registry unavailable" in r for r in verdict.reasons)


def test_no_promotion_record_fails_closed(tmp_path) -> None:
    registry = PromotionRegistry(tmp_path / "promo.db")  # empty
    gate = ModelAdmissionGate(registry=registry)
    verdict = _admit(gate, target_stage="research")
    assert verdict.allowed is False
    assert any("not promoted" in r for r in verdict.reasons)


def test_promotion_stage_insufficient_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    verdict = _admit(gate, target_stage="demo")
    assert verdict.allowed is False
    assert any("promotion stage insufficient" in r for r in verdict.reasons)


def test_manifest_missing_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    verdict = _admit(gate, manifest=None, target_stage="research")
    assert verdict.allowed is False
    assert any("manifest missing" in r for r in verdict.reasons)


def test_manifest_model_id_mismatch_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    manifest = _manifest(mid=_mid(horizon=12))
    verdict = _admit(gate, manifest=manifest, target_stage="research")
    assert verdict.allowed is False
    assert any("manifest model_id mismatch" in r for r in verdict.reasons)


def test_artifact_metadata_model_id_mismatch_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    # config drift: artifact trained under old config fingerprint
    metadata = _metadata(mid=_mid(cfg="old_cfg"))
    verdict = _admit(gate, metadata=metadata, target_stage="research")
    assert verdict.allowed is False
    assert any("artifact metadata model_id mismatch" in r for r in verdict.reasons)


def test_artifact_fingerprint_not_in_manifest_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    manifest = _manifest(fp="d" * 64)
    verdict = _admit(gate, manifest=manifest, target_stage="research")
    assert verdict.allowed is False
    assert any(
        "artifact fingerprint not present in manifest" in r for r in verdict.reasons
    )


def test_metadata_stored_fingerprint_mismatch_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    metadata = _metadata(fp="e" * 64)
    verdict = _admit(gate, metadata=metadata, target_stage="research")
    assert verdict.allowed is False
    assert any("artifact metadata fingerprint mismatch" in r for r in verdict.reasons)


def test_horizon_identity_mismatch_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    # default-horizon fallback case: artifact trained for h12, requested h6
    metadata = _metadata(mid=_mid(horizon=12), horizon=12)
    verdict = _admit(gate, metadata=metadata, target_stage="research")
    assert verdict.allowed is False
    assert any("horizon identity mismatch" in r for r in verdict.reasons)


def test_unknown_artifact_horizon_fails_closed(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    metadata = _metadata()
    del metadata["horizon"]
    verdict = _admit(gate, metadata=metadata, target_stage="research")
    assert verdict.allowed is False
    assert any("artifact horizon unknown" in r for r in verdict.reasons)


def test_bootstrap_allowed_for_research(tmp_path) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, "research"))
    metadata = _metadata(bootstrap=True)
    verdict = _admit(gate, metadata=metadata, target_stage="research")
    assert verdict.allowed is True


def test_bootstrap_backtest_requires_provenance(tmp_path) -> None:
    registry = _registry(tmp_path, "backtest")
    gate = ModelAdmissionGate(registry=registry)
    with_provenance = _metadata(bootstrap=True, bootstrap_source="synthetic_ohlcv")
    verdict = _admit(
        gate, metadata=with_provenance, target_stage="backtest"
    )
    assert verdict.allowed is True
    without_provenance = _metadata(bootstrap=True)
    verdict = _admit(
        gate, metadata=without_provenance, target_stage="backtest"
    )
    assert verdict.allowed is False
    assert any("bootstrap provenance missing" in r for r in verdict.reasons)


@pytest.mark.parametrize("stage", ["paper", "dry_run", "demo", "small_live"])
def test_bootstrap_blocked_above_backtest(tmp_path, stage: str) -> None:
    gate = ModelAdmissionGate(registry=_registry(tmp_path, stage))
    metadata = _metadata(bootstrap=True, bootstrap_source="synthetic_ohlcv")
    verdict = _admit(gate, metadata=metadata, target_stage=stage)
    assert verdict.allowed is False, stage
    assert any("bootstrap artifact not allowed" in r for r in verdict.reasons)


def test_verdict_to_dict_itemized() -> None:
    gate = ModelAdmissionGate(registry=None)
    verdict = _admit(gate, target_stage="demo")
    payload = verdict.to_dict()
    assert payload["allowed"] is False
    assert payload["target_stage"] == "demo"
    assert payload["reasons"]


def test_resolve_target_stage_explicit_override() -> None:
    assert resolve_target_stage(config_dir="config/small_live", explicit_stage="demo") == "demo"


def test_resolve_target_stage_profile_mapping() -> None:
    assert resolve_target_stage(config_dir="config/soak_demo") == "demo"
    assert resolve_target_stage(config_dir="config/small_live") == "small_live"
    assert resolve_target_stage(config_dir="config/paper") == "paper"


def test_resolve_target_stage_unknown_fails_closed() -> None:
    assert resolve_target_stage(config_dir="config") is None
    assert resolve_target_stage(config_dir=None, explicit_stage=None) is None
    assert resolve_target_stage(config_dir="config/soak_demo", explicit_stage="not_a_stage") is None
