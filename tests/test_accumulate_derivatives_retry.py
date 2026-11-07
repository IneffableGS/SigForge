"""Derivatives accumulation (scripts/ops/accumulate_derivatives.py): a dropped connection is retried a bounded
number of times (CHG-2026-11-056). The first request of every run failed with ConnectError once the route to
Binance went through a TUN proxy (2026-11-06 13:58 onwards), losing that symbol's series for the run."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _module():
    spec = importlib.util.spec_from_file_location("accumulate_derivatives",
                                                  ROOT / "scripts" / "ops" / "accumulate_derivatives.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FlakyClient:
    def __init__(self, failures: int, error: Exception | None = None) -> None:
        self.failures, self.calls = failures, 0
        self.error = error or httpx.ConnectError("")

    async def get(self, url, params=None):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error
        return httpx.Response(200, json=[{"ok": 1}], request=httpx.Request("GET", url))


@pytest.fixture
def mod(monkeypatch):
    module = _module()
    slept: list[float] = []

    async def no_sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(module.asyncio, "sleep", no_sleep)
    module.slept = slept
    return module


def test_a_dropped_connection_is_retried(mod):
    client = FlakyClient(failures=2)
    assert asyncio.run(mod.get_json(client, "https://fapi.binance.com/x", {})) == [{"ok": 1}]
    assert client.calls == 3


def test_the_retries_are_bounded(mod):
    client = FlakyClient(failures=10)
    with pytest.raises(httpx.ConnectError):
        asyncio.run(mod.get_json(client, "https://fapi.binance.com/x", {}))
    assert client.calls == len(mod.FETCH_RETRY_DELAYS_S) + 1


def test_an_http_error_is_not_retried(mod):
    class Rejecting(FlakyClient):
        async def get(self, url, params=None):
            self.calls += 1
            return httpx.Response(451, json={"code": 0}, request=httpx.Request("GET", url))

    client = Rejecting(failures=0)
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(mod.get_json(client, "https://fapi.binance.com/x", {}))
    assert client.calls == 1
