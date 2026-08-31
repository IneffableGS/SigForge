"""Sprint 6 Commit 2: model governance wiring (train manifest, prediction +
alpha-report provenance, model-manifest CLI)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from sigforge.layer1_data.models import OHLCVBar, MarketSnapshot
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer2_forecast.training.manifest import (
    build_run_manifest,
    save_run_manifest,
    write_manifests_for_results,
)


def _settings(feature_set: str = "extended"):
    return SimpleNamespace(
        forecast=SimpleNamespace(
            models=["ml-direction"],
            multi_horizon=SimpleNamespace(horizons=[12]),
            ensemble=SimpleNamespace(drop_fallback_duplicates=True, min_models=1),
            prediction=SimpleNamespace(
                feature_set=feature_set,
                calibrate=True,
                tune=False,
                min_train_samples=60,
            ),
        )
    )


def _bars() -> list[OHLCVBar]:
    return [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.0 + i,
            volume=10.0,
        )
        for i in range(3)
    ]


def test_write_manifests_for_results(tmp_path) -> None:
    artifact = tmp_path / "artifacts" / "btc_usdt_h12.joblib"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"joblib")
    results = [
        SimpleNamespace(
            symbol="BTC/USDT",
            horizon=12,
            artifact_path=str(artifact),
        )
    ]
    manifests = write_manifests_for_results(
        results, bars=_bars(), settings=_settings(), artifact_dir=artifact.parent
    )
    assert len(manifests) == 1
    assert manifests[0].model_id.startswith("model_")
    from sigforge.layer2_forecast.training.manifest import load_run_manifests

    assert len(load_run_manifests(artifact.parent)) == 1


def test_prediction_model_outputs_carry_model_id() -> None:
    from sigforge.application.adapters.forecast_to_prediction import to_prediction

    fc = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("100"),
        forecast_return=0.01,
        confidence=0.6,
        volatility=0.02,
        risk_score=0.3,
        trend="up",
        horizon=12,
        model_ensemble={
            "ml-direction": {
                "forecast_return": 0.01,
                "details": {"model_id": "model_abc123"},
            }
        },
        direction_prob=0.65,
    )
    pred = to_prediction(fc, regime="trending")
    assert pred.model_outputs[0].details.get("model_id") == "model_abc123"


def test_ml_direction_predict_injects_artifact_model_id(monkeypatch, tmp_path) -> None:
    from sigforge.layer2_forecast.models import ml_direction as mdl
    from sigforge.layer2_forecast.training.artifact import LoadedArtifact

    class _StubModel:
        def predict_proba(self, vec):
            return [[0.4, 0.6]]

    artifact = LoadedArtifact(
        model=_StubModel(),
        feature_names=["f1"],
        metadata={
            "model_id": "model_from_artifact",
            "backend": "sklearn",
            "calibrated": False,
            "feature_set": "ohlcv",
        },
        path=str(tmp_path / "x.joblib"),
    )

    def _fake_resolve(self, symbol, horizon):
        self._artifact_model_id = "model_from_artifact"
        return artifact

    monkeypatch.setattr(mdl.MLDirectionForecastModel, "_resolve_artifact", _fake_resolve)
    monkeypatch.setattr(mdl, "build_ml_features", lambda *a, **k: {"volatility": 0.02})
    monkeypatch.setattr(mdl, "features_vector", lambda *a, **k: [[0.1]])

    model = mdl.MLDirectionForecastModel(artifact_dir=str(tmp_path))
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(),
    )
    forecast = __import__(
        "asyncio"
    ).new_event_loop().run_until_complete(model.predict(snap, horizon=12))
    assert forecast.details.get("model_id") == "model_from_artifact"


def test_alpha_report_carries_model_provenance() -> None:
    from sigforge.layer7_evolution.alpha.metrics import ALPHA_KINDS, LayerMetrics
    from sigforge.layer7_evolution.alpha.report import AlphaReport, report_to_dict

    report = AlphaReport(
        enabled=True,
        min_edge_bps=8.0,
        layers={kind: LayerMetrics(kind=kind) for kind in ALPHA_KINDS},
        signal_hit_rate=None,
        recent_rejections=[],
        model_provenance={
            "BTC/USDT": {
                "model_id": "model_abc",
                "config_fingerprint": "cfp",
            }
        },
    )
    payload = report_to_dict(report)
    assert payload["model_provenance"]["BTC/USDT"]["model_id"] == "model_abc"


def test_cli_model_manifest(tmp_path, capsys) -> None:
    from sigforge.cli import admin as admin_mod

    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True)
    artifact = artifact_dir / "btc_usdt_h12.joblib"
    artifact.write_bytes(b"joblib")
    manifest = build_run_manifest(
        symbol="BTC/USDT",
        horizon=12,
        settings=_settings(),
        bars=_bars(),
        artifact_paths={"model": artifact},
    )
    save_run_manifest(artifact_dir, manifest)

    rc = admin_mod.cmd_model_manifest(
        SimpleNamespace(
            config_dir="config",
            data_dir="data",
            artifact_dir=str(artifact_dir),
            json=True,
        )
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 1
    assert payload["manifests"][0]["model_id"].startswith("model_")
