"""Sprint 6 Commit 1: model governance run manifest + artifact provenance."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.manifest import (
    artifact_fingerprint,
    build_run_manifest,
    config_fingerprint,
    data_provenance,
    load_run_manifests,
    model_id,
    save_run_manifest,
)


def _settings(feature_set: str = "extended"):
    return SimpleNamespace(
        forecast=SimpleNamespace(
            models=["heuristic", "ml-direction"],
            multi_horizon=SimpleNamespace(horizons=[6, 12, 24]),
            ensemble=SimpleNamespace(drop_fallback_duplicates=True, min_models=1),
            prediction=SimpleNamespace(
                feature_set=feature_set,
                calibrate=True,
                tune=False,
                min_train_samples=60,
            ),
        )
    )


def _bars(n: int = 5) -> list[OHLCVBar]:
    return [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.0 + i,
            volume=10.0,
        )
        for i in range(n)
    ]


def test_config_fingerprint_deterministic_and_sensitive_free() -> None:
    fp1 = config_fingerprint(_settings())
    fp2 = config_fingerprint(_settings())
    assert fp1 == fp2
    assert len(fp1) == 64
    assert "api" not in fp1 and "key" not in fp1
    assert config_fingerprint(_settings("ohlcv")) != fp1


def test_model_id_stable_and_sensitive_to_config() -> None:
    m1 = model_id("BTC/USDT", 12, config_fingerprint(_settings()))
    m2 = model_id("BTC/USDT", 12, config_fingerprint(_settings()))
    assert m1 == m2
    assert m1.startswith("model_")
    assert model_id("BTC/USDT", 12, config_fingerprint(_settings("ohlcv"))) != m1


def test_data_provenance() -> None:
    bars = _bars()
    prov = data_provenance(bars)
    assert prov["count"] == 5
    assert prov["first_ts"] == bars[0].timestamp
    assert prov["last_ts"] == bars[-1].timestamp
    assert data_provenance([]) == {"count": 0}


def test_artifact_fingerprint_deterministic(tmp_path) -> None:
    p = tmp_path / "model.joblib"
    p.write_bytes(b"payload")
    assert artifact_fingerprint(p) == artifact_fingerprint(p)
    assert len(artifact_fingerprint(p)) == 64


def test_manifest_fingerprint_excludes_generated_at(tmp_path) -> None:
    bars = _bars()
    artifact = tmp_path / "x.joblib"
    artifact.write_bytes(b"payload")
    m1 = build_run_manifest(
        symbol="BTC/USDT",
        horizon=12,
        settings=_settings(),
        bars=bars,
        artifact_paths={"model": artifact},
        generated_at="2026-08-09T00:00:00Z",
    )
    m2 = build_run_manifest(
        symbol="BTC/USDT",
        horizon=12,
        settings=_settings(),
        bars=bars,
        artifact_paths={"model": artifact},
        generated_at="2099-01-01T00:00:00Z",
    )
    assert m1.manifest_fingerprint == m2.manifest_fingerprint
    assert m1.generated_at != m2.generated_at


def test_save_and_load_run_manifests(tmp_path) -> None:
    bars = _bars()
    artifact = tmp_path / "artifacts" / "btc_usdt_h12.joblib"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"joblib")
    manifest = build_run_manifest(
        symbol="BTC/USDT",
        horizon=12,
        settings=_settings(),
        bars=bars,
        artifact_paths={"model": artifact},
    )
    path = save_run_manifest(artifact.parent, manifest)
    assert path.exists()
    loaded = load_run_manifests(artifact.parent)
    assert len(loaded) == 1
    assert loaded[0].model_id == manifest.model_id
    assert loaded[0].manifest_fingerprint == manifest.manifest_fingerprint


def test_save_artifact_metadata_extension_and_backward_compat(tmp_path) -> None:
    from sigforge.layer2_forecast.training.artifact import (
        load_artifact_metadata,
        save_artifact,
    )

    path = tmp_path / "model.joblib"
    save_artifact(path, model=object(), feature_names=["a"], metadata={"symbol": "BTC/USDT", "horizon": 12})
    meta = load_artifact_metadata(path)
    assert "model_id" not in meta  # backward compatible when no config fingerprint

    save_artifact(
        path,
        model=object(),
        feature_names=["a"],
        metadata={"symbol": "BTC/USDT", "horizon": 12},
        config_fingerprint="abc123",
        data_provenance={"count": 5},
    )
    meta2 = load_artifact_metadata(path)
    assert meta2["model_id"].startswith("model_")
    assert meta2["config_fingerprint"] == "abc123"
    assert meta2["data_provenance"] == {"count": 5}
    assert len(meta2["artifact_fingerprint"]) == 64
