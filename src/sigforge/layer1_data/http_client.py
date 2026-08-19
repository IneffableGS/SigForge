from __future__ import annotations

import os

import httpx


def market_data_http_client(*, timeout: float = 15.0) -> httpx.AsyncClient:
    """Async HTTP client for L1 public APIs — honors HTTPS_PROXY from data_proxy bootstrap."""
    proxy = (
        os.getenv("HTTPS_PROXY", "")
        or os.getenv("https_proxy", "")
        or os.getenv("HTTP_PROXY", "")
        or os.getenv("http_proxy", "")
    )
    # trust_env=False: the proxy is resolved explicitly below. Keeping
    # trust_env=True together with an explicit ``proxy=`` makes httpx re-read
    # HTTP(S)_PROXY and double-apply the proxy, which breaks CONNECT+TLS for
    # geo-restricted mainnet data endpoints (ConnectError/timeout).
    kwargs: dict = {"timeout": timeout, "trust_env": False}
    if proxy:
        kwargs["proxy"] = proxy
    return httpx.AsyncClient(**kwargs)
