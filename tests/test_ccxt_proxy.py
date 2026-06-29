from __future__ import annotations

import os

from sigforge.core.config.proxy import ccxt_proxies_from_env
from sigforge.core.exchange.ccxt_factory import _ccxt_config


def test_ccxt_proxies_from_env(monkeypatch):
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    monkeypatch.delenv("https_proxy", raising=False)
    monkeypatch.delenv("HTTP_PROXY", raising=False)
    monkeypatch.delenv("http_proxy", raising=False)
    assert ccxt_proxies_from_env() is None

    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7890")
    assert ccxt_proxies_from_env() == {
        "http": "http://127.0.0.1:7890",
        "https": "http://127.0.0.1:7890",
    }


def test_ccxt_config_includes_proxies(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7890")
    cfg = _ccxt_config(timeout=5000)
    assert cfg["proxies"]["https"] == "http://127.0.0.1:7890"
    assert cfg["timeout"] == 5000
