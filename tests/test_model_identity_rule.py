"""HG-AUDIT-1025-01: model identity covers training inputs only, and promotions
are bound to a run manifest (a retrain is a new candidate)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sigforge.core.canonical_json import canonical_json
from sigforge.core.config.settings import ForecastSettings, SigForgeSettings
from sigforge.layer2_forecast.admission import ModelAdmissionGate
from sigforge.layer2_forecast.training.manifest import (
    RunManifest,
    config_fingerprint,
    manifests_for_current_artifacts,
    model_id as derive_model_id,
    save_run_manifest,
)
from sigforge.layer7_evolution.promotion.gate import FileEvidenceProvider, validate_promotion
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

SYMBOL = "BTC/USDT"
HORIZON = 6
CFG = "cfg"
MID = derive_model_id(SYMBOL, HORIZON, CFG)


def _settings(**forecast) -> SigForgeSettings:
    return SigForgeSettings(forecast=ForecastSettings(**forecast))


def test_ensemble_membership_does_not_change_the_identity():
    base = _settings(models=["heuristic", "structural", "ml-direction", "kronos-small"])
    without_kronos = _settings(models=["heuristic", "structural", "ml-direction"])
    other_ensemble = _settings(ensemble={"min_models": 3, "drop_fallback_duplicates": False})
    assert config_fingerprint(base) == config_fingerprint(without_kronos) == config_fingerprint(other_ensemble)


def test_every_training_input_changes_the_identity():
    base = config_fingerprint(_settings())
    for change in (
        {"backend": "sklearn"},
        {"feature_set": "ohlcv"},
        {"calibrate": False},
        {"tune": True},
        {"min_train_samples": 61},
        {"purge_gap": 3},
        {"embargo_pct": 0.1},
        {"fetch_funding_history": False},
        {"graph_features_enabled": True},
    ):
        assert config_fingerprint(_settings(prediction=change)) != base, change
    assert config_fingerprint(_settings(multi_horizon={"horizons": [6]})) != base


def _manifest(mfp: str, artifact_fp: str) -> RunManifest:
    return RunManifest(
        model_id=MID, symbol=SYMBOL, horizon=HORIZON, config_fingerprint=CFG, feature_schema_version=3,
        data={"count": 1}, artifact_fingerprints={"model": artifact_fp},
        generated_at="2026-10-25T00:00:00+00:00", manifest_fingerprint=mfp,
    )


def _promote(registry: PromotionRegistry, mfp: str, stage: str = "research") -> None:
    registry.record(model_id=MID, from_stage=None, to_stage=stage, evidence_refs={},
                    manifest_fingerprint=mfp, promoted_by="test", human_approved=False)


def _admit(gate: ModelAdmissionGate, manifest: RunManifest, artifact_fp: str):
    return gate.admit(
        symbol=SYMBOL, horizon=HORIZON, config_fingerprint_value=CFG,
        artifact_metadata={"model_id": MID, "artifact_fingerprint": artifact_fp, "horizon": HORIZON},
        artifact_fingerprint=artifact_fp, manifest=manifest, target_stage="research",
    )


def test_a_retrain_does_not_inherit_the_earlier_runs_promotion(tmp_path):
    registry = PromotionRegistry(tmp_path / "promo.db")
    _promote(registry, "first-run")
    gate = ModelAdmissionGate(registry=registry)

    assert _admit(gate, _manifest("first-run", "a" * 64), "a" * 64).allowed is True
    retrained = _admit(gate, _manifest("second-run", "b" * 64), "b" * 64)
    assert retrained.allowed is False
    assert any("not promoted for this run manifest" in r for r in retrained.reasons)

    _promote(registry, "second-run")
    assert _admit(gate, _manifest("second-run", "b" * 64), "b" * 64).allowed is True


def _write(evidence_dir: Path, name: str, mfp: str) -> None:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    (evidence_dir / f"run_manifest-{name}.json").write_text(
        json.dumps({"model_id": MID, "manifest_fingerprint": mfp}), encoding="utf-8")


def test_promotion_needs_an_explicit_manifest_when_the_model_has_several_runs(tmp_path):
    provider = FileEvidenceProvider(tmp_path)
    _write(tmp_path, "1", "first-run")
    assert provider.manifest(MID)["manifest_fingerprint"] == "first-run"
    _write(tmp_path, "2", "second-run")
    assert provider.manifest(MID) is None  # ambiguous
    assert provider.manifest(MID, "second-run")["manifest_fingerprint"] == "second-run"
    assert provider.manifest(MID, "unknown") is None

    registry = PromotionRegistry(tmp_path / "promo.db")
    ambiguous = validate_promotion(MID, "research", registry=registry, evidence_provider=provider)
    assert ambiguous.allowed is False
    assert any("ambiguous" in r for r in ambiguous.reasons)


def test_stage_order_is_tracked_per_run_manifest(tmp_path):
    provider = FileEvidenceProvider(tmp_path)
    _write(tmp_path, "1", "first-run")
    _write(tmp_path, "2", "second-run")
    registry = PromotionRegistry(tmp_path / "promo.db")
    _promote(registry, "first-run", stage="research")

    # The retrain starts at research although the model_id already holds research.
    verdict = validate_promotion(MID, "research", registry=registry, evidence_provider=provider,
                                 manifest_fingerprint="second-run")
    assert verdict.allowed is True and verdict.from_stage is None
    assert registry.current_stage(MID, manifest_fingerprint="second-run") is None
    assert registry.current_stage(MID, manifest_fingerprint="first-run") == "research"


def _save_valid(directory: Path, artifact_fp: str) -> str:
    """Save a manifest with a self-consistent fingerprint (load_run_manifests verifies it)."""
    core = {k: v for k, v in _manifest("", artifact_fp).to_dict().items()
            if k not in ("generated_at", "manifest_fingerprint")}
    mfp = hashlib.sha256(canonical_json(core).encode("utf-8")).hexdigest()
    save_run_manifest(directory, RunManifest(**{**_manifest("", artifact_fp).to_dict(), "manifest_fingerprint": mfp}))
    return mfp


def test_current_manifest_is_the_one_listing_the_artifact_on_disk(tmp_path):
    (tmp_path / "btc_usdt_h6.joblib").write_bytes(b"current-artifact")
    _save_valid(tmp_path, "0" * 64)  # an earlier run of the same model_id
    current = _save_valid(tmp_path, hashlib.sha256(b"current-artifact").hexdigest())
    assert manifests_for_current_artifacts(tmp_path) == {MID: current}
