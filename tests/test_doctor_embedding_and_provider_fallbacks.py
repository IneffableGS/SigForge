"""P1/P2 fixes from audit section 四、问题优先级."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.core.config.settings import ForecastSettings, SigForgeSettings
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.core.config.settings import Chronos2Settings
from sigforge.layer2_forecast.regime_router import RegimeRouter
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer2_forecast.registry_report import (
    build_forecast_engine_for_doctor,
    forecast_registry_status,
    probe_forecast_runtime,
)


def _bars(n: int = 40) -> list[OHLCVBar]:
    return [
        OHLCVBar(
            timestamp=1_700_000_000_000 + i * 3_600_000,
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.5,
            volume=10.0,
        )
        for i in range(n)
    ]


def test_ml_direction_missing_artifact_reported(tmp_path: Path):
    settings = SigForgeSettings(
        forecast=ForecastSettings(
            prediction={"enabled": True, "artifact_dir": str(tmp_path / "models")},
        )
    )
    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    report = forecast_registry_status(settings.forecast, engine)
    assert "ml-direction" in report["missing"]
    assert report["ml_direction"]["artifact_count"] == 0
    assert report["models"]["ml-direction"]["status"] == "missing_artifact"


def test_data_providers_cryptoquant_without_key():
    from sigforge.layer1_data.sources.registry import data_providers_status

    settings = SigForgeSettings()
    status = data_providers_status(settings, cryptoquant_api_key="")
    assert status["cryptoquant"]["status"] == "enabled_no_key"
    assert status["cryptoquant"]["active"] is False


def test_stale_event_risk_regime_falls_back_to_default_models():
    router = RegimeRouter(config_dir=Path("config"))
    available = ["heuristic", "structural", "ml-direction", "macro-timesfm", "kronos-small"]
    picked = router.models_for("event_risk", available=available)
    # Node 2: event_risk is out of the regime space; mapping falls back to default.
    assert "kronos-small" not in picked
    assert "structural" in picked
    assert "heuristic" in picked


@pytest.mark.asyncio
async def test_probe_forecast_runtime_marks_heuristic_ok():
    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    runtime = await probe_forecast_runtime(engine)
    assert runtime["heuristic"]["status"] == "ok"


def test_legacy_chronos_id_is_not_registered():
    """Unknown legacy id 'chronos' must not register (use chronos-2 or kronos-small)."""
    engine = ForecastEngine()
    hints = register_forecast_models(
        engine,
        ForecastSettings(models=["chronos", "heuristic"], chronos2=Chronos2Settings(enabled=False)),
    )
    assert "heuristic" in engine._models
    assert "chronos" not in engine._models
    assert any("chronos" in h and "removed" in h for h in hints)


@pytest.mark.embedding_integration
def test_build_memory_store_embedding_mode(tmp_path: Path):
    from sigforge.application.factory import _build_memory_store
    from sigforge.core.config.settings import MemorySettings, SigForgeSettings

    settings = SigForgeSettings(memory=MemorySettings(backend="chroma", chroma_path="chroma_test"))
    store = _build_memory_store(settings, tmp_path)
    assert getattr(store, "_embedding_mode", None) in {
        "fake",
        "openai",
        "disabled",
        "local",
    }


def test_resolve_embedding_prefers_openai():
    from sigforge.layer6_memory.embedding import OpenAIEmbeddingClient, resolve_embedding_client
    from sigforge.core.config.settings import MemorySettings

    resolved = resolve_embedding_client(
        MemorySettings(embedding_backend="openai"),
        openai_api_key="sk-test",
    )
    assert resolved.mode == "openai"
    assert isinstance(resolved.client, OpenAIEmbeddingClient)


@pytest.mark.embedding_integration
def test_resolve_embedding_auto_prefers_local_when_available():
    from sigforge.layer6_memory.embedding import LocalEmbeddingClient, resolve_embedding_client
    from sigforge.core.config.settings import MemorySettings

    resolved = resolve_embedding_client(
        MemorySettings(embedding_backend="auto"),
        openai_api_key="sk-test",
    )
    try:
        import sentence_transformers  # noqa: F401
    except ImportError:
        assert resolved.mode == "openai"
    else:
        assert resolved.mode == "local"
        assert isinstance(resolved.client, LocalEmbeddingClient)


def test_resolve_embedding_fake_when_forced():
    from sigforge.layer6_memory.embedding import FakeEmbeddingClient, resolve_embedding_client
    from sigforge.core.config.settings import MemorySettings

    resolved = resolve_embedding_client(MemorySettings(embedding_backend="fake"))
    assert resolved.mode == "fake"
    assert isinstance(resolved.client, FakeEmbeddingClient)
    assert resolved.warning


def test_peek_embedding_backend_local_without_load():
    from sigforge.layer6_memory.embedding import peek_embedding_backend
    from sigforge.core.config.settings import MemorySettings

    info = peek_embedding_backend(MemorySettings(embedding_backend="local"))
    assert info["mode"] in {"local", "disabled"}
    if info["mode"] == "local":
        assert info["model"] == "BAAI/bge-m3"


def test_build_forecast_engine_for_doctor_no_memory(tmp_path: Path):
    settings = SigForgeSettings(
        forecast=ForecastSettings(
            prediction={"enabled": False, "artifact_dir": str(tmp_path / "models")},
        )
    )
    engine = build_forecast_engine_for_doctor(settings, tmp_path)
    assert "heuristic" in engine._models


@pytest.mark.embedding_integration
@pytest.mark.asyncio
async def test_local_embedding_single_text_shape():
    from sigforge.layer6_memory.embedding import LocalEmbeddingClient

    client = LocalEmbeddingClient("sentence-transformers/all-MiniLM-L6-v2")
    if not client._ensure_model():  # noqa: SLF001
        pytest.skip("sentence-transformers not installed")
    vectors = await client.embed(["single text"])
    assert len(vectors) == 1
    assert len(vectors[0]) > 0


@pytest.mark.asyncio
async def test_state_only_snapshot_routes_state_models():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(30),
        metadata={"news_intelligence": {"urgency": 0.9}},
    )
    router = RegimeRouter(config_dir=Path("config"))
    regime, models = router.route(
        snap,
        available=["heuristic", "structural", "macro-timesfm", "kronos-small"],
    )
    assert regime in {"trending", "ranging", "high_volatility"}
