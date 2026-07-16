from __future__ import annotations

import asyncio
import logging

from typing import TYPE_CHECKING

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.core.observability.trace import new_trace_id
from sigforge.layer4_decision.agents.council import (
    CouncilSentimentAgent,
    CouncilTechnicalAgent,
    FlowAgent,
)
from sigforge.layer4_decision.agents.schools import LivermoreAgent
from sigforge.layer4_decision.agents.analysts import MacroAgent
from sigforge.layer4_decision.agents.debate import DebateAgent
from sigforge.layer4_decision.agents.debate_llm import llm_debate_conclude
from sigforge.layer4_decision.agents.portfolio_manager import PortfolioManagerAgent
from sigforge.layer4_decision.agents.risk import RiskAgent
from sigforge.layer4_decision.agents.supervisor import ExecutionSupervisorAgent
from sigforge.layer4_decision.dual_brain import compute_dual_brain
from sigforge.layer4_decision.regime import detect_regime
from sigforge.layer4_decision.schema import ReasoningStep
from sigforge.layer4_decision.state import DecisionState
from sigforge.contracts.intent import TradeIntent
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer3_scenario.schema import ScenarioForecast
from sigforge.layer1_data.models import MarketSnapshot

if TYPE_CHECKING:
    from sigforge.core.event_bus.protocol import EventBus
    from sigforge.layer6_memory.store import MemoryStore
    from sigforge.layer4_decision.json_agents.runner import JsonAgentRunner


logger = logging.getLogger(__name__)


