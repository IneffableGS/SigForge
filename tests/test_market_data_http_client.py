from __future__ import annotations

import os


def test_market_data_http_client_resolves_proxy_without_trust_env(monkeypatch) -> None:
    from sigforge.layer1_data.http_client import market_data_http_client

    captured: dict = {}

    class FakeAsyncClient:
        def __init__(self, **kwargs) -> None:
            captured.update(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

    monkeypatch.setattr(
        "sigforge.layer1_data.http_client.httpx.AsyncClient",
        FakeAsyncClient,
    )
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7890")
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:7890")

    client = market_data_http_client(timeout=15.0)
    assert captured.get("trust_env") is False
    assert captured.get("proxy") == "http://127.0.0.1:7890"
    assert captured.get("timeout") == 15.0


def test_market_data_http_client_no_proxy(monkeypatch) -> None:
    from sigforge.layer1_data.http_client import market_data_http_client

    captured: dict = {}

    class FakeAsyncClient:
        def __init__(self, **kwargs) -> None:
            captured.update(kwargs)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

    monkeypatch.setattr(
        "sigforge.layer1_data.http_client.httpx.AsyncClient",
        FakeAsyncClient,
    )
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    monkeypatch.delenv("http_proxy", raising=False)

    market_data_http_client()
    assert captured.get("trust_env") is False
    assert "proxy" not in captured
