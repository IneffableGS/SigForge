from __future__ import annotations

from typing import Any

from sigforge.application.factory import SigForgeApp
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.snapshot_guard import resolve_min_ohlcv_bars
from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig
from sigforge.layer2_forecast.walkforward import ForecastWalkForward
from sigforge.layer7_evolution.prediction_retrain import check_retrain_needed, run_auto_retrain_all_horizons
from sigforge.layer7_evolution.quality_monitor import observe_model_quality


async def train_forecast(
    app: SigForgeApp,
    symbol: str,
    *,
    horizon: int = 12,
    horizons: list[int] | None = None,
    bars_limit: int = 300,
    joint: bool = False,
) -> dict[str, Any]:
    from sigforge.application.factory import _feature_store_for
    from sigforge.layer2_forecast.training.derivative_history import prepare_backtest_derivatives
    from sigforge.layer2_forecast.training.multi_horizon_trainer import JointDirectionTrainer

    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol=symbol, ohlcv_limit=bars_limit),
        publish=False,
        require_min_bars=resolve_min_ohlcv_bars(app.settings),
    )
    pred = app.settings.forecast.prediction
    funding_rates = open_interest = None
    feature_set = pred.feature_set
    from sigforge.layer2_forecast.training.manifest import (
        config_fingerprint as manifest_config_fingerprint,
    )

    api_cfp = manifest_config_fingerprint(app.settings)
    if pred.fetch_funding_history and feature_set == "extended":
        store = _feature_store_for(app.settings, app.data_dir)
        funding_rates, open_interest = await prepare_backtest_derivatives(
            symbol,
            snapshot.ohlcv,
            timeframe=app.settings.default_timeframe,
            fetch=True,
            feature_store=store,
        )

    config = TrainConfig(
        horizon=horizon,
        config_fingerprint=api_cfp,
        backend=pred.backend,
        feature_set=feature_set,
        calibrate=pred.calibrate,
        tune=pred.tune,
        min_train_samples=pred.min_train_samples,
        purge_gap=pred.purge_gap,
        embargo_pct=pred.embargo_pct,
        graph_features=pred.graph_features_enabled,
    )
    train_horizons = horizons or app.settings.forecast.multi_horizon.horizons

    if joint:
        trainer = JointDirectionTrainer()
        result = trainer.train_joint(
            symbol,
            snapshot.ohlcv,
            train_horizons,
            config,
            artifact_dir=pred.artifact_dir,
            funding_rates=funding_rates,
            open_interest=open_interest,
        )
        from sigforge.layer2_forecast.training.manifest import (
            build_run_manifest,
            save_run_manifest,
        )

        joint_manifest = build_run_manifest(
            symbol=symbol,
            horizon=int(train_horizons[0]),
            settings=app.settings,
            bars=snapshot.ohlcv,
            artifact_paths={"model": result.artifact_path},
            extra_data={"joint": True},
        )
        save_run_manifest(pred.artifact_dir, joint_manifest)
        return {
            "mode": "joint",
            "symbol": result.symbol,
            "horizons": result.horizons,
            "artifact_path": result.artifact_path,
            "direction_accuracy": result.direction_accuracy,
            "brier_score": result.brier_score,
            "per_horizon_metrics": result.per_horizon_metrics,
        }

    trainer = DirectionTrainer()
    results = []
    for h in ([horizon] if not horizons else horizons):
        cfg = TrainConfig(
            horizon=h,
            config_fingerprint=api_cfp,
            backend=config.backend,
            feature_set=config.feature_set,
            calibrate=config.calibrate,
            tune=config.tune,
            min_train_samples=config.min_train_samples,
            purge_gap=config.purge_gap,
            embargo_pct=config.embargo_pct,
            graph_features=config.graph_features,
        )
        tr = trainer.train_walkforward(
            symbol,
            snapshot.ohlcv,
            cfg,
            artifact_dir=pred.artifact_dir,
            funding_rates=funding_rates,
            open_interest=open_interest,
        )
        results.append(tr)
    from sigforge.layer2_forecast.training.manifest import write_manifests_for_results

    write_manifests_for_results(
        results,
        bars=snapshot.ohlcv,
        settings=app.settings,
        artifact_dir=pred.artifact_dir,
    )
    return {
        "mode": "per_horizon",
        "results": [
            {
                "horizon": r.horizon,
                "artifact_path": r.artifact_path,
                "direction_accuracy": r.direction_accuracy,
                "brier_score": r.brier_score,
            }
            for r in results
        ],
    }


async def walkforward_forecast(
    app: SigForgeApp,
    symbol: str,
    *,
    horizon: int = 12,
    bars_limit: int = 200,
) -> dict[str, Any]:
    from sigforge.application.forecast_backtest import backtest_derivative_series

    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol=symbol, ohlcv_limit=bars_limit),
        publish=False,
        require_min_bars=resolve_min_ohlcv_bars(app.settings),
    )
    funding, oi = await backtest_derivative_series(app, symbol, snapshot.ohlcv)
    wf = ForecastWalkForward(app.forecast_engine)
    result = await wf.run(
        symbol,
        snapshot.ohlcv,
        horizon=horizon,
        funding_aligned=funding,
        oi_aligned=oi,
    )
    return {
        "symbol": result.symbol,
        "horizon": result.horizon,
        "evaluated": result.evaluated,
        "direction_accuracy": result.direction_accuracy,
        "mae_return_pct": result.mae_return_pct,
        "per_model": result.per_model,
    }


def forecast_quality(app: SigForgeApp, symbol: str = "all") -> dict[str, Any]:
    if app.forecast_store is None:
        return {"error": "no forecast store"}
    pred = app.settings.forecast.prediction
    rec = check_retrain_needed(
        app.forecast_store,
        min_evaluated=pred.retrain.min_evaluated,
        accuracy_threshold=pred.retrain.accuracy_threshold,
        brier_threshold=pred.retrain.brier_threshold,
    )
    observe_model_quality(
        app.forecast_store,
        app.metrics,
        min_evaluated=pred.retrain.min_evaluated,
        accuracy_threshold=pred.retrain.accuracy_threshold,
        brier_threshold=pred.retrain.brier_threshold,
        symbol=symbol,
    )
    return {
        "evaluated": rec.evaluated,
        "direction_accuracy": rec.direction_accuracy,
        "brier_score": rec.brier_score,
        "should_retrain": rec.should_retrain,
        "reason": rec.reason,
    }


async def retrain_forecast(app: SigForgeApp, symbol: str, *, bars_limit: int = 300) -> dict[str, Any]:
    if app.forecast_store is None:
        return {"error": "no forecast store"}
    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol=symbol, ohlcv_limit=bars_limit),
        publish=False,
        require_min_bars=resolve_min_ohlcv_bars(app.settings),
    )
    pred = app.settings.forecast.prediction
    horizons = pred.retrain.horizons or app.settings.forecast.multi_horizon.horizons
    result = run_auto_retrain_all_horizons(
        app.forecast_store,
        symbol,
        snapshot.ohlcv,
        horizons=horizons,
        artifact_dir=pred.artifact_dir,
        min_evaluated=pred.retrain.min_evaluated,
        accuracy_threshold=pred.retrain.accuracy_threshold,
        brier_threshold=pred.retrain.brier_threshold,
    )
    return {
        "trained": result.trained,
        "reason": result.reason,
        "artifacts": [r.artifact_path for r in result.train_results],
    }
