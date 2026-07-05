from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer2_forecast.training.artifact import artifact_path_for, load_artifact_metadata
from sigforge.layer1_data.models import MarketSnapshot


@dataclass
class FeatureDriftReport:
    symbol: str
    horizon: int
    drift_score: float
    max_feature_drift: float
    flagged_features: list[str]
    alert: bool
    message: str = ""


def compute_feature_drift(
    snapshot: MarketSnapshot,
    *,
    artifact_dir: str = "data/models",
    horizon: int = 12,
    alert_threshold: float = 3.0,
) -> FeatureDriftReport | None:
    """Compare live feature z-scores to training means stored in artifact metadata."""
    path = artifact_path_for(artifact_dir, snapshot.symbol, horizon=horizon)
    if not path.exists():
        return None

    meta = load_artifact_metadata(path)
    train_means = meta.get("feature_means") or {}
    train_stds = meta.get("feature_stds") or {}
    if not train_means:
        return None

    from sigforge.layer2_forecast.training.snapshot_features import build_ml_features

    artifact_names = list(train_means.keys())
    feats = build_ml_features(snapshot, artifact_names, horizon=horizon)
    flagged: list[str] = []
    max_drift = 0.0
    for name in artifact_names:
        live = feats.get(name)
        mean = train_means.get(name)
        std = train_stds.get(name)
        if live is None or mean is None:
            continue
        std = float(std) if std and float(std) > 1e-9 else 1.0
        z = abs((float(live) - float(mean)) / std)
        max_drift = max(max_drift, z)
        if z >= alert_threshold:
            flagged.append(name)

    drift_score = max_drift / alert_threshold if alert_threshold else max_drift
    alert = bool(flagged)
    msg = f"{len(flagged)} features beyond {alert_threshold}σ" if alert else "within training band"
    return FeatureDriftReport(
        symbol=snapshot.symbol,
        horizon=horizon,
        drift_score=drift_score,
        max_feature_drift=max_drift,
        flagged_features=flagged,
        alert=alert,
        message=msg,
    )
