from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class FeedCheckResult:
    url: str
    ok: bool
    entries: int = 0
    sample_title: str | None = None
    error: str | None = None


def probe_news_feeds(
    feed_urls: list[str],
    *,
    timeout: float = 15.0,
    min_entries: int = 1,
) -> dict[str, Any]:
    """Probe RSS/Atom feeds configured in sigforge.yaml news_feeds."""
    urls = [u.strip() for u in feed_urls if u and u.strip()]
    if not urls:
        return {
            "ok": False,
            "feedparser_installed": _feedparser_available(),
            "configured": 0,
            "ok_count": 0,
            "fail_count": 0,
            "feeds": [],
            "error": "news_feeds 为空，请在 config/sigforge.yaml 中配置 RSS URL",
        }

    if not _feedparser_available():
        return {
            "ok": False,
            "feedparser_installed": False,
            "configured": len(urls),
            "ok_count": 0,
            "fail_count": len(urls),
            "feeds": [
                FeedCheckResult(url=url, ok=False, error="feedparser 未安装，请执行 pip install sigforge[news]").__dict__
                for url in urls
            ],
            "error": "缺少 feedparser 依赖",
        }

    import feedparser

    results: list[FeedCheckResult] = []
    for url in urls:
        results.append(_probe_one(feedparser, url, timeout=timeout, min_entries=min_entries))

    ok_count = sum(1 for r in results if r.ok)
    fail_count = len(results) - ok_count
    return {
        "ok": ok_count > 0,
        "feedparser_installed": True,
        "configured": len(urls),
        "ok_count": ok_count,
        "fail_count": fail_count,
        "feeds": [asdict(r) for r in results],
        "error": None if ok_count > 0 else "所有 news_feeds 均不可用",
    }


def _feedparser_available() -> bool:
    try:
        import feedparser  # noqa: F401

        return True
    except ImportError:
        return False


_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 SigForge/0.3"


def fetch_parsed_feed(url: str, *, timeout: float = 15.0):
    """Fetch RSS/Atom via httpx (TLS/403 friendly) then parse with feedparser."""
    import feedparser
    import httpx

    from sigforge.layer1_data.http_client import shared_ssl_context

    headers = {"User-Agent": _USER_AGENT}
    # Shared context: building one per request costs ~1s and serialises
    # concurrent feed fetches (RssNewsSource runs them in parallel threads).
    resp = httpx.get(
        url, headers=headers, timeout=timeout, follow_redirects=True, verify=shared_ssl_context()
    )
    resp.raise_for_status()
    parsed = feedparser.parse(resp.content)
    if not getattr(parsed, "status", None):
        parsed.status = resp.status_code
    return parsed


def _probe_one(feedparser_module, url: str, *, timeout: float, min_entries: int) -> FeedCheckResult:
    del feedparser_module
    try:
        parsed = fetch_parsed_feed(url, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return FeedCheckResult(url=url, ok=False, error=str(exc))

    status = getattr(parsed, "status", None)
    if status and int(status) >= 400:
        return FeedCheckResult(url=url, ok=False, error=f"HTTP {status}")

    bozo = getattr(parsed, "bozo", False)
    bozo_exc = getattr(parsed, "bozo_exception", None)
    entries = list(getattr(parsed, "entries", []) or [])
    if bozo and not entries:
        return FeedCheckResult(
            url=url,
            ok=False,
            error=str(bozo_exc) if bozo_exc else "feed parse error",
        )

    if len(entries) < min_entries:
        return FeedCheckResult(url=url, ok=False, entries=len(entries), error="无可用条目")

    sample = getattr(entries[0], "title", None) or None
    if sample is not None:
        sample = str(sample).strip()[:120] or None
    return FeedCheckResult(url=url, ok=True, entries=len(entries), sample_title=sample)
