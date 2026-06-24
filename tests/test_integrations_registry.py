from __future__ import annotations

from sigforge.application.secrets_status import build_secrets_report
from sigforge.core.config.integrations import (
    integrations_public_services,
    integrations_secrets,
    load_integrations_registry,
)


def test_integrations_registry_loads():
    reg = load_integrations_registry()
    assert reg.get("version") == 1
    secrets = integrations_secrets()
    assert any(s["env_var"] == "BINANCE_API_KEY" for s in secrets)
    assert any(s["env_var"] == "CRYPTOQUANT_API_KEY" for s in secrets)
    public = integrations_public_services()
    assert any(s["id"] == "binance_public" for s in public)


def test_secrets_report_includes_registry_metadata():
    report = build_secrets_report()
    assert report.get("registry_version") == 1
    assert report.get("paths")
    assert report.get("public_services")
    cq = next(s for s in report["secrets"] if s["env_var"] == "CRYPTOQUANT_API_KEY")
    assert "cryptoquant" in cq.get("config_gate", "")
    assert cq.get("signup")
