from __future__ import annotations

import inspect
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from sigforge.core.config.settings import LLMSettings, SigForgeSettings, load_sigforge_settings
from sigforge.core.observability.analysis_trace.context import get_recorder
from sigforge.core.observability.analysis_trace.models import SpanKind
from sigforge.core.observability.analysis_trace.recorder import NullRecorder

logger = logging.getLogger(__name__)


@dataclass
class ChatClient:
    provider: Literal["openai", "anthropic", "ollama"]
    model: str
    _client: object
    temperature: float = 0.2

    async def aclose(self) -> None:
        """Close the provider client's connection pool; await it on the loop that used it."""
        close = getattr(self._client, "close", None)
        if close is None:
            return
        result = close()
        if inspect.isawaitable(result):
            await result

    async def _invoke_provider(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int,
        temperature: float,
    ) -> str:
        if self.provider == "anthropic":
            msg = await self._client.messages.create(  # type: ignore[union-attr]
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return msg.content[0].text

        resp = await self._client.chat.completions.create(  # type: ignore[union-attr]
            model=self.model,
            temperature=temperature,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return resp.choices[0].message.content or ""

    async def chat(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int = 800,
        temperature: float | None = None,
    ) -> str:
        temp = self.temperature if temperature is None else temperature
        rec = get_recorder()
        capture = (
            not isinstance(rec, NullRecorder)
            and getattr(rec, "_capture_llm", True)
        )
        span_id = ""
        if capture:
            try:
                span_id = rec.start_span(
                    SpanKind.LLM,
                    f"llm:{self.model}",
                    attrs={"provider": self.provider, "model": self.model},
                )
            except Exception:
                logger.exception("analysis trace llm start_span failed")
                span_id = ""

        try:
            completion = await self._invoke_provider(
                system=system,
                user=user,
                max_tokens=max_tokens,
                temperature=temp,
            )
        except Exception:
            if capture and span_id:
                try:
                    rec.end_span(span_id, status="error")
                except Exception:
                    logger.exception("analysis trace llm end_span failed")
            raise

        if capture and span_id:
            try:
                rec.put_json_artifact(
                    span_id,
                    {
                        "system": system,
                        "user": user,
                        "completion": completion,
                        "provider": self.provider,
                        "model": self.model,
                    },
                )
                rec.end_span(span_id, status="ok")
            except Exception:
                logger.exception("analysis trace llm record failed")

        return completion


def resolve_api_key(provider: str, *, api_key_env: str | None = None) -> str:
    if provider == "anthropic":
        return os.getenv("ANTHROPIC_API_KEY", "") or os.getenv("LLM_API_KEY", "")
    if provider == "ollama":
        return os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "") or "ollama"
    return os.getenv(api_key_env or "OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")


def resolve_base_url(settings: LLMSettings) -> str:
    if settings.base_url:
        return settings.base_url.rstrip("/")
    env_url = os.getenv("OPENAI_BASE_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    if settings.provider == "ollama":
        return "http://127.0.0.1:11434/v1"
    return ""


def resolve_model(settings: LLMSettings) -> str:
    # LLM_MODEL in .env wins: it names a model the configured endpoint serves,
    # which the shared config default (gpt-4o-mini) may not.
    return os.getenv("LLM_MODEL", "").strip() or settings.model


def llm_configured(settings: LLMSettings | None = None) -> bool:
    cfg = settings or load_sigforge_settings().llm
    if cfg.provider == "ollama":
        return True
    return bool(resolve_api_key(cfg.provider))


def create_chat_client(
    settings: LLMSettings | None = None,
    *,
    temperature: float = 0.2,
) -> ChatClient | None:
    cfg = settings or load_sigforge_settings().llm
    api_key = resolve_api_key(cfg.provider)
    if cfg.provider != "ollama" and not api_key:
        return None

    # The SDKs' default httpx clients each load the CA bundle (1-4 s per client
    # on this host, more behind a proxy); the shared context makes it ~1 ms (OI-14).
    from sigforge.layer1_data.http_client import shared_ssl_context

    if cfg.provider == "anthropic":
        import anthropic

        return ChatClient(
            provider="anthropic",
            model=resolve_model(cfg),
            _client=anthropic.AsyncAnthropic(
                api_key=api_key,
                http_client=anthropic.DefaultAsyncHttpxClient(verify=shared_ssl_context()),
            ),
            temperature=temperature,
        )

    import openai

    base_url = resolve_base_url(cfg) or None
    return ChatClient(
        provider=cfg.provider if cfg.provider == "ollama" else "openai",
        model=resolve_model(cfg),
        _client=openai.AsyncOpenAI(
            api_key=api_key or "ollama",
            base_url=base_url,
            http_client=openai.DefaultAsyncHttpxClient(verify=shared_ssl_context()),
        ),
        temperature=temperature,
    )