class DecisionOrchestrator:
    """L4 Council pipeline — 4 analysts, debate, risk, PM."""

    def __init__(
        self,
        bus: EventBus | None = None,
        memory: MemoryStore | None = None,
        *,
        max_debate_rounds: int = 2,
        debate_llm_enabled: bool = False,
        schools_enabled: bool = False,
        config_dir: str = "config",
        offline_sizing_enabled: bool = False,
        offline_sizing_path: str = "data/rl_models/offline_sizing.json",
        json_runner: JsonAgentRunner | None = None,
        json_seats: list[str] | None = None,
    ) -> None:
        self._bus = bus
        self._memory = memory
        self._config_dir = config_dir
        self._max_debate_rounds = max_debate_rounds
        self._debate_llm_enabled = debate_llm_enabled
        self._schools_enabled = schools_enabled
        self._technical = LivermoreAgent() if schools_enabled else CouncilTechnicalAgent()
        self._flow = FlowAgent()
        self._macro = MacroAgent()
        self._council_sentiment = CouncilSentimentAgent()
        self._debate = DebateAgent()
        self._risk = RiskAgent()
        self._pm = PortfolioManagerAgent(
            config_dir=config_dir,
            offline_sizing_enabled=offline_sizing_enabled,
            offline_sizing_path=offline_sizing_path,
        )
        self._supervisor = ExecutionSupervisorAgent()
        self._json_runner = json_runner
        self._json_seats = list(json_seats or [])

    async def analyze(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        forecast: Forecast | None = None,
        research: Research | None = None,
        scenario: ScenarioForecast | None = None,
        *,
        trace_id: str | None = None,
        has_position: bool = False,
        position_side: str | None = None,
        publish: bool = True,
        publish_intent: bool = True,
        debate_llm_enabled: bool | None = None,
    ) -> tuple[DecisionState, TradeIntent | None]:
        from sigforge.core.observability.analysis_trace.context import get_recorder
        from sigforge.core.observability.analysis_trace.models import SpanKind

        rec = get_recorder()
        layer_id = rec.start_span(SpanKind.LAYER, "l4")
        status = "ok"
        try:
            trace = trace_id or new_trace_id()
            chain: list[ReasoningStep] = []
            research = research or Research(
                symbol=symbol, sentiment_score=0.0, confidence=0.0, market_summary=""
            )

            analysts_id = rec.start_span(SpanKind.PHASE, "analysts", parent_span_id=layer_id or None)
            analysts_status = "ok"
            try:
                if self._schools_enabled:
                    technical_report = await asyncio.to_thread(self._technical.analyze, snapshot)
                else:
                    technical_report = await asyncio.to_thread(
                        self._technical.analyze, snapshot, forecast
                    )

                flow_report, macro_report, sentiment_report = await asyncio.gather(
                    asyncio.to_thread(self._flow.analyze, snapshot),
                    asyncio.to_thread(self._macro.analyze, snapshot, research),
                    asyncio.to_thread(self._council_sentiment.analyze, research, scenario),
                )
                reports = [technical_report, flow_report, macro_report, sentiment_report]
                for report in reports:
                    chain.append(
                        ReasoningStep(
                            agent_id=report.agent_id,
                            step="analyst_report",
                            summary=report.thesis,
                            confidence=report.confidence,
                        )
                    )

                if self._json_runner and self._json_seats:
                    for seat_id in self._json_seats:
                        try:
                            json_report = await self._json_runner.run(
                                seat_id,
                                snapshot=snapshot,
                                forecast=forecast,
                                research=research,
                                scenario=scenario,
                                gate=None,
                                symbol=symbol,
                                trace_id=trace,
                            )
                        except Exception:
                            logger.exception("JSON council seat failed: %s", seat_id)
                            continue
                        if json_report is None:
                            continue
                        reports.append(json_report)
                        chain.append(
                            ReasoningStep(
                                agent_id=json_report.agent_id,
                                step="analyst_report",
                                summary=json_report.thesis,
                                confidence=json_report.confidence,
                            )
                        )

                regime = detect_regime(snapshot, reports)
                dual_brain = compute_dual_brain(forecast, scenario)

                for report in reports:
                    if analysts_id:
                        _record_agent_report(rec, analysts_id, report)
                    if self._memory:
                        from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

                        await self._memory.write(
                            MemoryKind.EXPERIENCE,
                            MemoryDoc(
                                kind=MemoryKind.EXPERIENCE,
                                symbol=symbol,
                                text=f"{report.agent_id}: {report.thesis[:240]}",
                                metadata={
                                    "trace_id": trace,
                                    "agent_id": report.agent_id,
                                    "bias": report.bias,
                                    "confidence": report.confidence,
                                },
                            ),
                        )
                    if publish and self._bus:
                        await self._bus.publish(
                            Event(
                                event_type=EventType.ANALYST_REPORT,
                                trace_id=trace,
                                source=f"layer4_decision.{report.agent_id}",
                                payload=report.model_dump(mode="json"),
                            )
                        )
            except Exception:
                analysts_status = "error"
                raise
            finally:
                if analysts_id:
                    try:
                        rec.end_span(analysts_id, status=analysts_status)
                    except Exception:
                        pass

            debate_id = rec.start_span(SpanKind.PHASE, "debate", parent_span_id=layer_id or None)
            debate_status = "ok"
            try:
                debate = None
                use_debate_llm = (
                    self._debate_llm_enabled if debate_llm_enabled is None else debate_llm_enabled
                )
                if use_debate_llm:
                    debate = await llm_debate_conclude(
                        reports,
                        forecast=forecast,
                        scenario=scenario,
                        max_rounds=self._max_debate_rounds,
                    )
                if debate is None:
                    debate = self._debate.conclude(
                        reports, max_rounds=self._max_debate_rounds, forecast=forecast
                    )

                if debate_id:
                    for rnd in debate.rounds:
                        _record_debate_round(rec, debate_id, rnd)
                    rec.put_json_artifact(
                        debate_id,
                        {
                            "bias": debate.bias,
                            "confidence": debate.confidence,
                            "summary": (debate.summary or "")[:500],
                        },
                    )

                chain.append(
                    ReasoningStep(
                        agent_id="debate",
                        step="debate_conclusion",
                        summary=debate.summary,
                        confidence=debate.confidence,
                    )
                )
                if publish and self._bus:
                    await self._bus.publish(
                        Event(
                            event_type=EventType.DEBATE,
                            trace_id=trace,
                            source="layer4_decision.debate",
                            payload={"rounds": [r.model_dump(mode="json") for r in debate.rounds]},
                        )
                    )
                    await self._bus.publish(
                        Event(
                            event_type=EventType.DEBATE_CONCLUSION,
                            trace_id=trace,
                            source="layer4_decision.debate",
                            payload=debate.model_dump(mode="json"),
                        )
                    )
            except Exception:
                debate_status = "error"
                raise
            finally:
                if debate_id:
                    try:
                        rec.end_span(debate_id, status=debate_status)
                    except Exception:
                        pass

            risk_id = rec.start_span(SpanKind.PHASE, "risk", parent_span_id=layer_id or None)
            risk_status = "ok"
            try:
                risk = self._risk.assess(debate, forecast)
                if risk_id:
                    rec.put_json_artifact(
                        risk_id,
                        {
                            "approved": risk.approved,
                            "risk_score": risk.risk_score,
                            "notes": (risk.notes or [])[:20],
                        },
                    )
                chain.append(
                    ReasoningStep(
                        agent_id="risk",
                        step="risk_assessment",
                        summary="; ".join(risk.notes) or f"approved={risk.approved}",
                        confidence=1.0 - risk.risk_score,
                    )
                )
                if publish and self._bus:
                    await self._bus.publish(
                        Event(
                            event_type=EventType.RISK_ASSESSMENT,
                            trace_id=trace,
                            source="layer4_decision.risk",
                            payload=risk.model_dump(mode="json"),
                        )
                    )
            except Exception:
                risk_status = "error"
                raise
            finally:
                if risk_id:
                    try:
                        rec.end_span(risk_id, status=risk_status)
                    except Exception:
                        pass

            memory_context = ""
            if self._memory:
                from sigforge.layer6_memory.schema import MemoryKind

                docs = await self._memory.query(
                    MemoryKind.REFLECTION,
                    f"{symbol} {debate.bias} trading outcome",
                    k=3,
                )
                if not docs:
                    docs = await self._memory.recent(MemoryKind.SHORT, symbol, n=3)
                if docs:
                    memory_context = " | ".join(d.text[:160] for d in docs)
                    recall_summary = memory_context[:240]
                else:
                    recall_summary = "memory.query: no prior reflections (empty recall)"
                chain.append(
                    ReasoningStep(
                        agent_id="memory",
                        step="memory_recall",
                        summary=recall_summary,
                        confidence=0.55 if docs else 0.35,
                    )
                )

            agent_votes = {
                r.agent_id: {"bias": r.bias, "confidence": r.confidence} for r in reports
            }
            pm_id = rec.start_span(SpanKind.PHASE, "pm", parent_span_id=layer_id or None)
            pm_status = "ok"
            try:
                self._pm.refresh_weights()
                cal_scale = _forecast_calibration_scale(forecast)
                decision = self._pm.decide(
                    symbol,
                    snapshot,
                    reports,
                    debate,
                    risk,
                    regime,
                    has_position=has_position,
                    position_side=position_side,
                    reasoning_chain=chain,
                    dual_brain=dual_brain,
                    memory_context=memory_context,
                    calibration_scale=cal_scale,
                )
                if pm_id and decision is not None:
                    rec.put_json_artifact(
                        pm_id,
                        {
                            "action": decision.action,
                            "confidence": decision.confidence,
                            "rationale": (decision.rationale or "")[:500],
                        },
                    )
            except Exception:
                pm_status = "error"
                raise
            finally:
                if pm_id:
                    try:
                        rec.end_span(pm_id, status=pm_status)
                    except Exception:
                        pass

            if decision is None:
                state: DecisionState = {
                    "trace_id": trace,
                    "symbol": symbol,
                    "snapshot": snapshot,
                    "forecast": forecast,
                    "research": research,
                    "scenario": scenario,
                    "dual_brain": dual_brain,
                    "regime": regime,
                    "analyst_reports": reports,
                    "debate": debate,
                    "risk": risk,
                    "decision": None,
                    "reasoning_chain": chain,
                    "errors": [],
                }
                return state, None

            if publish and self._bus:
                await self._bus.publish(
                    Event(
                        event_type=EventType.PORTFOLIO_DECISION,
                        trace_id=trace,
                        source="layer4_decision.pm",
                        payload=decision.model_dump(mode="json"),
                    )
                )

            supervisor_id = rec.start_span(
                SpanKind.PHASE, "supervisor", parent_span_id=layer_id or None
            )
            supervisor_status = "ok"
            try:
                errors = self._supervisor.validate_decision(decision)
                intent = None
                if not errors and decision.action != "hold":
                    intent = self._supervisor.to_trade_intent(
                        decision,
                        snapshot,
                        agent_votes=agent_votes,
                        dissent=[n for n in risk.notes if "未批准" in n or "抑制" in n],
                    )
                    if intent and publish and publish_intent and self._bus:
                        await self._bus.publish(
                            Event(
                                event_type=EventType.TRADE_INTENT,
                                trace_id=trace,
                                source="layer4_decision.supervisor",
                                payload=intent.model_dump(mode="json"),
                            )
                        )
                if supervisor_id:
                    intent_type = None
                    if intent is not None:
                        raw_type = getattr(intent, "intent_type", None)
                        intent_type = getattr(raw_type, "value", raw_type)
                    rec.put_json_artifact(
                        supervisor_id,
                        {"errors": errors, "intent_type": intent_type},
                    )
            except Exception:
                supervisor_status = "error"
                raise
            finally:
                if supervisor_id:
                    try:
                        rec.end_span(supervisor_id, status=supervisor_status)
                    except Exception:
                        pass

            if self._memory and decision.reasoning_chain:
                from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

                await self._memory.write(
                    MemoryKind.SHORT,
                    MemoryDoc(
                        kind=MemoryKind.SHORT,
                        symbol=symbol,
                        text=decision.rationale,
                        metadata={"trace_id": trace, "action": decision.action},
                    ),
                )

            state = {
                "trace_id": trace,
                "symbol": symbol,
                "snapshot": snapshot,
                "forecast": forecast,
                "research": research,
                "scenario": scenario,
                "dual_brain": dual_brain,
                "regime": regime,
                "analyst_reports": reports,
                "debate": debate,
                "risk": risk,
                "decision": decision,
                "reasoning_chain": decision.reasoning_chain,
                "errors": errors,
            }
            return state, intent
        except Exception:
            status = "error"
            raise
        finally:
            if layer_id:
                try:
                    rec.end_span(layer_id, status=status)
                except Exception:
                    pass


