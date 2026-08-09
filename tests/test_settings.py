import pytest

from sigforge.core.config.settings import EnvSettings, SigForgeSettings, load_sigforge_settings


def test_execution_safety_closure_defaults() -> None:
    from sigforge.core.config.settings import ExecutionSettings

    cfg = ExecutionSettings()
    assert cfg.risk_halting_v0 is False
    assert cfg.risk_rules_v0 is False
    assert cfg.protector_stops_v0 is False
    assert cfg.risk_check_interval_sec == 300
    assert cfg.risk_check_interval_sec >= 10


def test_load_sigforge_settings(tmp_path):
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sigforge.yaml").write_text(
        "testnet: true\ndefault_timeframe: 4h\nohlcv_limit: 50\n",
        encoding="utf-8",
    )
    settings = load_sigforge_settings(cfg, profile="sigforge")
    assert settings.testnet is True
    assert settings.default_timeframe == "4h"
    assert settings.ohlcv_limit == 50


def test_env_settings_not_configured_by_default():
    env = EnvSettings(api_key="", api_secret="")
    assert env.is_configured is False


def test_env_settings_configured_when_keys_present():
    env = EnvSettings(api_key="k", api_secret="s")
    assert env.is_configured is True


def test_default_config_force_open_false() -> None:
    """Sprint 2A: the default analysis config must not enable the ops-gate
    force_open override (P1 hygiene)."""

    settings = load_sigforge_settings("config")
    assert settings.alpha.ops_gate.force_open is False
