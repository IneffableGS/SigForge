from __future__ import annotations

import functools
import os
import ssl

import httpx


def shared_ssl_context(trust_env: bool = True) -> ssl.SSLContext:
    """Process-wide verifying SSL context for data layer HTTP clients.

    Building a context loads the CA bundle synchronously (~1s on Windows with
    OpenSSL 3), and httpx builds one per client. Data layer opens a client per fetch,
    so without sharing, every fetch blocks the event loop. Same verification
    as httpx's default (certifi; SSL_CERT_FILE/SSL_CERT_DIR when trust_env).
    trust_env only changes the result when one of those variables is set, so
    otherwise both flavours share one context.
    """
    env_override = bool(os.getenv("SSL_CERT_FILE") or os.getenv("SSL_CERT_DIR"))
    return _ssl_context(trust_env and env_override)


@functools.lru_cache(maxsize=None)
def _ssl_context(trust_env: bool) -> ssl.SSLContext:
    ctx = httpx.create_ssl_context(trust_env=trust_env)
    # OpenSSL 3 raises UNEXPECTED_EOF_WHILE_READING when upstream/proxy closes TLS without close_notify.
    ctx.options |= getattr(ssl, "OP_IGNORE_UNEXPECTED_EOF", 0)
    return ctx


shared_ssl_context.cache_clear = _ssl_context.cache_clear  # type: ignore[attr-defined]


def _configured_proxy() -> str:
    return (
        os.getenv("HTTPS_PROXY", "")
        or os.getenv("https_proxy", "")
        or os.getenv("HTTP_PROXY", "")
        or os.getenv("http_proxy", "")
    )


def _client_kwargs(timeout: float, extra: dict | None = None) -> dict:
    # trust_env=False: the proxy is resolved explicitly below. Keeping
    # trust_env=True together with an explicit ``proxy=`` makes httpx re-read
    # HTTP(S)_PROXY and double-apply the proxy, which breaks CONNECT+TLS for
    # geo-restricted mainnet data endpoints (ConnectError/timeout).
    kwargs: dict = {"timeout": timeout, "trust_env": False, "verify": shared_ssl_context(trust_env=False)}
    proxy = _configured_proxy()
    if proxy:
        kwargs["proxy"] = proxy
    if extra:
        kwargs.update(extra)
    return kwargs


def market_data_http_client(*, timeout: float = 15.0) -> httpx.AsyncClient:
    """Async HTTP client for data layer public APIs — honors HTTPS_PROXY from data_proxy bootstrap."""
    return httpx.AsyncClient(**_client_kwargs(timeout))


def market_data_sync_client(
    *,
    timeout: float = 30.0,
    headers: dict[str, str] | None = None,
    follow_redirects: bool = True,
) -> httpx.Client:
    """Sync HTTP client matching market_data_http_client proxy and SSL settings."""
    extra: dict = {"follow_redirects": follow_redirects}
    if headers:
        extra["headers"] = headers
    return httpx.Client(**_client_kwargs(timeout, extra))
