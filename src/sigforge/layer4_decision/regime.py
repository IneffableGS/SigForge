from __future__ import annotations

from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2
from sigforge.layer4_decision.schema import AnalystReport
from sigforge.layer1_data.models import MarketSnapshot


def detect_regime(snapshot: MarketSnapshot, reports: list[AnalystReport]) -> str:
    """L4 orchestrator regime detection (delegates to RegimeEngineV2)."""
    engine = RegimeEngineV2()
    assessment = engine.assess(snapshot)
    return assessment.dominant_regime