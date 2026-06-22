from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinglass.onchain import CoinglassOnChainSource
from sigforge.layer1_data.sources.glassnode.onchain import GlassnodeOnChainSource
from sigforge.layer1_data.sources.onchain import DerivedOnChainSource


def _merge_onchain(parts: list[dict]) -> dict:
    merged: dict = {"status": "partial", "source": "merged_onchain"}
    for part in parts:
        for key, val in part.items():
            if key in {"status", "source", "reason"}:
                continue
            if val is not None and merged.get(key) is None:
                merged[key] = val
    sources = [p.get("source", "") for p in parts if p.get("source")]
    merged["source"] = "+".join(sources) if sources else "merged_onchain"
    if merged.get("exchange_netflow_proxy") is not None or merged.get("btc_dominance_pct") is not None:
        merged["status"] = "available"
    if any(p.get("status") == "available" for p in parts):
        merged["status"] = "available"
    return merged


class MergedOnChainSource:
    """Merge Glassnode + Coinglass + Derived into one onchain block."""

    source_id = "merged_onchain"
    data_kind = DataKind.ONCHAIN

    def __init__(self, *, coinglass_api_key: str = "", glassnode_api_key: str = "") -> None:
        self._sources = [
            GlassnodeOnChainSource(glassnode_api_key),
            CoinglassOnChainSource(coinglass_api_key),
            DerivedOnChainSource(),
        ]

    async def fetch(self, query: DataQuery) -> dict:
        parts: list[dict] = []
        for source in self._sources:
            try:
                payload = await source.fetch(query)
                if isinstance(payload, dict) and payload.get("status") != "fetch_failed":
                    parts.append(payload)
            except Exception:
                continue
        if not parts:
            return {"status": "fetch_failed", "source": self.source_id}
        return _merge_onchain(parts)
