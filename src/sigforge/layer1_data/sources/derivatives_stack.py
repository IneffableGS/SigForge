from __future__ import annotations

from sigforge.layer1_data.models import DataQuery
from sigforge.layer1_data.sources.binance_derivatives import BinanceDerivativesSource
from sigforge.layer1_data.sources.coinalyze.derivatives import CoinalyzeDerivativesSource
from sigforge.layer1_data.sources.coinglass.derivatives import CoinglassDerivativesSource
from sigforge.layer1_data.sources.coinglass.heatmap import derive_liquidation_heatmap_bias
from sigforge.layer1_data.sources.etf_flow import EtfFlowSource
from sigforge.layer1_data.sources.liquidation.binance_rollup import BinanceLiquidationRollupSource
from sigforge.layer1_data.sources.liquidation.merge import (
    attach_market_liquidation_context,
    merge_liquidation_into_derivatives,
    pick_liquidation_payload,
)
from sigforge.layer1_data.sources.xoomar.liquidation import XoomarMarketLiquidationSource


def _apply_liquidation_degraded_status(out: dict) -> dict:
    """Mark degraded when heatmap bias exists but liquidation USD is absent."""
    if (
        out.get("liquidation_24h_usd") is None
        and out.get("liquidation_heatmap_bias") is not None
        and out.get("status") not in ("fetch_failed", "partial")
    ):
        out["status"] = "degraded"
    return out


def merge_derivatives_payloads(primary: dict, fallback: dict) -> dict:
    """Legacy merge helper — Coinglass/Coinalyze fields + Binance public ratios when gaps exist."""
    out = dict(fallback)
    for key, value in primary.items():
        if key in ("status", "source", "errors", "reason"):
            continue
        if value is not None:
            out[key] = value

    if out.get("liquidation_heatmap_bias") is None:
        out["liquidation_heatmap_bias"] = derive_liquidation_heatmap_bias(
            liquidation_long_usd=out.get("liquidation_long_usd"),
            liquidation_short_usd=out.get("liquidation_short_usd"),
            long_short_ratio=out.get("long_short_ratio"),
        )

    sources = []
    if primary.get("source"):
        sources.append(primary["source"])
    if fallback.get("source") and fallback["source"] not in sources:
        sources.append(fallback["source"])
    out["source"] = "+".join(sources) if sources else "derivatives_stack"
    primary_status = primary.get("status")
    if not primary_status or primary_status == "fetch_failed":
        out["status"] = fallback.get("status", "partial")
    else:
        out["status"] = primary_status
    if primary.get("errors") or fallback.get("errors"):
        out["status"] = "partial"
    return _apply_liquidation_degraded_status(out)


def merge_etf_into_derivatives(base: dict, etf: dict) -> dict:
    """Attach ETF flow fields without inventing Static-style constants."""
    out = dict(base)
    flow = etf.get("etf_flow_24h_usd")
    if flow is not None:
        out["etf_flow_24h_usd"] = flow
    elif "etf_flow_24h_usd" not in out:
        out["etf_flow_24h_usd"] = None

    etf_source = etf.get("source")
    if etf_source:
        existing = out.get("source") or "derivatives_stack"
        if etf_source not in str(existing).split("+"):
            out["source"] = f"{existing}+{etf_source}"

    if flow is None and etf.get("status") == "degraded":
        out["etf_flow_status"] = "degraded"
        if etf.get("reason"):
            out["etf_flow_reason"] = etf["reason"]
    elif flow is not None:
        out["etf_flow_status"] = etf.get("status", "available")
    return out


class DerivativesStackSource:
    """Merge free liquidation feeds + optional Coinglass with Binance public derivatives."""

    source_id = "derivatives_stack"
    data_kind = BinanceDerivativesSource.data_kind

    def __init__(
        self,
        coinglass_api_key: str = "",
        *,
        coinglass_enabled: bool = True,
        coinalyze_api_key: str = "",
        coinalyze_enabled: bool = True,
        binance_rollup_enabled: bool = True,
        binance_rollup_db_path: str = "data/liquidation_rollup.db",
        binance_ws_autostart: bool = True,
        xoomar_enabled: bool = True,
        etf_source: EtfFlowSource | None = None,
    ) -> None:
        self._coinglass = CoinglassDerivativesSource(coinglass_api_key)
        self._coinalyze = CoinalyzeDerivativesSource(coinalyze_api_key)
        self._binance_rollup = BinanceLiquidationRollupSource(
            db_path=binance_rollup_db_path,
            enabled=binance_rollup_enabled,
        )
        self._rollup_db_path = binance_rollup_db_path
        self._binance_rollup_enabled = binance_rollup_enabled
        self._ws_autostart = binance_ws_autostart
        self._xoomar = XoomarMarketLiquidationSource(enabled=xoomar_enabled)
        self._binance = BinanceDerivativesSource()
        self._coinglass_enabled = coinglass_enabled and bool(coinglass_api_key.strip())
        self._coinalyze_enabled = coinalyze_enabled
        self._xoomar_enabled = xoomar_enabled
        self._etf = etf_source

    async def _fetch_optional(self, source, query: DataQuery) -> dict | None:
        try:
            payload = await source.fetch(query)
        except Exception as exc:  # noqa: BLE001
            return {"status": "fetch_failed", "source": getattr(source, "source_id", "unknown"), "errors": [str(exc)]}
        if payload.get("status") == "fetch_failed":
            return payload
        return payload

    async def fetch(self, query: DataQuery) -> dict:
        if self._ws_autostart and self._binance_rollup_enabled:
            from sigforge.layer1_data.sources.liquidation.binance_ws import (
                ensure_binance_liquidation_listener,
            )

            ensure_binance_liquidation_listener(
                db_path=self._rollup_db_path,
                enabled=True,
            )

        binance_payload = await self._binance.fetch(query)

        liquidation_candidates: list[dict] = []
        if self._coinalyze_enabled:
            cg = await self._fetch_optional(self._coinalyze, query)
            if cg:
                liquidation_candidates.append(cg)
        if self._coinglass_enabled:
            cg = await self._fetch_optional(self._coinglass, query)
            if cg:
                liquidation_candidates.append(cg)
        rollup = await self._fetch_optional(self._binance_rollup, query)
        if rollup:
            liquidation_candidates.append(rollup)

        picked = pick_liquidation_payload(liquidation_candidates)
        merged = merge_liquidation_into_derivatives(binance_payload, picked)

        if self._xoomar_enabled:
            market_ctx = await self._fetch_optional(self._xoomar, query)
            if market_ctx and market_ctx.get("scope") == "market_wide":
                merged = attach_market_liquidation_context(merged, market_ctx)

        if self._etf is not None:
            try:
                etf_payload = await self._etf.fetch(query)
            except Exception as exc:  # noqa: BLE001
                etf_payload = {
                    "status": "degraded",
                    "etf_flow_24h_usd": None,
                    "source": "etf_flow",
                    "reason": "fetch_failed",
                    "errors": [str(exc)],
                }
            merged = merge_etf_into_derivatives(merged, etf_payload)

        return _apply_liquidation_degraded_status(merged)