def _record_agent_report(rec, parent_span_id: str, report) -> None:
    from sigforge.core.observability.analysis_trace.models import SpanKind

    agent_id = rec.start_span(
        SpanKind.AGENT,
        report.agent_id,
        parent_span_id=parent_span_id,
    )
    if not agent_id:
        return
    thesis = report.thesis or ""
    evidence = list(report.evidence or [])[:10]
    rec.put_json_artifact(
        agent_id,
        {
            "agent_id": report.agent_id,
            "bias": report.bias,
            "confidence": report.confidence,
            "thesis": thesis[:500],
            "evidence": evidence,
        },
    )
    rec.end_span(agent_id)


def _record_debate_round(rec, parent_span_id: str, rnd) -> None:
    from sigforge.core.observability.analysis_trace.models import SpanKind

    agent_id = rec.start_span(
        SpanKind.AGENT,
        f"debate_round_{rnd.round_num}",
        parent_span_id=parent_span_id,
    )
    if not agent_id:
        return
    rec.put_json_artifact(
        agent_id,
        {
            "round_num": rnd.round_num,
            "bull_thesis": (rnd.bull_thesis or "")[:500],
            "bear_thesis": (rnd.bear_thesis or "")[:500],
            "bull_confidence": rnd.bull_confidence,
            "bear_confidence": rnd.bear_confidence,
        },
    )
    rec.end_span(agent_id)


def _forecast_calibration_scale(forecast: Forecast | None) -> float:
    """Scale PM aggressiveness from ml-direction OOS calibration quality."""
    if forecast is None:
        return 1.0
    health = forecast.model_health.get("ml-direction") if forecast.model_health else None
    if health and health not in ("ok", "available", "healthy"):
        return 0.85
    ensemble = forecast.model_ensemble or {}
    ml_payload = ensemble.get("ml-direction")
    if isinstance(ml_payload, dict):
        details = ml_payload.get("details") or {}
        brier = details.get("brier_score")
    else:
        brier = ensemble.get("brier_score") or ensemble.get("ml_direction_brier")
    if brier is None:
        return 1.0
    try:
        b = float(brier)
    except (TypeError, ValueError):
        return 1.0
    if b <= 0.18:
        return 1.05
    if b >= 0.28:
        return 0.75
    return 1.0
