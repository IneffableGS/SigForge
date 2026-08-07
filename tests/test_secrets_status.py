from __future__ import annotations

from pathlib import Path

from sigforge.application.secrets_status import build_secrets_report
from sigforge.core.config.settings import EnvSettings, ProviderEnvSettings, SigForgeSettings
from sigforge.core.secrets.provider import fingerprint_api_key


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


def test_secrets_report_binance_fingerprint_no_secret(monkeypatch):
    monkeypatch.setenv("BINANCE_API_KEY", "binance-secret")
    secret_value = "b7f1-unique-secret-value-xyz"
    report = build_secrets_report(
        env=EnvSettings(api_key="binance-secret", api_secret=secret_value),
        providers=ProviderEnvSettings(),
    )
    binance = next(r for r in report["secrets"] if r["env_var"] == "BINANCE_API_KEY")
    assert binance["fingerprint"] == fingerprint_api_key("binance-secret")
    dumped = str(report)
    assert "binance-secret" not in dumped
    assert secret_value not in dumped


def test_secrets_cryptoquant_active_requires_stack_and_key(monkeypatch):
    monkeypatch.setenv("CRYPTOQUANT_API_KEY", "cq-test")
    settings = SigForgeSettings()
    report = build_secrets_report(
        settings=settings,
        providers=ProviderEnvSettings(cryptoquant_api_key="cq-test"),
    )
    assert report["composites"]["cryptoquant_active"] is True
    cq = next(r for r in report["secrets"] if r["env_var"] == "CRYPTOQUANT_API_KEY")
    assert cq["status"] == "filled"


def test_secrets_kronos_ready_with_auto_clone_dir(tmp_path: Path):
    (tmp_path / "kronos_repo").mkdir()
    settings = SigForgeSettings()
    report = build_secrets_report(settings=settings, data_dir=tmp_path)
    assert report["composites"]["kronos_repo_ready"] is True
    kronos = next(r for r in report["secrets"] if r["env_var"] == "KRONOS_REPO_PATH")
    assert kronos["status"] == "filled"
