from __future__ import annotations

import logging
from pathlib import Path

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import ToolContext
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.json_agents.llm_engine import (
    LlmClient,
    fallback_mode as llm_fallback_mode,
    run as run_llm_engine,
)
from sigforge.layer4_decision.json_agents.loader import load_agent_definition
from sigforge.layer4_decision.json_agents.rule_engine import run as run_rule_engine
from sigforge.layer4_decision.schema import AnalystReport

logger = logging.getLogger(__name__)


class JsonAgentRunner:
    def __init__(
        self,
        tools: ToolRegistry,
        agents_dir: str | Path,
        hub=None,
        llm_client: LlmClient | None = None,
    ) -> None:
        self.tools = tools
        self.agents_dir = Path(agents_dir)
        self.hub = hub
        self.llm_client = llm_client

    async def run(
        self,
        seat_id: str,
        *,
        snapshot: MarketSnapshot,
        forecast: Forecast | None = None,
        research: Research | None = None,
        scenario: object | None = None,
        gate: object | None = None,
        symbol: str | None = None,
        trace_id: str = "",
    ) -> AnalystReport | None:
        definition = load_agent_definition(seat_id, agents_dir=self.agents_dir)
        if not definition.enabled:
            return None

        ctx = ToolContext(
            hub=self.hub,
            snapshot=snapshot,
            forecast=forecast,
            research=research,
            scenario=scenario,
            gate=gate,
            symbol=symbol or snapshot.symbol,
            trace_id=trace_id,
        )

        if definition.engine == "llm":
            llm_report = await run_llm_engine(
                definition,
                ctx,
                self.tools,
                llm_client=self.llm_client,
            )
            if llm_report is not None:
                return llm_report

            fallback = llm_fallback_mode(definition)
            if fallback == "skip":
                logger.info("LLM agent %s skipped because fallback=skip", seat_id)
                return None

            logger.info("LLM agent %s falling back to rule engine", seat_id)
            report = await run_rule_engine(definition, ctx, self.tools)
            metadata = dict(report.metadata)
            metadata["engine"] = "rule"
            metadata["fallback_used"] = "rule"
            report.metadata = metadata
            return report

        report = await run_rule_engine(definition, ctx, self.tools)
        metadata = dict(report.metadata)
        metadata["engine"] = "rule"
        report.metadata = metadata
        return report
