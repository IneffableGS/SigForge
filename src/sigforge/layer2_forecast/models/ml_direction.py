from __future__ import annotations

import asyncio
import logging
import math
import threading
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import RawForecast
from sigforge.layer2_forecast.training.artifact import (
    artifact_path_for,
    joint_artifact_path_for,
    load_artifact,
    load_artifact_metadata,
)
from sigforge.layer2_forecast.training.ohlcv_features import features_vector
from sigforge.layer2_forecast.training.snapshot_features import (
    METADATA_FEATURE_MODE,
    build_ml_features,
)

logger = logging.getLogger(__name__)

# predict runs in a worker thread; one at a time keeps the per-instance cache
# and last-admission state consistent, as when it ran inline on the loop.
_PREDICT_LOCK = threading.Lock()


class MLDirectionForecastModel:
    """Direction classifier loaded from trained artifacts (per symbol + horizon)."""

    model_id = "ml-direction"

    def __init__(
        self,
        artifact_path: str | Path | None = None,
        *,
        artifact_dir: str | Path | None = None,
        default_horizon: int = 12,
        admission_gate: Any = None,
        config_fingerprint_value: str = "",
        target_stage: str = "",
        admission_receipt_dir: str | Path | None = None,
    ) -> None:
        if artifact_path is None and artifact_dir is None:
            raise ValueError("artifact_path or artifact_dir required")
        self._artifact_path = Path(artifact_path) if artifact_path else None
        self._artifact_dir = Path(artifact_dir) if artifact_dir else None
        self._default_horizon = default_horizon
        self._cache: dict[str, object] = {}
        self._artifact_model_id: str | None = None
        self._admission_gate = admission_gate
        self._config_fingerprint_value = config_fingerprint_value
        self._target_stage = target_stage
        self._last_admission = None
        self._last_receipt_error: str | None = None
        self._last_artifact_fingerprint = ""
        self._last_manifest_fingerprint = ""
        self._admission_receipt_dir = (
            Path(admission_receipt_dir) if admission_receipt_dir is not None else None
        )
        self._receipted: set[tuple[str, str, bool]] = set()
        if admission_gate is not None and (
            not config_fingerprint_value or not target_stage
        ):
            raise ValueError(
                "admission requires config_fingerprint_value and target_stage"
            )

    @property
    def admission_enabled(self) -> bool:
        return self._admission_gate is not None

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        # Artifact load, admission hashing and inference are blocking: keep
        # them off the event loop (concurrent analyses share it).
        return await asyncio.to_thread(self._predict_locked, snapshot, horizon)

    def _predict_locked(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        with _PREDICT_LOCK:
            return self._predict_sync(snapshot, horizon)

    def _predict_sync(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        if not snapshot.ohlcv:
            return RawForecast(
                forecast_price=Decimal("0"),
                forecast_return=0.0,
                confidence=0.0,
                volatility=0.0,
                risk_score=0.5,
                trend="flat",
                horizon=horizon,
                model_id=self.model_id,
                details={"reason": "no_ohlcv", "engine": "ml-direction"},
            )

        artifact = self._resolve_artifact(snapshot.symbol, horizon)
        if artifact is None:
            return RawForecast(
                forecast_price=Decimal("0"),
                forecast_return=0.0,
                confidence=0.0,
                volatility=0.0,
                risk_score=0.5,
                trend="flat",
                horizon=horizon,
                model_id=self.model_id,
                details={"reason": "no_artifact", "engine": "ml-direction"},
            )

        feats = build_ml_features(snapshot, artifact.feature_names, horizon=horizon)
        vec = [features_vector(feats, artifact.feature_names)]
        proba = artifact.model.predict_proba(vec)[0]
        direction_prob = float(proba[1]) if len(proba) > 1 else float(proba[0])

        last = snapshot.ohlcv[-1].close
        vol = feats.get("volatility", 0.01) or 0.01
        forecast_return = max(min((direction_prob - 0.5) * 2.0 * vol * math.sqrt(horizon), 0.15), -0.15)
        forecast_price = Decimal(str(last * (1 + forecast_return)))

        if direction_prob > 0.55:
            trend = "up"
        elif direction_prob < 0.45:
            trend = "down"
        else:
            trend = "flat"

        confidence = min(abs(direction_prob - 0.5) * 2.0, 1.0)
        p50 = last * (1 + forecast_return)
        band = last * vol * math.sqrt(horizon)
        details = {
            "engine": "ml-direction",
            "backend": artifact.metadata.get("backend", "sklearn"),
            "artifact": str(artifact.path),
            "calibrated": artifact.metadata.get("calibrated", False),
            "brier_score": artifact.metadata.get("brier_score"),
            "feature_set": artifact.metadata.get("feature_set", "ohlcv"),
            "derivative_feature_mode": snapshot.metadata.get(METADATA_FEATURE_MODE, "unknown"),
            "joint": artifact.metadata.get("joint", False),
        }
        if self._artifact_model_id:
            # Sprint 6: traceable model provenance in the prediction payload.
            details["model_id"] = self._artifact_model_id

        return RawForecast(
            forecast_price=forecast_price,
            forecast_return=forecast_return,
            confidence=confidence,
            volatility=vol,
            risk_score=min(vol * 10, 1.0),
            trend=trend,
            horizon=horizon,
            model_id=self.model_id,
            direction_prob=direction_prob,
            quantiles={"p10": p50 - band, "p50": p50, "p90": p50 + band},
            forecast_path=[last * (1 + forecast_return * (k / horizon)) for k in range(1, horizon + 1)],
            details=details,
        )

    def _resolve_artifact(self, symbol: str, horizon: int):
        cache_key = f"{symbol}:{horizon}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        path = self._artifact_path
        if path is None and self._artifact_dir is not None:
            joint = joint_artifact_path_for(self._artifact_dir, symbol)
            if joint.exists() and _joint_covers_horizon(joint, horizon):
                path = joint
            else:
                candidate = artifact_path_for(self._artifact_dir, symbol, horizon=horizon)
                if candidate.exists():
                    path = candidate
                elif horizon != self._default_horizon:
                    fallback = artifact_path_for(self._artifact_dir, symbol, horizon=self._default_horizon)
                    path = fallback if fallback.exists() else None
                else:
                    path = None

        if path is None or not Path(path).exists():
            self._cache[cache_key] = None
            return None

        if self._admission_gate is not None:
            verdict = self._admission_check(symbol, horizon, path)
            self._last_admission = verdict
            if self._admission_receipt_dir is not None:
                self._write_admission_receipt(verdict)
            if not verdict.allowed:
                # fail-closed: no load, no implicit fallback to another artifact
                self._cache[cache_key] = None
                return None

        loaded = load_artifact(path)
        self._artifact_model_id = (loaded.metadata or {}).get("model_id")
        self._cache[cache_key] = loaded
        return loaded

    def _admission_check(self, symbol: str, horizon: int, path: Path):
        """Sprint 9: identity-chain admission before loading (read-only)."""
        from sigforge.layer2_forecast.training.manifest import (
            artifact_fingerprint,
            load_run_manifests,
            select_manifest_for_artifact,
        )

        metadata = load_artifact_metadata(path)
        actual_fingerprint = artifact_fingerprint(path)
        self._last_artifact_fingerprint = actual_fingerprint
        manifest = None
        if self._artifact_dir is not None:
            metadata_horizon = int(metadata.get("horizon", horizon))
            manifest = select_manifest_for_artifact(
                load_run_manifests(self._artifact_dir),
                symbol=symbol,
                horizon=metadata_horizon,
                artifact_fingerprint=actual_fingerprint,
            )
        self._last_manifest_fingerprint = (
            manifest.manifest_fingerprint if manifest is not None else ""
        )
        return self._admission_gate.admit(
            symbol=symbol,
            horizon=horizon,
            config_fingerprint_value=self._config_fingerprint_value,
            artifact_metadata=metadata,
            artifact_fingerprint=actual_fingerprint,
            manifest=manifest,
            target_stage=self._target_stage,
        )

    def _write_admission_receipt(self, verdict) -> None:
        """Persist an audit receipt (throttled; failure never bypasses verdict)."""
        key = (
            self._last_artifact_fingerprint,
            verdict.target_stage,
            verdict.allowed,
        )
        if key in self._receipted:
            return
        self._receipted.add(key)
        try:
            from sigforge.layer2_forecast.admission_receipt import (
                AdmissionReceiptRegistry,
            )

            gate = self._admission_gate
            promotion = getattr(gate, "_registry", None)
            lifecycle = getattr(gate, "_lifecycle_registry", None)
            effective = (
                promotion.current_stage(
                    verdict.model_id, manifest_fingerprint=self._last_manifest_fingerprint
                )
                if promotion is not None
                else None
            )
            state = (
                lifecycle.effective_state(verdict.model_id)
                if lifecycle is not None
                else "unknown"
            )
            registry = AdmissionReceiptRegistry(self._admission_receipt_dir)
            registry.record(
                model_id=verdict.model_id,
                artifact_fingerprint=self._last_artifact_fingerprint,
                manifest_fingerprint=self._last_manifest_fingerprint,
                target_stage=verdict.target_stage,
                effective_stage=effective or "",
                lifecycle_state=state,
                allowed=verdict.allowed,
            )
            self._last_receipt_error = None
        except Exception as exc:  # noqa: BLE001 - audit failure is non-bypassing
            self._last_receipt_error = str(exc)
            logger.warning(
                "admission receipt write failed (verdict unchanged): %s", exc
            )


def _joint_covers_horizon(joint_path: Path, horizon: int) -> bool:
    """Read-only check: does the joint artifact declare coverage of horizon?"""
    try:
        metadata = load_artifact_metadata(joint_path)
    except Exception:  # noqa: BLE001 - unreadable joint metadata => not preferred
        return False
    if metadata.get("joint") is not True:
        return False
    horizons = metadata.get("horizons")
    if isinstance(horizons, (list, tuple)) and horizons:
        return int(horizon) in {int(h) for h in horizons}
    declared = metadata.get("horizon")
    return declared is not None and int(declared) == int(horizon)
