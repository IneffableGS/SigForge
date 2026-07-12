from __future__ import annotations

from sigforge.layer1_data.sources.coinglass.heatmap import derive_liquidation_heatmap_bias


def build_liquidation_payload(
    *,
    source: str,
    long_usd: float | None = None,
    short_usd: float | None = None,
    total_usd: float | None = None,
    long_short_ratio: float | None = None,
    status: str = "available",
    errors: list[str] | None = None,
    extra: dict | None = None,
) -> dict:
    long_liq = float(long_usd) if long_usd is not None else None
    short_liq = float(short_usd) if short_usd is not None else None
    total = float(total_usd) if total_usd is not None else None
    if total is None and long_liq is not None and short_liq is not None:
        total = long_liq + short_liq

    heatmap = derive_liquidation_heatmap_bias(
        liquidation_long_usd=long_liq,
        liquidation_short_usd=short_liq,
        long_short_ratio=long_short_ratio,
    )

    out: dict = {
        "status": status,
        "source": source,
        "liquidation_24h_usd": total,
        "liquidation_long_usd": long_liq,
        "liquidation_short_usd": short_liq,
        "liquidation_heatmap_bias": heatmap,
    }
    if errors:
        out["errors"] = errors
    if extra:
        out.update(extra)
    return out
