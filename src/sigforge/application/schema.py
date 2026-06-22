from __future__ import annotations

from dataclasses import dataclass, field

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.schema import TradeDecision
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
    proposal: ProposalResult | None = None
    order: OrderResult | None = None
    regime: str = ""
    reasoning_steps: int = 0
    message: str = ""
    event_count: int = 0
