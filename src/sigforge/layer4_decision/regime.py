from __future__ import annotations

from sigforge.layer2_forecast.regime_engine_v2 import RegimeEngineV2, RegimeAssessment
from sigforge.layer4_decision.schema import AnalystReport
from sigforge.layer1_data.models import MarketSnapshot


def detect_regime(snapshot: MarketSnapshot, reports: list[AnalystReport]) -> str:
    '''L4 orchestrator regime detection (delegates to RegimeEngineV2).'''
    engine = RegimeEngineV2()
    assessment = engine.assess(snapshot)
    return assessment.dominant_regime


def detect_regime_with_probability(
    snapshot: MarketSnapshot,
    reports: list[AnalystReport] | None = None,
) -> RegimeAssessment:
    '''L4 orchestrator regime detection with full probability distribution.

    Returns RegimeAssessment containing regime_probability, dominant_regime,
    confidence, and scores. Callers can use the probability distribution for
    probability-weighted decision making when regime_v2 is enabled.
    '''
    engine = RegimeEngineV2()
    return engine.assess(snapshot)
