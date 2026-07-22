"""Native factory backends must force execution.backend=native."""

from sigforge.application.factory import (
    build_dry_run_app,
    build_live_app,
    build_testnet_app,
)
from sigforge.core.config.settings import EnvSettings, ExecutionSettings, SigForgeSettings


def _ft_settings() -> SigForgeSettings:
    return SigForgeSettings(
        execution=ExecutionSettings(backend="freqtrade"),
    )


def test_build_dry_run_app_forces_native_backend(tmp_path):
    app = build_dry_run_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="k", api_secret="s"),
        settings=_ft_settings(),
    )
    assert app.settings is not None
    assert app.settings.execution.backend == "native"
    assert app.pipeline is None


def test_build_testnet_app_forces_native_backend(tmp_path):
    app = build_testnet_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="k", api_secret="s"),
        settings=_ft_settings(),
    )
    assert app.settings is not None
    assert app.settings.execution.backend == "native"


def test_build_live_app_forces_native_backend(tmp_path):
    app = build_live_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=False,
        env=EnvSettings(api_key="k", api_secret="s"),
        settings=_ft_settings(),
    )
    assert app.settings is not None
    assert app.settings.execution.backend == "native"


def test_build_testnet_app_injects_evaluation_ledger_into_pipeline(tmp_path):
    app = build_testnet_app(
        config_dir="config",
        data_dir=tmp_path / "data",
        with_execution=True,
        env=EnvSettings(api_key="k", api_secret="s"),
        settings=_ft_settings(),
    )
    assert app.pipeline is not None
    assert app.pipeline.evaluation_ledger is app.evaluation_ledger
    assert app.pipeline.execution_backend == "native"
    assert app.pipeline.signal_bridge is None
