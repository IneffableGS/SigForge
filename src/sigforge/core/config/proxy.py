from __future__ import annotations

import os

from sigforge.core.config.settings import SigForgeSettings


def ccxt_proxies_from_env() -> dict[str, str] | None:
    """CCXT requests session does not reliably honor HTTP(S)_PROXY on all platforms."""
    https = (
        os.getenv("HTTPS_PROXY", "").strip()
        or os.getenv("https_proxy", "").strip()
    )
    http = (
        os.getenv("HTTP_PROXY", "").strip()
        or os.getenv("http_proxy", "").strip()
    )
    if not https and not http:
        return None
    primary = https or http
    return {"http": http or primary, "https": https or primary}


def apply_data_proxy(settings: SigForgeSettings) -> None:
    proxy = settings.data_proxy
    if proxy.http_proxy:
        os.environ.setdefault("HTTP_PROXY", proxy.http_proxy)
        os.environ.setdefault("http_proxy", proxy.http_proxy)
    if proxy.https_proxy:
        os.environ.setdefault("HTTPS_PROXY", proxy.https_proxy)
        os.environ.setdefault("https_proxy", proxy.https_proxy)
