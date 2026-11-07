"""Binance Data Vision sync (scripts/ops/sync_binance_vision.py): a dropped connection is retried a bounded
number of times (CHG-2026-11-056); the first download of every run failed with an SSL EOF behind a TUN proxy."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def mod(monkeypatch):
    spec = importlib.util.spec_from_file_location("sync_binance_vision",
                                                  ROOT / "scripts" / "ops" / "sync_binance_vision.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)
    return module


class FlakyClient:
    def __init__(self, failures: int, status: int = 200) -> None:
        self.failures, self.status, self.calls = failures, status, 0

    def get(self, url):
        self.calls += 1
        if self.calls <= self.failures:
            raise httpx.ConnectError("[SSL: UNEXPECTED_EOF_WHILE_READING]")
        return httpx.Response(self.status, content=b"zip", request=httpx.Request("GET", url))


def test_a_dropped_connection_is_retried(mod):
    client = FlakyClient(failures=2)
    assert mod.download(client, "https://data.binance.vision/x.zip") == (200, b"zip")
    assert client.calls == 3


def test_the_retries_are_bounded(mod):
    client = FlakyClient(failures=10)
    with pytest.raises(httpx.ConnectError):
        mod.download(client, "https://data.binance.vision/x.zip")
    assert client.calls == len(mod.FETCH_RETRY_DELAYS_S) + 1


def test_a_status_code_is_returned_not_retried(mod):
    client = FlakyClient(failures=0, status=404)  # an unpublished day is normal, the caller decides
    assert mod.download(client, "https://data.binance.vision/x.zip") == (404, b"zip")
    assert client.calls == 1
