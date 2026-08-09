"""Sprint 2A: serve fill-ingest loop guard + data-dir resolution."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace


def _settings(backend: str):
    return SimpleNamespace(execution=SimpleNamespace(backend=backend))


def test_serve_fill_ingest_only_for_freqtrade_backend() -> None:
    from sigforge.api.app import should_run_serve_fill_ingest

    assert should_run_serve_fill_ingest(_settings("paper"), object()) is False
    assert should_run_serve_fill_ingest(_settings("native"), object()) is False
    assert should_run_serve_fill_ingest(_settings("freqtrade"), object()) is True
    assert should_run_serve_fill_ingest(_settings("freqtrade"), None) is False


def test_build_fill_ingest_service_uses_app_data_dir(tmp_path) -> None:
    from sigforge.application.factory import build_app, build_fill_ingest_service

    config_dir = Path(__file__).resolve().parents[1] / "config"
    data_dir = tmp_path / "profile_data"
    app = build_app(
        "paper",
        config_dir=str(config_dir),
        data_dir=str(data_dir),
        with_execution=False,
    )
    svc = build_fill_ingest_service(app)
    assert svc is not None
    assert str(svc._bridge._path).startswith(str(data_dir))
