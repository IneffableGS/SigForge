from __future__ import annotations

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
                    from sigforge.layer2_forecast.training.artifact import patch_artifact_metadata

                    patch_artifact_metadata(
                        result.artifact_path,
                        {"bootstrap": True, "bootstrap_source": "synthetic_ohlcv"},
                    )
                    created.append(result.artifact_path)
            except Exception as exc:  # noqa: BLE001
                logger.warning("ml-direction bootstrap failed for %s h%s: %s", symbol, horizon, exc)
    if created:
        logger.info("bootstrapped %s ml-direction artifact(s) in %s", len(created), artifact_dir)
    return created
