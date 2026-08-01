from __future__ import annotations

from pathlib import Path

from sigforge.core.config.center import ConfigCenter
from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2
from sigforge.layer1_data.models import MarketSnapshot


def detect_regime_from_snapshot(snapshot: MarketSnapshot) -> str:
    """Lightweight regime for L2 model routing (delegates to RegimeEngineV2)."""
    engine = RegimeEngineV2()
    assessment = engine.assess(snapshot)
    return assessment.dominant_regime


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