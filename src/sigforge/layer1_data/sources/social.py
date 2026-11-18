from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import requests

from sigforge.layer1_data.models import DataKind, DataQuery

FEAR_GREED_URL = "https://api.alternative.me/fng/?limit=1"
FEAR_GREED_BASE_URL = "https://api.alternative.me/fng/"
FEAR_GREED_MAX_HISTORY = 365
CRYPTOPANIC_API = "https://cryptopanic.com/api/developer/v2/posts/"


class CryptoPanicSource:
    """CryptoPanic headlines — optional CRYPTOPANIC_API_KEY; degrades gracefully."""

    source_id = "cryptopanic"
    data_kind = DataKind.SOCIAL

    def __init__(
        self,
        *,
        session: requests.Session | None = None,
        enabled: bool = True,
        api_key: str = "",
    ) -> None:
        self._session = session or requests.Session()
        self._enabled = enabled
        self._api_key = api_key or __import__("os").getenv("CRYPTOPANIC_API_KEY", "")

    async def fetch(self, query: DataQuery) -> dict[str, int | float | bool | str | None]:
        del query
        if not self._enabled:
            return {"cryptopanic_headlines": 0, "cryptopanic_sentiment": 0.0, "status": "disabled"}
        if not self._api_key:
            return {
                "cryptopanic_headlines": 0,
                "cryptopanic_sentiment": 0.0,
                "status": "degraded",
                "reason": "missing_cryptopanic_api_key",
            }
        try:
            # requests is blocking: keep it off the event loop.
            response = await asyncio.to_thread(
                self._session.get,
                CRYPTOPANIC_API,
                params={"auth_token": self._api_key, "filter": "hot", "public": "true"},
                timeout=8,
            )
            response.raise_for_status()
            results = response.json().get("results", [])
            bullish = sum(1 for item in results if item.get("votes", {}).get("positive", 0) > item.get("votes", {}).get("negative", 0))
            bearish = sum(1 for item in results if item.get("votes", {}).get("negative", 0) > item.get("votes", {}).get("positive", 0))
            total = max(len(results), 1)
            sentiment = (bullish - bearish) / total
            return {
                "cryptopanic_headlines": len(results),
                "cryptopanic_sentiment": round(sentiment, 4),
                "status": "ok",
                "source": self.source_id,
            }
        except (requests.RequestException, KeyError, ValueError, TypeError):
            return {
                "cryptopanic_headlines": 0,
                "cryptopanic_sentiment": 0.0,
                "status": "degraded",
                "reason": "cryptopanic_fetch_failed",
            }


class FearGreedSource:
    """Fear & Greed Index — migrated from legacy SentimentAgent."""

    source_id = "fear_greed"
    data_kind = DataKind.SOCIAL

    def __init__(self, *, session: requests.Session | None = None, default_value: int = 50) -> None:
        self._session = session or requests.Session()
        self._default_value = default_value

    async def fetch(self, query: DataQuery) -> dict[str, int | bool | str]:
        del query  # symbol-agnostic global index
        degraded = False
        try:
            response = await asyncio.to_thread(self._session.get, FEAR_GREED_URL, timeout=5)
            response.raise_for_status()
            value = int(response.json()["data"][0]["value"])
        except (requests.RequestException, KeyError, ValueError, TypeError):
            value = self._default_value
            degraded = True
        out: dict[str, int | bool | str] = {
            "fear_greed_index": value,
            "event_risk": value >= 85 or value <= 10,
        }
        if degraded:
            out["status"] = "degraded"
            out["reason"] = "fear_greed_fetch_failed"
        return out

    def fetch_history(self, limit: int = FEAR_GREED_MAX_HISTORY) -> list[tuple[str, int]]:
        """Historical Fear & Greed series, [(date, value), ...] newest-first.

        ADR-0510 AD-3: alternative.me fng supports limit up to 365. Returns []
        on failure - the caller treats missing fg as absent (no fallback,
        production authorization: fg unavailable degrades event_risk to 0, never fabricates).
        """
        try:
            response = self._session.get(
                f"{FEAR_GREED_BASE_URL}?limit={limit}", timeout=5
            )
            response.raise_for_status()
            out: list[tuple[str, int]] = []
            for item in response.json().get("data", []):
                value = item.get("value")
                ts = item.get("timestamp")
                if value is None or ts is None:
                    continue
                date = datetime.fromtimestamp(
                    int(ts), tz=timezone.utc
                ).strftime("%Y-%m-%d")
                out.append((date, int(value)))
            return out
        except (requests.RequestException, KeyError, ValueError, TypeError):
            return []


class StaticSocialSource:
    source_id = "static_social"
    data_kind = DataKind.SOCIAL

    def __init__(self, fear_greed_index: int = 50, event_risk: bool = False) -> None:
        self._fgi = fear_greed_index
        self._event_risk = event_risk

    async def fetch(self, query: DataQuery) -> dict[str, int | bool]:
        del query
        return {"fear_greed_index": self._fgi, "event_risk": self._event_risk}
