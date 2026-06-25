from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.schema import TradeDecision
from sigforge.layer4_decision.reports.schema import AnalysisReport
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer5_execution.pipeline import ProposalResult


@dataclass
class AnalyzeResult:
    trace_id: str
    symbol: str
    snapshot: MarketSnapshot
    forecast: Forecast
    research: Research
    decision: TradeDecision | None = None
    intent: TradeIntent | None = None
    regime: str = ""
    reasoning_steps: int = 0
    event_count: int = 0
    report: AnalysisReport | None = None
    state: dict[str, Any] = field(default_factory=dict)
    layer_health: Any = None


@dataclass
class TradeResult(AnalyzeResult):
    proposal: ProposalResult | None = None
    order: OrderResult | None = None
    message: str = ""
