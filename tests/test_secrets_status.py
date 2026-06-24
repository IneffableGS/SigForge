from __future__ import annotations

from pathlib import Path

from sigforge.application.secrets_status import build_secrets_report
from sigforge.core.config.settings import EnvSettings, ProviderEnvSettings, SigForgeSettings


def test_secrets_report_never_includes_raw_values(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-super-secret-value")
    monkeypatch.setenv("BINANCE_API_KEY", "binance-secret")
    report = build_secrets_report(
        env=EnvSettings(api_key="binance-secret", api_secret="sec"),
        providers=ProviderEnvSettings(),
    )
    dumped = str(report)
    assert "sk-super-secret-value" not in dumped
    assert "binance-secret" not in dumped
    openai = next(r for r in report["secrets"] if r["env_var"] == "OPENAI_API_KEY")
    assert openai["status"] == "filled"
    assert report["composites"]["binance_execution_ready"] is True
    assert report["composites"]["llm_any_key"] is True


def test_secrets_report_missing_when_empty():
    report = build_secrets_report(
        env=EnvSettings(api_key="", api_secret=""),
        providers=ProviderEnvSettings(),
    )
    binance = next(r for r in report["secrets"] if r["env_var"] == "BINANCE_API_KEY")
    assert binance["status"] == "missing"
    assert report["composites"]["binance_execution_ready"] is False


def test_secrets_coinglass_active_requires_yaml_and_key(monkeypatch):
    monkeypatch.setenv("COINGLASS_API_KEY", "cg-test")
    settings = SigForgeSettings(data_providers={"coinglass_enabled": True})
    report = build_secrets_report(
        settings=settings,
        providers=ProviderEnvSettings(coinglass_api_key="cg-test"),
    )
    assert report["composites"]["coinglass_active"] is True
    cg = next(r for r in report["secrets"] if r["env_var"] == "COINGLASS_API_KEY")
    assert cg["active"] is True


def test_secrets_kronos_ready_with_auto_clone_dir(tmp_path: Path):
    (tmp_path / "kronos_repo").mkdir()
    settings = SigForgeSettings()
    report = build_secrets_report(settings=settings, data_dir=tmp_path)
    assert report["composites"]["kronos_repo_ready"] is True
    kronos = next(r for r in report["secrets"] if r["env_var"] == "KRONOS_REPO_PATH")
    assert kronos["status"] == "filled"
