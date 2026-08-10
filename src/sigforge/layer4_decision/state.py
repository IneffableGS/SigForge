from __future__ import annotations

from typing import TypedDict

from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer3_scenario.schema import ScenarioForecast
from sigforge.layer4_decision.schema import (
    AnalystReport,
    DebateConclusion,
    RiskAssessment,
    TradeDecision,
)
from sigforge.layer1_data.models import MarketSnapshot


class DecisionState(TypedDict, total=False):
    trace_id: str
    symbol: str
    alpha_signals: list
    alpha_shadow: dict | None
    alpha_combination: dict | None
    snapshot: MarketSnapshot
    forecast: Forecast | None
    research: Research | None
    scenario: ScenarioForecast | None
    dual_brain: dict | None
    regime: str
    portfolio_advice: dict | None
    analyst_reports: list[AnalystReport]
    debate: DebateConclusion | None
    risk: RiskAssessment | None
    decision: TradeDecision | None
    reasoning_chain: list
    errors: list[str]
