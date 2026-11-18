from __future__ import annotations

from sigforge.layer1_data.sources.coinglass.heatmap import derive_liquidation_heatmap_bias

# Per-symbol liquidation USD priority (first hit wins).
LIQUIDATION_SOURCE_PRIORITY = (
    "binance_liquidation_rollup",
    "coinalyze_derivatives",
    "coinglass_derivatives",
)


def _has_liquidation_usd(payload: dict) -> bool:
    total = payload.get("liquidation_24h_usd")
    if total is not None and float(total) > 0:
        return True
    long_liq = payload.get("liquidation_long_usd")
    short_liq = payload.get("liquidation_short_usd")
    return (long_liq is not None and float(long_liq) > 0) or (
        short_liq is not None and float(short_liq) > 0
    )


def pick_liquidation_payload(candidates: list[dict]) -> dict | None:
    """Choose the best per-symbol liquidation block from ordered sources."""
    by_source = {str(c.get("source", "")): c for c in candidates if c}
    for source_id in LIQUIDATION_SOURCE_PRIORITY:
        payload = by_source.get(source_id)
        if payload and _has_liquidation_usd(payload):
            return payload
    for payload in candidates:
        if _has_liquidation_usd(payload):
            return payload
    for source_id in LIQUIDATION_SOURCE_PRIORITY:
        payload = by_source.get(source_id)
        if payload and payload.get("liquidation_heatmap_bias"):
            return payload
    return None


def attach_market_liquidation_context(base: dict, market_ctx: dict | None) -> dict:
    """Attach Xoomar-style market-wide liquidation regime (not per-symbol)."""
    if not market_ctx:
        return base
    out = dict(base)
    out["market_liquidation_24h_usd"] = market_ctx.get("liquidation_24h_usd")
    out["market_liquidation_long_usd"] = market_ctx.get("liquidation_long_usd")
    out["market_liquidation_short_usd"] = market_ctx.get("liquidation_short_usd")
    ctx_source = market_ctx.get("source")
    if ctx_source:
        existing = str(out.get("source") or "")
        tag = f"market_ctx:{ctx_source}"
        out["source"] = f"{existing}+{tag}" if existing else tag
    return out


def merge_liquidation_into_derivatives(base: dict, liquidation: dict | None) -> dict:
    out = dict(base)
    if liquidation:
        for key in (
            "liquidation_24h_usd",
            "liquidation_long_usd",
            "liquidation_short_usd",
            "liquidation_heatmap_bias",
        ):
            val = liquidation.get(key)
            if val is not None:
                out[key] = val

        liq_source = liquidation.get("source")
        if liq_source:
            existing = str(out.get("source") or "derivatives_stack")
            if liq_source not in existing:
                out["source"] = f"{liq_source}+{existing}"

    if out.get("liquidation_heatmap_bias") is None:
        out["liquidation_heatmap_bias"] = derive_liquidation_heatmap_bias(
            liquidation_long_usd=out.get("liquidation_long_usd"),
            liquidation_short_usd=out.get("liquidation_short_usd"),
            long_short_ratio=out.get("long_short_ratio"),
        )
    if _has_liquidation_usd(out) and out.get("status") == "degraded" and not out.get("errors"):
        out["status"] = "available"
    return out
