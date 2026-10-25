"""Sprint 9: Runtime Model Admission & Deployment Control (read-only gate).

Single responsibility: decide whether ONE concrete artifact may be used by
the runtime for a requested (symbol, horizon) at a target promotion stage.

It consumes existing artifacts only:
  - artifact metadata (.meta.json) and manifest (Sprint 6),
  - promotion registry (Sprint 7/8).

It NEVER re-implements promotion evidence rules, Sprint 8 envelope binding,
Safety Gate, or live_preflight. Those layers own their own judgment.

Identity chain (fail-closed at any mismatch):

  requested (symbol, horizon)
    -> expected model_id (derived from current config fingerprint)
    -> artifact metadata model_id
    -> manifest model_id
    -> manifest artifact_fingerprints
    -> actual artifact fingerprint

Default-horizon fallback cannot bypass admission: the artifact's own horizon
is checked against the requested horizon, so a fallback to an older horizon
is BLOCKED instead of silently accepted.

Bootstrap policy (metadata.bootstrap=true):
  research -> ALLOW
  backtest -> ALLOW but explicit bootstrap provenance required
  paper / dry_run / demo / small_live -> BLOCK
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.layer2_forecast.training.manifest import (
    RunManifest,
    model_id as derive_model_id,
)
from sigforge.layer7_evolution.promotion.registry import PromotionRegistry
from sigforge.layer7_evolution.promotion.stages import PROMOTION_STAGES, STAGE_INDEX

from sigforge.layer2_forecast.lifecycle import (
    REQUIRE_LIFECYCLE_STAGES,
    STATE_ACTIVE,
    STATE_DEMOTED,
    STATE_KILLED,
    STATE_SUSPENDED,
)

# Bootstrap policy (admission-layer only; never mutates config).
BOOTSTRAP_ALLOWED_STAGES: tuple[str, ...] = ("research", "backtest")
BOOTSTRAP_PROVENANCE_FIELD = "bootstrap_source"

ARTIFACT_KIND_PER_HORIZON = "per_horizon"
ARTIFACT_KIND_JOINT = "joint"

# Unique, auditable profile(config_dir basename) -> target promotion stage.
# Unknown profiles resolve to None; callers must fail closed, never default
# a runtime profile to demo/small_live implicitly.
PROFILE_STAGE_MAPPING: dict[str, str] = {
    "research": "research",
    "backtest": "backtest",
    "paper": "paper",
    "dry_run": "dry_run",
    "demo": "demo",
    "soak_demo": "demo",
    "small_live": "small_live",
}


def resolve_target_stage(
    *,
    config_dir: str | Path | None = None,
    explicit_stage: str | None = None,
) -> str | None:
    """Resolve the runtime's target promotion stage (explicit wins; else profile map).

    Returns None when the stage cannot be uniquely/auditably determined -
    the caller must treat None as fail-closed (do not register/load).
    """
    stage = explicit_stage
    if stage is None and config_dir is not None:
        stage = PROFILE_STAGE_MAPPING.get(Path(config_dir).name)
    if stage is None or stage not in PROMOTION_STAGES:
        return None
    return stage


def runtime_target_stage(settings: Any, *, config_dir: str | Path | None = None) -> str | None:
    """Target stage for runtime admission.

    An explicit ``forecast.prediction.admission_stage`` in the loaded config
    wins (runbook section 4); otherwise the config_dir profile mapping applies.
    Accepts full settings or the ``forecast`` section. None means fail closed;
    an unknown explicit stage also resolves to None (never to a fallback).
    """
    forecast = getattr(settings, "forecast", settings)
    prediction = getattr(forecast, "prediction", None)
    explicit = getattr(prediction, "admission_stage", None) if prediction is not None else None
    return resolve_target_stage(config_dir=config_dir, explicit_stage=explicit)


def detect_artifact_kind(
    artifact_metadata: dict[str, Any],
    manifest: RunManifest | None,
) -> tuple[str, list[str]]:
    """Determine artifact_kind from metadata + manifest joint markers.

    joint is an independent multi-horizon identity: BOTH the artifact metadata
    and the manifest must declare joint=true; any mismatch is fail-closed.
    """
    meta_joint = bool(artifact_metadata.get("joint", False))
    manifest_joint = bool((manifest.data or {}).get("joint", False)) if manifest is not None else False
    if meta_joint != manifest_joint:
        return "unknown", ["joint provenance mismatch"]
    if meta_joint:
        return ARTIFACT_KIND_JOINT, []
    return ARTIFACT_KIND_PER_HORIZON, []


@dataclass(frozen=True)
class AdmissionVerdict:
    allowed: bool
    model_id: str
    symbol: str
    horizon: int
    target_stage: str
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "model_id": self.model_id,
            "symbol": self.symbol,
            "horizon": self.horizon,
            "target_stage": self.target_stage,
            "reasons": list(self.reasons),
        }


class ModelAdmissionGate:
    """Fail-closed admission for one artifact (identity chain + promotion + bootstrap)."""

    def __init__(
        self,
        *,
        registry: PromotionRegistry | None = None,
        lifecycle_registry: Any = None,
    ) -> None:
        self._registry = registry
        self._lifecycle_registry = lifecycle_registry

    def admit(
        self,
        *,
        symbol: str,
        horizon: int,
        config_fingerprint_value: str,
        artifact_metadata: dict[str, Any],
        artifact_fingerprint: str,
        manifest: RunManifest | None,
        target_stage: str,
        bootstrap_allowed_stages: tuple[str, ...] = BOOTSTRAP_ALLOWED_STAGES,
    ) -> AdmissionVerdict:
        reasons: list[str] = []
        if target_stage not in STAGE_INDEX:
            reasons.append(f"unknown target stage: {target_stage}")
        kind, kind_reasons = detect_artifact_kind(artifact_metadata, manifest)
        reasons.extend(kind_reasons)

        first_horizon: int | None = None
        joint_horizons: list[int] = []
        if kind == ARTIFACT_KIND_JOINT:
            raw_horizons = artifact_metadata.get("horizons")
            if not raw_horizons:
                reasons.append("joint artifact horizons missing or empty")
            else:
                joint_horizons = [int(h) for h in raw_horizons]
            raw_first = artifact_metadata.get("horizon")
            if raw_first is None:
                reasons.append("joint artifact first horizon missing")
            else:
                first_horizon = int(raw_first)
                if joint_horizons and first_horizon not in joint_horizons:
                    reasons.append("joint first horizon not in horizons")
            if manifest is not None and first_horizon is not None:
                if manifest.horizon != first_horizon:
                    reasons.append(
                        f"joint manifest horizon mismatch: {manifest.horizon} != "
                        f"{first_horizon}"
                    )

        expected_model_id = derive_model_id(
            symbol,
            first_horizon if kind == ARTIFACT_KIND_JOINT and first_horizon is not None else horizon,
            config_fingerprint_value,
        )

        # identity chain: artifact metadata model_id
        metadata_model_id = str(artifact_metadata.get("model_id") or "")
        if metadata_model_id != expected_model_id:
            reasons.append(
                "artifact metadata model_id mismatch: "
                f"{metadata_model_id} != {expected_model_id}"
            )

        # identity chain: manifest model_id + artifact fingerprint membership
        if manifest is None:
            reasons.append("manifest missing")
        else:
            if manifest.model_id != expected_model_id:
                reasons.append(
                    f"manifest model_id mismatch: {manifest.model_id} != "
                    f"{expected_model_id}"
                )
            manifest_fingerprints = set(
                str(v) for v in (manifest.artifact_fingerprints or {}).values()
            )
            if artifact_fingerprint not in manifest_fingerprints:
                reasons.append(
                    "artifact fingerprint not present in manifest artifact_fingerprints"
                )

        # identity chain: stored metadata fingerprint vs actual artifact
        stored_fingerprint = artifact_metadata.get("artifact_fingerprint")
        if stored_fingerprint and str(stored_fingerprint) != artifact_fingerprint:
            reasons.append(
                "artifact metadata fingerprint mismatch with actual artifact"
            )

        # horizon identity (default-horizon fallback cannot bypass this)
        if kind == ARTIFACT_KIND_JOINT:
            if joint_horizons and int(horizon) not in joint_horizons:
                reasons.append(
                    f"horizon not covered by joint artifact: requested h{horizon}"
                )
        else:
            metadata_horizon = artifact_metadata.get("horizon")
            if metadata_horizon is None:
                reasons.append("artifact horizon unknown (metadata missing horizon)")
            elif int(metadata_horizon) != int(horizon):
                reasons.append(
                    f"horizon identity mismatch: artifact h{metadata_horizon} != "
                    f"requested h{horizon}"
                )

        # promotion stage admission (promotion registry is the sole authority).
        # Bound to this run manifest: a retrain keeps the model_id but is a new
        # candidate and never inherits the earlier run's promotion (HG-AUDIT-1025-01).
        bound_manifest = manifest.manifest_fingerprint if manifest is not None else ""
        if self._registry is None:
            reasons.append("promotion registry unavailable (cannot verify stage)")
        else:
            current = self._registry.current_stage(
                expected_model_id, manifest_fingerprint=bound_manifest
            )
            if current is None:
                if self._registry.current_stage(expected_model_id) is not None:
                    reasons.append(
                        "model not promoted for this run manifest "
                        "(earlier runs' promotions are not inherited)"
                    )
                else:
                    reasons.append("model not promoted (no promotion record)")
            elif (
                target_stage in STAGE_INDEX
                and STAGE_INDEX[current] < STAGE_INDEX[target_stage]
            ):
                reasons.append(
                    f"promotion stage insufficient: {current} < {target_stage}"
                )

        # lifecycle state (Sprint 15/17): suspended/killed/demoted models are
        # BLOCKED even when promotion records allow the stage. demo/small_live
        # additionally require an explicitly initialized lifecycle registry
        # (fail-closed; never active by default).
        if self._lifecycle_registry is not None:
            state = self._lifecycle_registry.effective_state(expected_model_id)
            if state == STATE_KILLED:
                reasons.append("model lifecycle state: killed (permanent)")
            elif state == STATE_SUSPENDED:
                reasons.append("model lifecycle state: suspended (not active)")
            elif state == STATE_DEMOTED:
                demotion = self._lifecycle_registry.latest_demotion(
                    expected_model_id
                )
                latest_promoted_at = ""
                if self._registry is not None:
                    history = self._registry.history(
                        expected_model_id, manifest_fingerprint=bound_manifest
                    )
                    if history:
                        latest_promoted_at = history[-1].promoted_at
                if demotion is not None and demotion.created_at > latest_promoted_at:
                    reasons.append(
                        f"model demoted to {demotion.to_stage}; "
                        "re-promotion required"
                    )
        elif target_stage in REQUIRE_LIFECYCLE_STAGES:
            reasons.append(
                "lifecycle registry unavailable "
                "(fail-closed for demo/small_live; run model-lifecycle init)"
            )

        # bootstrap policy
        if artifact_metadata.get("bootstrap") is True:
            if target_stage not in bootstrap_allowed_stages:
                reasons.append(
                    f"bootstrap artifact not allowed for stage {target_stage}"
                )
            elif target_stage == "backtest" and not artifact_metadata.get(
                BOOTSTRAP_PROVENANCE_FIELD
            ):
                reasons.append(
                    "bootstrap provenance missing "
                    f"({BOOTSTRAP_PROVENANCE_FIELD} required for backtest)"
                )

        return AdmissionVerdict(
            allowed=not reasons,
            model_id=expected_model_id,
            symbol=symbol,
            horizon=int(horizon),
            target_stage=target_stage,
            reasons=tuple(reasons),
        )
