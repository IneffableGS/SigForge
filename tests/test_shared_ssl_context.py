"""Data layer HTTP clients must reuse one SSL context instead of building one per request.

Regression: every ``httpx.AsyncClient()`` loads the certifi CA bundle
synchronously (~1s on Windows with OpenSSL 3). Data layer builds a fresh client per
fetch, so each fetch froze the event loop; with several symbols analysed
concurrently (analyze-all) the frozen loop made other fetches' wait_for
report spurious "timeout after 22s" fallback misses.
"""

from __future__ import annotations

import ast
import ssl
from pathlib import Path

import sigforge.layer1_data.http_client as http_client

L1_ROOT = Path(http_client.__file__).resolve().parent


def test_market_data_clients_share_one_ssl_context(monkeypatch) -> None:
    calls: list[bool] = []
    real = http_client.httpx.create_ssl_context

    def counting(*args, **kwargs):
        calls.append(kwargs.get("trust_env", True))
        return real(*args, **kwargs)

    monkeypatch.setattr(http_client.httpx, "create_ssl_context", counting)
    http_client.shared_ssl_context.cache_clear()
    try:
        a = http_client.market_data_http_client()
        b = http_client.market_data_http_client(timeout=3.0)
        assert a._transport._pool._ssl_context is b._transport._pool._ssl_context
        assert calls == [False]
    finally:
        http_client.shared_ssl_context.cache_clear()


def test_shared_ssl_context_keeps_certificate_verification() -> None:
    for trust_env in (True, False):
        ctx = http_client.shared_ssl_context(trust_env=trust_env)
        assert isinstance(ctx, ssl.SSLContext)
        assert ctx.verify_mode == ssl.CERT_REQUIRED
        assert ctx.check_hostname is True
        assert ctx is http_client.shared_ssl_context(trust_env=trust_env)


def _async_clients_without_verify(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "AsyncClient":
            if not any(kw.arg == "verify" for kw in node.keywords):
                lines.append(node.lineno)
    return lines


def test_every_l1_async_client_passes_an_explicit_ssl_context() -> None:
    # prediction_markets is a data-enrichment layer enricher on the same analyze path.
    paths = sorted(L1_ROOT.rglob("*.py")) + [L1_ROOT.parent / "intelligence" / "prediction_markets.py"]
    offenders = {
        str(path.relative_to(L1_ROOT.parent)): lines
        for path in paths
        # http_client.py passes verify via **kwargs; covered by the test above.
        if path.name != "http_client.py" and (lines := _async_clients_without_verify(path))
    }
    assert offenders == {}, (
        "httpx.AsyncClient(...) in layer1_data must pass verify=shared_ssl_context() "
        f"(or use market_data_http_client): {offenders}"
    )
