from __future__ import annotations

import os
from dataclasses import dataclass, field


class NewsSearchError(RuntimeError):
    pass


@dataclass
class NewsSearchResult:
    symbol: str
    query: str
    text: str
    provider: str = "gemini_grounding"
    model_id: str = ""
    citations: list[str] = field(default_factory=list)


def _base_asset(symbol: str) -> str:
    return symbol.split("/")[0].strip().upper() if symbol else ""


def build_news_query(symbol: str) -> str:
    base = _base_asset(symbol)
    return (
        f"Latest cryptocurrency news for {base} ({symbol}) in the last 48 hours. "
        f"Include market-moving headlines, regulatory or ETF news, and major on-chain or "
        f"exchange events. List factual bullets with sources when possible."
    )


async def search_symbol_news(
    symbol: str,
    *,
    model_id: str = "gemini-2.5-flash",
    api_key: str | None = None,
) -> NewsSearchResult:
    """Live web news for one symbol via Gemini Google Search grounding."""
    key = (api_key or os.getenv("GOOGLE_API_KEY") or "").strip()
    if not key:
        raise NewsSearchError(
            "缺少 GOOGLE_API_KEY。请写入 .env 后重试；"
            "并安装: pip install 'sigforge[news-search]'"
        )
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise NewsSearchError(
            "未安装 google-genai。请执行: pip install 'sigforge[news-search]'"
        ) from exc

    query = build_news_query(symbol)
    client = genai.Client(api_key=key)
    config = types.GenerateContentConfig(
        tools=[types.Tool(google_search=types.GoogleSearch())],
    )
    try:
        response = await client.aio.models.generate_content(
            model=model_id,
            contents=query,
            config=config,
        )
    except AttributeError:
        # Older/sync-only clients
        response = client.models.generate_content(
            model=model_id,
            contents=query,
            config=config,
        )
    except Exception as exc:  # noqa: BLE001
        raise NewsSearchError(f"Gemini grounding 调用失败: {exc}") from exc

    text = (getattr(response, "text", None) or "").strip()
    if not text:
        text = "(无返回文本)"
    citations: list[str] = []
    # Best-effort citation extraction across SDK versions
    try:
        cands = getattr(response, "candidates", None) or []
        if cands:
            gm = getattr(cands[0], "grounding_metadata", None)
            chunks = getattr(gm, "grounding_chunks", None) or []
            for ch in chunks[:8]:
                web = getattr(ch, "web", None)
                uri = getattr(web, "uri", None) if web else None
                title = getattr(web, "title", None) if web else None
                if uri:
                    citations.append(f"{title or 'source'}: {uri}")
    except Exception:  # noqa: BLE001
        pass

    return NewsSearchResult(
        symbol=symbol,
        query=query,
        text=text,
        model_id=model_id,
        citations=citations,
    )
