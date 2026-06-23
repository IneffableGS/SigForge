from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.providers import standardize_macro
from sigforge.layer1_data.sources.fred_macro import EnhancedMacroSource


class OpenBBMacroProvider:
    """OpenBB-style adapter — wraps existing FRED/Frankfurter/CoinGecko macro source."""

    provider_id = "openbb_macro"
    data_kind = DataKind.MACRO

    def __init__(self, fred_api_key: str = "") -> None:
        self._inner = EnhancedMacroSource(fred_api_key=fred_api_key)

    async def fetch(self, query: DataQuery) -> dict:
        raw = await self._inner.fetch(query)
        return standardize_macro(raw, provider_id=self.provider_id)
