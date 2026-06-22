from __future__ import annotations

import requests

from sigforge.layer1_data.models import DataKind, DataQuery

FEAR_GREED_URL = "https://api.alternative.me/fng/?limit=1"


class FearGreedSource:
    """Fear & Greed Index — migrated from legacy SentimentAgent."""

    source_id = "fear_greed"
    data_kind = DataKind.SOCIAL

    def __init__(self, *, session: requests.Session | None = None, default_value: int = 50) -> None:
        self._session = session or requests.Session()
        self._default_value = default_value

    async def fetch(self, query: DataQuery) -> dict[str, int | bool]:
        del query  # symbol-agnostic global index
        try:
            response = self._session.get(FEAR_GREED_URL, timeout=5)
            response.raise_for_status()
            value = int(response.json()["data"][0]["value"])
        except (requests.RequestException, KeyError, ValueError, TypeError):
            value = self._default_value
        return {
            "fear_greed_index": value,
            "event_risk": value >= 85 or value <= 10,
        }


class StaticSocialSource:
    source_id = "static_social"
    data_kind = DataKind.SOCIAL

    def __init__(self, fear_greed_index: int = 50, event_risk: bool = False) -> None:
        self._fgi = fear_greed_index
        self._event_risk = event_risk

    async def fetch(self, query: DataQuery) -> dict[str, int | bool]:
        del query
        return {"fear_greed_index": self._fgi, "event_risk": self._event_risk}
