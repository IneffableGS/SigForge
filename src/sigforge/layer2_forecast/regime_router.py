from __future__ import annotations

from pathlib import Path

from sigforge.core.config.center import ConfigCenter
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer1_data.models import MarketSnapshot


def detect_regime_from_snapshot(snapshot: MarketSnapshot) -> str:
    """Lightweight regime for L2 model routing (no analyst reports required)."""
    if snapshot.fear_greed_index is not None and (
        snapshot.fear_greed_index >= 85 or snapshot.fear_greed_index <= 10
    ):
        return "event_risk"

    intel = snapshot.metadata.get("news_intelligence") or {}
    if float(intel.get("urgency", 0.0)) >= 0.8:
        return "event_risk"

    ohlcv = ohlcv_bars_to_dicts(snapshot.ohlcv)
    if not ohlcv:
        return "ranging"

    indicators = compute_indicators(ohlcv)
    volatility = indicators.get("volatility") or 0.0
    ma20, ma50 = indicators.get("ma20"), indicators.get("ma50")

    if volatility > 0.035:
        return "high_volatility"
    if ma20 is not None and ma50 is not None and ma50 > 0 and abs(ma20 - ma50) / ma50 > 0.02:
        return "trending"
    return "ranging"


class RegimeRouter:
    """Select L2 forecast model subset by market regime."""

    def __init__(
        self,
        mapping: dict[str, list[str]] | None = None,
        *,
        config_dir: str | Path = "config",
    ) -> None:
        if mapping is None:
            center = ConfigCenter(config_dir)
            mapping = center.load("sigforge_regime_models")
        self._mapping = {k: list(v) for k, v in mapping.items()}

    def models_for(self, regime: str, *, available: list[str] | None = None) -> list[str]:
        candidates = self._mapping.get(regime) or self._mapping.get("default", [])
        if not available:
            return list(candidates)
        picked = [m for m in candidates if m in available]
        return picked or list(available)

    def route(self, snapshot: MarketSnapshot, *, available: list[str] | None = None) -> tuple[str, list[str]]:
        regime = detect_regime_from_snapshot(snapshot)
        return regime, self.models_for(regime, available=available)
