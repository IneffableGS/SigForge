from __future__ import annotations


def derive_liquidation_heatmap_bias(
    *,
    liquidation_long_usd: float | None = None,
    liquidation_short_usd: float | None = None,
    long_short_ratio: float | None = None,
) -> str | None:
    """Map liquidation imbalance or positioning into Factor Lab / decision layer heatmap labels."""
    if liquidation_long_usd is not None and liquidation_short_usd is not None:
        total = liquidation_long_usd + liquidation_short_usd
        if total > 0:
            long_share = liquidation_long_usd / total
            if long_share >= 0.62:
                return "long_cascade_risk"
            if long_share <= 0.38:
                return "short_squeeze_risk"
            return "neutral"

    if long_short_ratio is not None and long_short_ratio > 0:
        if long_short_ratio >= 1.35:
            return "long_cascade_risk"
        if long_short_ratio <= 0.72:
            return "short_squeeze_risk"
    return None
