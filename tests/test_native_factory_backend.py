"""Native factory backends must force execution.backend=native."""

import pytest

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


def test_build_dry_run_app_forces_native_backend(
    tmp_path, binance_fake_demo_credentials
):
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
    """S1: legacy testnet execution construction is retired (fail-closed).

    Evaluation-ledger injection coverage moves to the demo factory in S2.
    """
    from sigforge.core.config.binance_env import DeprecatedTestnetError

    with pytest.raises(DeprecatedTestnetError):
        build_testnet_app(
            config_dir="config",
            data_dir=tmp_path / "data",
            with_execution=True,
            env=EnvSettings(api_key="k", api_secret="s"),
            settings=_ft_settings(),
        )
