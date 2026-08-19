"""Sprint 2A: prediction artifacts must resolve under the active data dir,
never CWD-relative canonical data/models, when building an isolated app."""

from __future__ import annotations

from pathlib import Path


def test_build_app_rebases_artifact_dir_under_data_dir(monkeypatch, tmp_path) -> None:
    canonical_root = tmp_path / "repo"
    (canonical_root / "data").mkdir(parents=True)
    monkeypatch.chdir(canonical_root)

    config_dir = Path(__file__).resolve().parents[1] / "config"
    from sigforge.application.factory import build_app

    data_dir = tmp_path / "profile_data"
    app = build_app(
        "paper",
        config_dir=str(config_dir),
        data_dir=str(data_dir),
        with_execution=False,
    )

    artifact_dir = Path(app.settings.forecast.prediction.artifact_dir)
    assert artifact_dir.is_absolute()
    assert str(artifact_dir).startswith(str(data_dir))
    assert (data_dir / "data" / "models").exists()
    assert not (canonical_root / "data" / "models").exists()


def test_default_data_dir_keeps_canonical_artifact_dir(tmp_path) -> None:
    config_dir = Path(__file__).resolve().parents[1] / "config"
    from sigforge.application.factory import _rebase_artifact_dir
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(config_dir)
    rebased = _rebase_artifact_dir(settings, Path("data"))
    assert rebased.forecast.prediction.artifact_dir == "data/models"


def test_rebase_artifact_dir_is_idempotent_for_nested_relative_data_dir() -> None:
    config_dir = Path(__file__).resolve().parents[1] / "config"
    from sigforge.application.factory import _rebase_artifact_dir
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings(config_dir)
    once = _rebase_artifact_dir(settings, Path("data/soak_demo"))
    assert Path(once.forecast.prediction.artifact_dir) == Path(
        "data/soak_demo/data/models"
    )
    twice = _rebase_artifact_dir(once, Path("data/soak_demo"))
    assert Path(twice.forecast.prediction.artifact_dir) == Path(
        "data/soak_demo/data/models"
    )
