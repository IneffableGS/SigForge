"""Phase 2a: connectivity probe carries environment metadata (no secret leak)."""

from __future__ import annotations

import pytest

from sigforge.application.connectivity import probe_testnet_connectivity
from sigforge.core.config.settings import EnvSettings


class _FakeClients:
    def __init__(self):
        self.spot = object()
        self.future = object()


@pytest.mark.asyncio
async def test_probe_with_environment_returns_metadata(monkeypatch):
    import sigforge.application.connectivity as conn
    from sigforge.core.config.binance_env import BinanceEnvironment
    from sigforge.core.secrets.provider import BinanceCredential

    class _Provider:
        def get_credentials(self, environment):
            assert environment is BinanceEnvironment.DEMO
            return BinanceCredential(
                api_key="demo-key-abc",
                api_secret="demo-secret-xyz",
                environment=environment,
                source="BINANCE_DEMO_API_KEY",
            )

    monkeypatch.setattr(
        conn,
        "register_ccxt_sources",
        lambda hub, env, settings, **kw: (_FakeClients().spot, _FakeClients().future),
    )
    report = await probe_testnet_connectivity(
        env=EnvSettings(api_key="", api_secret=""),
        environment=BinanceEnvironment.DEMO,
        credential_provider=_Provider(),
    )
    # Hub snapshot will fail against object() clients, but metadata must exist.
    assert report["environment"] == "demo"
    assert report["endpoint"] == "https://demo-fapi.binance.com"
    assert report["credential_source"] == "BINANCE_DEMO_API_KEY"
    from sigforge.core.secrets.provider import fingerprint_api_key

    assert report["credential_fingerprint"] == fingerprint_api_key("demo-key-abc")
    # Secret never leaks into the report.
    payload = str(report)
    assert "demo-secret-xyz" not in payload
    assert "demo-key-abc" not in payload
