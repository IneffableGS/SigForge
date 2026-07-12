from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from sigforge.core.config.settings import LLMSettings, SigForgeSettings, load_sigforge_settings


@dataclass
class ChatClient:
    provider: Literal["openai", "anthropic", "ollama"]
    model: str
    _client: object
    temperature: float = 0.2

    async def chat(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int = 800,
        temperature: float | None = None,
    ) -> str:
        temp = self.temperature if temperature is None else temperature
        if self.provider == "anthropic":
            msg = await self._client.messages.create(  # type: ignore[union-attr]
                model=self.model,
                max_tokens=max_tokens,
                temperature=temp,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return msg.content[0].text

        resp = await self._client.chat.completions.create(  # type: ignore[union-attr]
            model=self.model,
            temperature=temp,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return resp.choices[0].message.content or ""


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

    if cfg.provider == "anthropic":
        from anthropic import AsyncAnthropic

        return ChatClient(
            provider="anthropic",
            model=cfg.model,
            _client=AsyncAnthropic(api_key=api_key),
            temperature=temperature,
        )

    from openai import AsyncOpenAI

    base_url = resolve_base_url(cfg) or None
    return ChatClient(
        provider=cfg.provider if cfg.provider == "ollama" else "openai",
        model=cfg.model,
        _client=AsyncOpenAI(api_key=api_key or "ollama", base_url=base_url),
        temperature=temperature,
    )
