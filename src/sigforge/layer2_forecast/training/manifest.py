"""Sprint 6 Commit 1: model governance / research reproducibility manifest.

Deterministic fingerprints for config, artifacts and training data, plus a
reproducible run manifest. ``manifest_fingerprint`` excludes ``generated_at``
so identical inputs always produce the identical fingerprint.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sigforge.core.canonical_json import canonical_json



def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# Bumped whenever the training procedure changes what an identical config produces.
# 2: labels purged by at least the horizon (CHG-2026-10-005) and the identity rule
#    of HG-AUDIT-1025-01 (fingerprint = training inputs only).
TRAINING_PROTOCOL_VERSION = 2

# Prediction settings that change the trained artifact.
_TRAINING_FIELDS = (
    "backend",
    "feature_set",
    "calibrate",
    "tune",
    "min_train_samples",
    "purge_gap",
    "embargo_pct",
    "fetch_funding_history",
    "graph_features_enabled",
)


def config_fingerprint(settings: Any) -> str:
    """Deterministic sha256 of the config that determines an ml-direction training run.

    Only training inputs belong here (HG-AUDIT-1025-01): which other models sit
    in the default ensemble, or how the ensemble combines them, does not change
    the trained artifact, so it must not change the model identity either.
    """
    forecast = getattr(settings, "forecast", None)
    if forecast is None:
        return ""
    prediction = getattr(forecast, "prediction", None)
    subset = {
        "training_protocol": TRAINING_PROTOCOL_VERSION,
        "horizons": list(
            getattr(getattr(forecast, "multi_horizon", None), "horizons", None) or []
        ),
        **{
            name: getattr(prediction, name, None) if prediction else None
            for name in _TRAINING_FIELDS
        },
    }
    return _sha256_text(canonical_json(subset))


def data_provenance(bars: list[Any]) -> dict[str, Any]:
    if not bars:
        return {"count": 0}
    return {
        "count": len(bars),
        "first_ts": getattr(bars[0], "timestamp", None),
        "last_ts": getattr(bars[-1], "timestamp", None),
    }


def artifact_fingerprint(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def model_id(symbol: str, horizon: int, config_fingerprint_value: str) -> str:
    core = {
        "symbol": symbol,
        "horizon": int(horizon),
        "config_fingerprint": config_fingerprint_value,
    }
    return f"model_{_sha256_text(canonical_json(core))[:16]}"


@dataclass(frozen=True)
class RunManifest:
    model_id: str
    symbol: str
    horizon: int
    config_fingerprint: str
    feature_schema_version: int
    data: dict[str, Any]
    artifact_fingerprints: dict[str, str]
    generated_at: str
    manifest_fingerprint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "symbol": self.symbol,
            "horizon": self.horizon,
            "config_fingerprint": self.config_fingerprint,
            "feature_schema_version": self.feature_schema_version,
            "data": self.data,
            "artifact_fingerprints": self.artifact_fingerprints,
            "generated_at": self.generated_at,
            "manifest_fingerprint": self.manifest_fingerprint,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "RunManifest":
        return cls(
            model_id=str(payload["model_id"]),
            symbol=str(payload["symbol"]),
            horizon=int(payload["horizon"]),
            config_fingerprint=str(payload["config_fingerprint"]),
            feature_schema_version=int(payload["feature_schema_version"]),
            data=dict(payload.get("data") or {}),
            artifact_fingerprints=dict(payload.get("artifact_fingerprints") or {}),
            generated_at=str(payload["generated_at"]),
            manifest_fingerprint=str(payload["manifest_fingerprint"]),
        )


def build_run_manifest(
    *,
    symbol: str,
    horizon: int,
    settings: Any,
    bars: list[Any],
    artifact_paths: dict[str, str | Path],
    feature_schema_version: int = 3,
    generated_at: str | None = None,
    extra_data: dict[str, Any] | None = None,
    config_fingerprint_override: str | None = None,
) -> RunManifest:
    """Deterministic run manifest (generated_at excluded from fingerprint)."""
    cfp = (
        config_fingerprint_override
        if config_fingerprint_override is not None
        else config_fingerprint(settings)
    )
    mid = model_id(symbol, horizon, cfp)
    data = {**data_provenance(bars), **(extra_data or {})}
    core = {
        "model_id": mid,
        "symbol": symbol,
        "horizon": int(horizon),
        "config_fingerprint": cfp,
        "feature_schema_version": feature_schema_version,
        "data": data,
        "artifact_fingerprints": {
            name: artifact_fingerprint(path) for name, path in artifact_paths.items()
        },
    }
    mfp = _sha256_text(canonical_json(core))
    return RunManifest(
        model_id=mid,
        symbol=symbol,
        horizon=int(horizon),
        config_fingerprint=cfp,
        feature_schema_version=feature_schema_version,
        data=data,
        artifact_fingerprints=core["artifact_fingerprints"],
        generated_at=generated_at or datetime.now(timezone.utc).isoformat(),
        manifest_fingerprint=mfp,
    )


def save_run_manifest(artifact_dir: str | Path, manifest: RunManifest) -> Path:
    artifact_dir = Path(artifact_dir)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    path = artifact_dir / f"run_manifest-{manifest.manifest_fingerprint[:12]}.json"
    path.write_text(
        json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def load_run_manifests(artifact_dir: str | Path) -> list[RunManifest]:
    """Read-only load of run manifests; fingerprint is validated on load."""
    out: list[RunManifest] = []
    for path in sorted(Path(artifact_dir).glob("run_manifest-*.json"), reverse=True):
        try:
            manifest = RunManifest.from_dict(json.loads(path.read_text(encoding="utf-8")))
            core = {
                "model_id": manifest.model_id,
                "symbol": manifest.symbol,
                "horizon": manifest.horizon,
                "config_fingerprint": manifest.config_fingerprint,
                "feature_schema_version": manifest.feature_schema_version,
                "data": manifest.data,
                "artifact_fingerprints": manifest.artifact_fingerprints,
            }
            if _sha256_text(canonical_json(core)) != manifest.manifest_fingerprint:
                continue
            out.append(manifest)
        except Exception:  # noqa: BLE001 - skip unreadable/invalid manifests
            continue
    return out


def select_manifest_for_artifact(
    manifests: list[RunManifest],
    *,
    symbol: str,
    horizon: int,
    artifact_fingerprint: str,
) -> RunManifest | None:
    """The manifest that lists this artifact, among those for symbol + horizon.

    A retrain keeps the model_id, so earlier runs' manifests for the same model stay
    on disk and their file order (content hash) says nothing about recency. When no
    manifest lists the artifact the first match is returned, so the admission gate
    still reports the fingerprint mismatch.
    """
    matches = [m for m in manifests if m.symbol == symbol and m.horizon == horizon]
    for manifest in matches:
        if artifact_fingerprint in (manifest.artifact_fingerprints or {}).values():
            return manifest
    return matches[0] if matches else None


def write_manifests_for_results(
    results: list[Any],
    *,
    bars: list[Any],
    settings: Any,
    artifact_dir: str | Path,
    config_fingerprint_override: str | None = None,
) -> list[RunManifest]:
    """Write one deterministic run manifest per trained artifact result."""
    written: list[RunManifest] = []
    for result in results:
        path = getattr(result, "artifact_path", None)
        if not path:
            continue
        manifest = build_run_manifest(
            symbol=str(result.symbol),
            horizon=int(getattr(result, "horizon", 0)),
            settings=settings,
            bars=bars,
            artifact_paths={"model": path},
            config_fingerprint_override=config_fingerprint_override,
        )
        save_run_manifest(artifact_dir, manifest)
        written.append(manifest)
    return written


def manifests_for_current_artifacts(artifact_dir: str | Path) -> dict[str, str]:
    """model_id -> fingerprint of the manifest that lists the artifact now on disk.

    A model_id can have several manifests (earlier runs stay on disk); only the
    one naming the current ``*_h*.joblib`` file's hash describes what is served.
    """
    artifact_dir = Path(artifact_dir)
    manifests = load_run_manifests(artifact_dir)
    on_disk = {artifact_fingerprint(p) for p in artifact_dir.glob("*_h*.joblib")}
    return {
        m.model_id: m.manifest_fingerprint
        for m in manifests
        if on_disk & set((m.artifact_fingerprints or {}).values())
    }
