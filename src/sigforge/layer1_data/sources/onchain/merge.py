from __future__ import annotations

from typing import Any, Protocol

from sigforge.core.config.settings import DataProvidersSettings, OnChainProviderSettings
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.onchain.cryptoquant import CryptoQuantOnChainSource
from sigforge.layer1_data.sources.onchain.derived import DerivedOnChainSource
from sigforge.layer1_data.sources.onchain.etherscan import EtherscanOnChainSource
from sigforge.layer1_data.sources.onchain.mempool import MempoolBtcOnChainSource
from sigforge.layer1_data.sources.onchain.schema import (
    netflow_proxy_from_mempool_fees,
    netflow_proxy_from_whale,
    whale_from_netflow,
)


class OnChainSource(Protocol):
    source_id: str
    data_kind: DataKind

    async def fetch(self, query: DataQuery) -> dict: ...


def _is_cryptoquant_source(source: str | None) -> bool:
    return bool(source) and "cryptoquant" in source


def _is_santiment_source(source: str | None) -> bool:
    return bool(source) and "santiment" in source


def _santiment_primary_netflow_allowed(part: dict) -> bool:
    """Lag gate: Santiment may only contribute primary netflow when lag ≤ max."""
    try:
        lag = int(part.get("lag_days") or 0)
    except (TypeError, ValueError):
        lag = 0
    try:
        max_lag = int(part.get("max_lag_days_for_primary", 0) or 0)
    except (TypeError, ValueError):
        max_lag = 0
    return lag <= max_lag


def merge_onchain(parts: list[dict]) -> dict:
    merged: dict[str, Any] = {"status": "partial", "source": "free_onchain_stack"}
    netflow_source: str | None = None
    for part in parts:
        for key, val in part.items():
            if key in {"status", "source", "reason", "errors", "skipped", "max_lag_days_for_primary"}:
                continue
            if key == "exchange_netflow_proxy":
                if val is None:
                    continue
                if _is_santiment_source(part.get("source")) and not _santiment_primary_netflow_allowed(part):
                    continue
                # CryptoQuant always wins over non-CQ (including Santiment).
                if merged.get(key) is None:
                    merged[key] = val
                    netflow_source = part.get("source")
                elif _is_cryptoquant_source(part.get("source")) and not _is_cryptoquant_source(netflow_source):
                    merged[key] = val
                    netflow_source = part.get("source")
                continue
            if val is not None and merged.get(key) is None:
                merged[key] = val
    sources = [p.get("source", "") for p in parts if p.get("source")]
    merged["source"] = "+".join(sources) if sources else "free_onchain_stack"
    if merged.get("exchange_netflow_proxy") is not None or merged.get("btc_dominance_pct") is not None:
        merged["status"] = "available"
    if merged.get("active_addresses_24h") is not None:
        merged["status"] = "available"
    if any(p.get("status") == "available" for p in parts):
        merged["status"] = "available"
    if merged.get("exchange_netflow_proxy") is None:
        for part in parts:
            fee = part.get("mempool_fastest_fee_sat_vb")
            proxy = netflow_proxy_from_mempool_fees(
                float(fee) if fee is not None else None,
            )
            if proxy is not None:
                merged["exchange_netflow_proxy"] = proxy
                netflow_source = part.get("source")
                break
        if merged.get("exchange_netflow_proxy") is None:
            for part in parts:
                proxy = netflow_proxy_from_whale(part.get("whale_activity"))
                if proxy is not None:
                    merged["exchange_netflow_proxy"] = proxy
                    netflow_source = part.get("source")
                    break

    netflow = merged.get("exchange_netflow_proxy")
    if netflow is not None and not merged.get("whale_activity"):
        merged["whale_activity"] = whale_from_netflow(float(netflow))

    # Netflow quality: CQ > Santiment (fresh) > other proxy → degraded.
    if netflow is not None and netflow_source:
        merged["netflow_source"] = netflow_source
        if _is_cryptoquant_source(netflow_source):
            merged["netflow_quality"] = "cryptoquant"
        elif _is_santiment_source(netflow_source):
            merged["netflow_quality"] = "santiment"
        else:
            merged["netflow_quality"] = "proxy"
            merged["status"] = "degraded"
    else:
        merged.setdefault("netflow_quality", "unavailable")
        if merged.get("netflow_source") is None:
            merged["netflow_source"] = None
    return merged


def build_onchain_sources(
    onchain: OnChainProviderSettings,
    *,
    etherscan_api_key: str = "",
    cryptoquant_api_key: str = "",
) -> list[OnChainSource]:
    registry: dict[str, OnChainSource] = {
        "derived": DerivedOnChainSource(),
        "mempool": MempoolBtcOnChainSource(),
        "etherscan": EtherscanOnChainSource(etherscan_api_key),
        "cryptoquant": CryptoQuantOnChainSource(
            cryptoquant_api_key,
            exchange=onchain.cryptoquant_exchange,
        ),
    }
    sources: list[OnChainSource] = []
    for name in onchain.providers:
        src = registry.get(name)
        if src is not None:
            sources.append(src)
    if not sources:
        sources.append(DerivedOnChainSource())
    return sources


class FreeOnChainStack:
    """Configurable free on-chain provider stack (replaces Coinglass/Glassnode default)."""

    source_id = "free_onchain_stack"
    data_kind = DataKind.ONCHAIN

    def __init__(self, sources: list[OnChainSource] | None = None) -> None:
        self._sources = sources or [DerivedOnChainSource()]

    async def fetch(self, query: DataQuery) -> dict:
        parts: list[dict] = []
        for source in self._sources:
            try:
                payload = await source.fetch(query)
            except Exception:
                continue
            if not isinstance(payload, dict):
                continue
            if payload.get("status") in {"fetch_failed", "skipped"}:
                continue
            parts.append(payload)
        if not parts:
            return {"status": "fetch_failed", "source": self.source_id}
        return merge_onchain(parts)


def build_free_onchain_stack(
    providers: DataProvidersSettings,
    *,
    etherscan_api_key: str = "",
    cryptoquant_api_key: str = "",
    santiment: OnChainSource | None = None,
) -> FreeOnChainStack:
    sources = build_onchain_sources(
        providers.onchain,
        etherscan_api_key=etherscan_api_key,
        cryptoquant_api_key=cryptoquant_api_key,
    )
    if santiment is not None:
        sources.append(santiment)
    return FreeOnChainStack(sources)
