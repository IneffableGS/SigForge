from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.social import CryptoPanicSource, FearGreedSource


class SocialStackSource:
    """Merge Fear & Greed with optional CryptoPanic social signals."""

    source_id = "social_stack"
    data_kind = DataKind.SOCIAL

    def __init__(
        self,
        *,
        cryptopanic_enabled: bool = True,
        cryptopanic_api_key: str = "",
    ) -> None:
        self._fgi = FearGreedSource()
        self._panic = CryptoPanicSource(enabled=cryptopanic_enabled, api_key=cryptopanic_api_key)

    async def fetch(self, query: DataQuery) -> dict:
        fgi = await self._fgi.fetch(query)
        panic = await self._panic.fetch(query)
        out = dict(fgi)
        for key, value in panic.items():
            if key in ("status", "reason", "source"):
                continue
            if value is not None:
                out[key] = value
        sources = [self._fgi.source_id]
        if panic.get("status") == "ok":
            sources.append(self._panic.source_id)
        out["source"] = "+".join(sources)
        if panic.get("status") == "degraded" and out.get("status") != "fetch_failed":
            out["status"] = "degraded"
        return out
