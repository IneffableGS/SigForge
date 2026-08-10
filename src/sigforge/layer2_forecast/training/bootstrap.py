from __future__ import annotations

import json
import logging
from pathlib import Path

from sigforge.core.config.settings import ForecastSettings, SigForgeSettings
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

logger = logging.getLogger(__name__)


def _synthetic_bars(count: int = 120) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    price = 100.0
    for i in range(count):
        price += 0.3 if i % 7 < 4 else -0.1
        ts = 1_700_000_000_000 + i * 3_600_000
        bars.append(
            OHLCVBar(
                timestamp=ts,
                open=price - 0.5,
                high=price + 1.0,
                low=price - 1.0,
                close=price,
                volume=50.0,
            )
        )
    return bars


def ml_artifacts_present(artifact_dir: str | Path) -> bool:
    path = Path(artifact_dir)
    return path.exists() and any(path.glob("*_h*.joblib"))


def ensure_ml_artifacts(
    settings: SigForgeSettings,
    *,
    symbols: list[str] | None = None,
) -> list[str]:
    """Train minimal ml-direction artifacts when none exist (offline bootstrap)."""
    pred = settings.forecast.prediction
    if not pred.enabled or not pred.bootstrap_if_missing:
        return []
    artifact_dir = Path(pred.artifact_dir)
    if ml_artifacts_present(artifact_dir):
        return []

    artifact_dir.mkdir(parents=True, exist_ok=True)
    syms = symbols or list(settings.symbols) or ["BTC/USDT"]
    trainer = DirectionTrainer()
    created: list[str] = []
    bars = _synthetic_bars()
    horizons = settings.forecast.multi_horizon.horizons or [settings.forecast.default_horizon]
    from sigforge.layer2_forecast.training.manifest import (
        config_fingerprint as manifest_config_fingerprint,
    )

    bootstrap_cfp = manifest_config_fingerprint(settings)

    for symbol in syms:
        for horizon in horizons:
            out = artifact_dir / f"{symbol.replace('/', '_')}_h{horizon}.joblib"
            if out.exists():
                continue
            try:
                result = trainer.train_walkforward(
                    symbol,
                    bars,
                    TrainConfig(
                        horizon=horizon,
                        config_fingerprint=bootstrap_cfp,
                        min_bars=40,
                        min_train_samples=min(pred.min_train_samples, 40),
                        step=6,
                        backend="sklearn",
                        feature_set="ohlcv",
                        calibrate=False,
                        tune=False,
                    ),
                    artifact_dir=str(artifact_dir),
                )
                if result.artifact_path:
                    from sigforge.layer2_forecast.training.artifact import (
                        load_artifact_metadata,
                        metadata_path_for,
                    )
                    from sigforge.layer2_forecast.training.manifest import (
                        artifact_fingerprint,
                        build_run_manifest,
                        model_id as manifest_model_id,
                        save_run_manifest,
                    )

                    cfp = bootstrap_cfp
                    # Rewrite ONLY the .meta.json (never the joblib): keeping the
                    # artifact bytes untouched makes the stored artifact_fingerprint
                    # stable and consistent with the admission identity chain.
                    meta = load_artifact_metadata(result.artifact_path)
                    meta.update(
                        {
                            "bootstrap": True,
                            "bootstrap_source": "synthetic_ohlcv",
                            "config_fingerprint": cfp,
                            "model_id": manifest_model_id(symbol, horizon, cfp),
                        }
                    )
                    actual_fp = artifact_fingerprint(result.artifact_path)
                    meta["artifact_fingerprint"] = actual_fp
                    metadata_path_for(Path(result.artifact_path)).write_text(
                        json.dumps(meta, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    # Deterministic bootstrap manifest: identity-complete and
                    # explicitly marked (never disguised as a normal artifact).
                    manifest = build_run_manifest(
                        symbol=symbol,
                        horizon=horizon,
                        settings=settings,
                        bars=bars,
                        artifact_paths={"model": result.artifact_path},
                        extra_data={
                            "bootstrap": True,
                            "bootstrap_source": "synthetic_ohlcv",
                        },
                    )
                    save_run_manifest(artifact_dir, manifest)
                    created.append(result.artifact_path)
            except Exception as exc:  # noqa: BLE001
                logger.warning("ml-direction bootstrap failed for %s h%s: %s", symbol, horizon, exc)
    if created:
        logger.info("bootstrapped %s ml-direction artifact(s) in %s", len(created), artifact_dir)
    return created
