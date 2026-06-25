from __future__ import annotations

import os

from sigforge.core.config.settings import SigForgeSettings


def apply_data_proxy(settings: SigForgeSettings) -> None:
    proxy = settings.data_proxy
    if proxy.http_proxy:
        os.environ.setdefault("HTTP_PROXY", proxy.http_proxy)
        os.environ.setdefault("http_proxy", proxy.http_proxy)
    if proxy.https_proxy:
        os.environ.setdefault("HTTPS_PROXY", proxy.https_proxy)
        os.environ.setdefault("https_proxy", proxy.https_proxy)
