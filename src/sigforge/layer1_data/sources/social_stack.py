from __future__ import annotations

from typing import Any, Protocol

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.social import CryptoPanicSource, FearGreedSource


class _SocialSource(Protocol):
    source_id: str

    async def fetch(self, query: DataQuery) -> dict: ...


class SocialStackSource:
    """Merge Fear & Greed with optional CryptoPanic / Santiment social signals."""

    source_id = "social_stack"
    data_kind = DataKind.SOCIAL

    def __init__(
        self,
        *,
        cryptopanic_enabled: bool = True,
        cryptopanic_api_key: str = "",
        santiment: _SocialSource | None = None,
    ) -> None:
        self._fgi = FearGreedSource()
        self._panic = CryptoPanicSource(enabled=cryptopanic_enabled, api_key=cryptopanic_api_key)
        self._santiment = santiment

    async def fetch(self, query: DataQuery) -> dict:
        fgi = await self._fgi.fetch(query)
        panic = await self._panic.fetch(query)
        out: dict[str, Any] = dict(fgi)
        for key, value in panic.items():
            if key in ("status", "reason", "source"):
                continue
            if value is not None:
                out[key] = value
        sources = [self._fgi.source_id]
        if panic.get("status") == "ok":
            sources.append(self._panic.source_id)
        if self._santiment is not None:
            san = await self._santiment.fetch(query)
            for key, value in san.items():
                if key in ("status", "reason", "source"):
                    continue
                if value is not None:
                    out[key] = value
            if san.get("status") in {"available", "degraded", "ok"}:
                sources.append(getattr(self._santiment, "source_id", "santiment_social"))
            if san.get("status") == "degraded" and out.get("status") != "fetch_failed":
                out["status"] = "degraded"
        out["source"] = "+".join(sources)
        if panic.get("reason") == "missing_cryptopanic_api_key" or panic.get("status") == "disabled":
            out["cryptopanic_status"] = panic.get("reason") or panic.get("status")
        elif panic.get("status") == "degraded" and out.get("status") != "fetch_failed":
            out["status"] = "degraded"
        return out
