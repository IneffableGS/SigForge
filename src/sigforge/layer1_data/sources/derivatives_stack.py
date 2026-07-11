from __future__ import annotations

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.binance_derivatives import BinanceDerivativesSource
from sigforge.layer1_data.sources.coinglass.derivatives import CoinglassDerivativesSource
from sigforge.layer1_data.sources.coinglass.heatmap import derive_liquidation_heatmap_bias
from sigforge.layer1_data.sources.etf_flow import EtfFlowSource


def _apply_liquidation_degraded_status(out: dict) -> dict:
    """Mark degraded when heatmap bias exists but Coinglass liquidation USD is absent."""
    if (
        out.get("liquidation_24h_usd") is None
        and out.get("liquidation_heatmap_bias") is not None
        and out.get("status") not in ("fetch_failed", "partial")
    ):
        out["status"] = "degraded"
    return out


def merge_derivatives_payloads(primary: dict, fallback: dict) -> dict:
    """Coinglass liquidation fields + Binance public ratios when gaps exist."""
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
    """Merge Coinglass (when keyed) with always-on Binance public derivatives (+ optional ETF)."""

    source_id = "derivatives_stack"
    data_kind = DataKind.DERIVATIVES

    def __init__(
        self,
        coinglass_api_key: str = "",
        *,
        coinglass_enabled: bool = True,
        etf_source: EtfFlowSource | None = None,
    ) -> None:
        self._coinglass = CoinglassDerivativesSource(coinglass_api_key)
        self._binance = BinanceDerivativesSource()
        self._coinglass_enabled = coinglass_enabled and bool(coinglass_api_key.strip())
        self._etf = etf_source

    async def fetch(self, query: DataQuery) -> dict:
        binance_payload = await self._binance.fetch(query)
        if not self._coinglass_enabled:
            merged = merge_derivatives_payloads({}, binance_payload)
        else:
            try:
                cg_payload = await self._coinglass.fetch(query)
            except Exception as exc:  # noqa: BLE001
                cg_payload = {"status": "fetch_failed", "errors": [str(exc)]}

            if cg_payload.get("status") == "fetch_failed":
                merged = merge_derivatives_payloads({}, binance_payload)
            else:
                merged = merge_derivatives_payloads(cg_payload, binance_payload)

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
        return merged
