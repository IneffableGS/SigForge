from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sigforge.layer2_forecast.training.calibrator import IsotonicCalibrator
from sigforge.layer2_forecast.training.manifest import (
    artifact_fingerprint,
    model_id,
)


@dataclass
class LoadedArtifact:
    model: Any
    feature_names: list[str]
    metadata: dict
    path: str = ""
    calibrator: IsotonicCalibrator | None = None


def artifact_path_for(artifact_dir: str | Path, symbol: str, *, horizon: int) -> Path:
    slug = symbol.replace("/", "_").lower()
    return Path(artifact_dir) / f"{slug}_h{horizon}.joblib"


def joint_artifact_path_for(artifact_dir: str | Path, symbol: str) -> Path:
    slug = symbol.replace("/", "_").lower()
    return Path(artifact_dir) / f"{slug}_joint.joblib"


def metadata_path_for(artifact_path: Path) -> Path:
    return artifact_path.with_suffix(".meta.json")


def save_artifact(
    path: str | Path,
    *,
    model: Any,
    feature_names: list[str],
    metadata: dict,
    calibrator: IsotonicCalibrator | None = None,
    config_fingerprint: str | None = None,
    data_provenance: dict | None = None,
) -> Path:
    import joblib

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "model": model,
        "feature_names": feature_names,
        "calibrator": calibrator,
        "metadata": {
            **metadata,
            "saved_at": datetime.now(UTC).isoformat(),
            "feature_schema_version": 3,
        },
    }
    joblib.dump(payload, target)
    fingerprint = artifact_fingerprint(target)
    meta_path = metadata_path_for(target)
    meta_metadata = dict(payload["metadata"])
    meta_metadata["artifact_fingerprint"] = fingerprint
    if config_fingerprint:
        symbol = str(metadata.get("symbol", ""))
        horizon = int(metadata.get("horizon", 0))
        meta_metadata["config_fingerprint"] = config_fingerprint
        meta_metadata["model_id"] = model_id(symbol, horizon, config_fingerprint)
    if data_provenance is not None:
        meta_metadata["data_provenance"] = data_provenance
    meta_path.write_text(
        json.dumps(meta_metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def load_artifact_metadata(path: str | Path) -> dict:
    meta_path = metadata_path_for(Path(path))
    if meta_path.exists():
        return dict(json.loads(meta_path.read_text(encoding="utf-8")))
    if not Path(path).exists():
        return {}
    import joblib

    payload = joblib.load(path)
    return dict(payload.get("metadata", {}))


def patch_artifact_metadata(path: str | Path, updates: dict) -> None:
    target = Path(path)
    meta = load_artifact_metadata(target)
    meta.update(updates)
    meta_path = metadata_path_for(target)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if target.exists():
        import joblib

        payload = joblib.load(target)
        payload["metadata"] = {**dict(payload.get("metadata", {})), **updates}
        joblib.dump(payload, target)


def load_artifact(path: str | Path) -> LoadedArtifact:
    import joblib

    payload = joblib.load(path)
    calibrator = payload.get("calibrator")
    return LoadedArtifact(
        model=payload["model"],
        feature_names=list(payload["feature_names"]),
        metadata=dict(payload.get("metadata", {})),
        path=str(path),
        calibrator=calibrator,
    )
