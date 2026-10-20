from __future__ import annotations

import asyncio
import logging

from typing import TYPE_CHECKING, Any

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
from sigforge.layer2_forecast.regime_engine_v2 import detect_regime, detect_regime_with_probability
from sigforge.layer4_decision.portfolio_advisor import PortfolioAdvisor
from sigforge.layer4_decision.schema import ReasoningStep
from sigforge.layer4_decision.state import DecisionState
from sigforge.contracts.intent import TradeIntent
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer3_scenario.schema import ScenarioForecast
from sigforge.layer1_data.models import MarketSnapshot

if TYPE_CHECKING:
    from sigforge.core.event_bus.protocol import EventBus
    from sigforge.layer6_memory.facade import MemoryFacade
    from sigforge.layer6_memory.store import MemoryStore
    from sigforge.layer4_decision.json_agents.runner import JsonAgentRunner
    from sigforge.layer4_decision.runtime.facade import AgentRuntime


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
        agent_runtime_enabled: bool | None = None,
        memory_layers_enabled: bool | None = None,
        ai_output_governance_enabled: bool | None = None,
        session_timeout_sec: float = 300.0,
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
        self._json_runner = json_runner
        self._json_seats = list(json_seats or [])
        self._agent_runtime_enabled = agent_runtime_enabled
        self._memory_layers_enabled = memory_layers_enabled
        self._ai_output_governance_enabled = ai_output_governance_enabled
        self._session_timeout_sec = float(session_timeout_sec)
        self._regime_v2_enabled = False
        self._portfolio_advisor: PortfolioAdvisor | None = None
        self._runtime: AgentRuntime | None = None
        self._memory_facade: MemoryFacade | None = None
        # Supervisor governance mirrors resolved flag (rebuilt via _get_supervisor)
        self._supervisor = ExecutionSupervisorAgent(
            governance_enabled=bool(ai_output_governance_enabled)
            if ai_output_governance_enabled is not None
            else False
        )

    def _runtime_enabled(self) -> bool:
        if self._agent_runtime_enabled is not None:
            return bool(self._agent_runtime_enabled)
        from sigforge.core.config.settings import AiRuntimeSettings
        from sigforge.layer4_decision.runtime.flags import resolve_m5_flags

        return resolve_m5_flags(AiRuntimeSettings()).agent_runtime

    def _memory_layers_on(self) -> bool:
        """MemoryFacade path requires MEMORY_LAYERS (+ Runtime dependency via flag graph)."""
        if self._memory_layers_enabled is not None:
            return bool(self._memory_layers_enabled) and self._runtime_enabled()
        from sigforge.core.config.settings import AiRuntimeSettings
        from sigforge.layer4_decision.runtime.flags import resolve_m5_flags

        flags = resolve_m5_flags(AiRuntimeSettings())
        return flags.memory_layers

    def _ai_output_governance_on(self) -> bool:
        if self._ai_output_governance_enabled is not None:
            return bool(self._ai_output_governance_enabled) and self._runtime_enabled()
        from sigforge.core.config.settings import AiRuntimeSettings
        from sigforge.layer4_decision.runtime.flags import resolve_m5_flags

        return resolve_m5_flags(AiRuntimeSettings()).ai_output_governance

    def _get_supervisor(self) -> ExecutionSupervisorAgent:
        on = self._ai_output_governance_on()
        if getattr(self._supervisor, "_governance_enabled", False) != on:
            self._supervisor = ExecutionSupervisorAgent(governance_enabled=on)
        return self._supervisor

    def _get_memory_facade(self) -> MemoryFacade:
        if self._memory_facade is None:
            from sigforge.layer6_memory.facade import MemoryFacade

            if self._memory is None:
                raise RuntimeError("MemoryFacade requires MemoryStore")
            self._memory_facade = MemoryFacade(self._memory)
        return self._memory_facade

    def _get_runtime(self) -> AgentRuntime:
        if self._runtime is None:
            from sigforge.layer4_decision.runtime.facade import AgentRuntime

            self._runtime = AgentRuntime(session_timeout_sec=self._session_timeout_sec)
        return self._runtime

    async def _memory_write_working(
        self,
        *,
        text: str,
        symbol: str,
        correlation_id: str,
        metadata: dict | None = None,
        source_agent_id: str | None = None,
    ) -> None:
        """Mid-pipeline / post-decision notes → Working only under MEMORY_LAYERS (C-M5-10)."""
        from sigforge.layer4_decision.runtime.session import current_session_id
        from sigforge.layer6_memory.layers import MemoryLayer
        from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

        session_id = current_session_id()
        if not session_id:
            # Without Runtime session, fall back to legacy store (do not invent Episodic)
            if self._memory:
                await self._memory.write(
                    MemoryKind.SHORT,
                    MemoryDoc(
                        kind=MemoryKind.SHORT,
                        symbol=symbol,
                        text=text,
                        metadata={**(metadata or {}), "trace_id": correlation_id},
                    ),
                )
            return
        await self._get_memory_facade().write(
            MemoryLayer.WORKING,
            MemoryDoc(
                kind=MemoryKind.SHORT,
                symbol=symbol,
                text=text,
                metadata=dict(metadata or {}),
            ),
            caller_role="runtime",
            session_id=session_id,
            correlation_id=correlation_id,
            symbol=symbol,
            source_agent_id=source_agent_id,
        )

    async def _memory_recall_context(
        self, *, symbol: str, debate_bias: str, correlation_id: str
    ) -> tuple[str, str, bool]:
        """Returns (memory_context, recall_summary, had_docs)."""
        from sigforge.layer4_decision.runtime.session import current_session_id
        from sigforge.layer6_memory.layers import MemoryLayer
        from sigforge.layer6_memory.schema import MemoryKind

        del correlation_id
        if self._memory_layers_on() and self._memory:
            facade = self._get_memory_facade()
            session_id = current_session_id() or ""
            docs = await facade.query(
                MemoryLayer.EPISODIC,
                f"{symbol} {debate_bias} trading outcome",
                k=3,
                caller_role="runtime",
                session_id=session_id or None,
                symbol=symbol,
                allowed_symbols=frozenset({symbol}),
            )
            if not docs and session_id:
                docs = await facade.recent(
                    MemoryLayer.WORKING,
                    symbol,
                    n=3,
                    caller_role="runtime",
                    session_id=session_id,
                )
        elif self._memory:
            docs = await self._memory.query(
                MemoryKind.REFLECTION,
                f"{symbol} {debate_bias} trading outcome",
                k=3,
            )
            if not docs:
                docs = await self._memory.recent(MemoryKind.SHORT, symbol, n=3)
        else:
            docs = []

        if docs:
            memory_context = " | ".join(d.text[:160] for d in docs)
            return memory_context, memory_context[:240], True
        return "", "memory.query: no prior reflections (empty recall)", False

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
        alpha_signals: list | None = None,
        alpha_resolver: Any | None = None,
        venue_min_size_pct: float | None = None,
        event_shock: dict | None = None,
    ) -> tuple[DecisionState, TradeIntent | None]:
        if not self._runtime_enabled():
            return await self._analyze_impl(
                symbol,
                snapshot,
                forecast,
                research,
                scenario,
                trace_id=trace_id,
                has_position=has_position,
                position_side=position_side,
                publish=publish,
                publish_intent=publish_intent,
                debate_llm_enabled=debate_llm_enabled,
                alpha_signals=alpha_signals,
                alpha_resolver=alpha_resolver,
                venue_min_size_pct=venue_min_size_pct,
                event_shock=event_shock,
            )

        from sigforge.layer4_decision.runtime.agent_sm import SessionStatus

        correlation_id = trace_id or new_trace_id()

        async def _pipeline():
            return await self._analyze_impl(
                symbol,
                snapshot,
                forecast,
                research,
                scenario,
                trace_id=correlation_id,
                has_position=has_position,
                position_side=position_side,
                publish=publish,
                publish_intent=publish_intent,
                debate_llm_enabled=debate_llm_enabled,
                alpha_signals=alpha_signals,
                alpha_resolver=alpha_resolver,
                venue_min_size_pct=venue_min_size_pct,
                event_shock=event_shock,
            )

        result = await self._get_runtime().run_session(
            correlation_id=correlation_id,
            symbol=symbol,
            pipeline=_pipeline,
        )
        if result.status is SessionStatus.ABORTED:
            state: DecisionState = result.decision_state or {
                "trace_id": correlation_id,
                "symbol": symbol,
                "errors": [result.abort_reason or "aborted"],
                "decision": None,
            }
            return state, None
        return result.decision_state, result.trade_intent

    async def _analyze_impl(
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
        alpha_signals: list | None = None,
        alpha_resolver: Any | None = None,
        venue_min_size_pct: float | None = None,
        event_shock: dict | None = None,
    ) -> tuple[DecisionState, TradeIntent | None]:
        """Legacy L4 pipeline implementation (input source for Runtime; C-M5-20)."""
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

                regime_probability = None
                if getattr(self, '_regime_v2_enabled', False):
                    assessment = detect_regime_with_probability(snapshot)
                    regime = assessment.dominant_regime
                    regime_probability = assessment.regime_probability
                else:
                    regime = detect_regime(snapshot)
                dual_brain = compute_dual_brain(forecast, scenario)

                # ADR-0304: soft portfolio advisory (advisory-only, never touches hard sizing)
                portfolio_advice = None
                if self._portfolio_advisor is not None:
                    closes = {symbol: [bar.close for bar in snapshot.ohlcv]} if snapshot.ohlcv else {}
                    if closes:
                        portfolio_advice = self._portfolio_advisor.advise(closes)

                for report in reports:
                    if analysts_id:
                        _record_agent_report(rec, analysts_id, report)
                    if self._memory:
                        meta = {
                            "trace_id": trace,
                            "agent_id": report.agent_id,
                            "bias": report.bias,
                            "confidence": report.confidence,
                        }
                        text = f"{report.agent_id}: {report.thesis[:240]}"
                        if self._memory_layers_on():
                            # Mid-pipeline EXPERIENCE → Working (not Episodic; C-M5-10)
                            await self._memory_write_working(
                                text=text,
                                symbol=symbol,
                                correlation_id=trace,
                                metadata=meta,
                                source_agent_id=report.agent_id,
                            )
                        else:
                            from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

                            await self._memory.write(
                                MemoryKind.EXPERIENCE,
                                MemoryDoc(
                                    kind=MemoryKind.EXPERIENCE,
                                    symbol=symbol,
                                    text=text,
                                    metadata=meta,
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
                memory_context, recall_summary, had_docs = await self._memory_recall_context(
                    symbol=symbol,
                    debate_bias=debate.bias,
                    correlation_id=trace,
                )
                chain.append(
                    ReasoningStep(
                        agent_id="memory",
                        step="memory_recall",
                        summary=recall_summary,
                        confidence=0.55 if had_docs else 0.35,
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
                    regime_probability=regime_probability,
                    position_side=position_side,
                    reasoning_chain=chain,
                    dual_brain=dual_brain,
                    memory_context=memory_context,
                    calibration_scale=cal_scale,
                    venue_min_size_pct=venue_min_size_pct,
                    event_shock=event_shock,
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
                    "portfolio_advice": portfolio_advice.to_metadata() if portfolio_advice else None,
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
                supervisor = self._get_supervisor()
                governance_level = None
                if self._ai_output_governance_on() and decision.action != "hold":
                    from sigforge.layer4_decision.runtime.output_level_gate import (
                        OutputLevelGate,
                        promote_to_l3_candidate,
                    )

                    # Pipeline complete ≠ L3; explicit promote from PM (≤L2) only
                    gate = OutputLevelGate()
                    base = gate.default_level_for_step("portfolio_manager")
                    promo = promote_to_l3_candidate(
                        current=base,
                        reason="supervisor_entry",
                        correlation_id=trace,
                    )
                    if promo.promoted:
                        governance_level = promo.governance_level
                        chain.append(
                            ReasoningStep(
                                agent_id="runtime",
                                step="promote_l3",
                                summary=f"promoted {base.name}→L3 ({promo.reason})",
                                confidence=decision.confidence,
                            )
                        )
                        if publish and self._bus:
                            from sigforge.layer4_decision.runtime.cognitive_events import (
                                build_l3_candidate_event,
                                publish_cognitive,
                            )

                            await publish_cognitive(
                                self._bus,
                                build_l3_candidate_event(
                                    correlation_id=trace,
                                    symbol=symbol,
                                    action=decision.action,
                                    governance_level=int(governance_level),
                                ),
                            )
                    else:
                        governance_level = promo.governance_level

                errors = supervisor.validate_decision(
                    decision, governance_level=governance_level
                )
                intent = None
                resolved_alpha = None
                if alpha_resolver is not None:
                    # Phase C: resolve eligible alpha once BEFORE the TRADE_INTENT
                    # publish so alpha_ref can ride on the intent. Advisory only;
                    # any resolver failure fails closed (no shadow) and never
                    # blocks the council path.
                    try:
                        resolved_alpha = alpha_resolver(symbol, regime)
                    except Exception:  # noqa: BLE001 - fail-closed, never block
                        resolved_alpha = None
                if not errors and decision.action != "hold":
                    intent = supervisor.to_trade_intent(
                        decision,
                        snapshot,
                        agent_votes=agent_votes,
                        dissent=[n for n in risk.notes if "未批准" in n or "抑制" in n],
                        governance_level=governance_level,
                        correlation_id=trace,
                    )
                    if intent is not None and (
                        alpha_signals is not None or resolved_alpha is not None
                    ):
                        from sigforge.layer7_evolution.alpha.runtime_factory import (
                            propagate_alpha_ref,
                        )

                        intent = propagate_alpha_ref(
                            intent,
                            symbol=symbol,
                            alpha_signals=alpha_signals,
                            resolved=resolved_alpha,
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
                if self._ai_output_governance_on() and publish and self._bus:
                    from sigforge.layer4_decision.runtime.cognitive_events import (
                        build_supervisor_result_event,
                        publish_cognitive,
                    )

                    await publish_cognitive(
                        self._bus,
                        build_supervisor_result_event(
                            correlation_id=trace,
                            symbol=symbol,
                            accepted=intent is not None,
                            errors=errors,
                            intent_id=getattr(intent, "intent_id", None) if intent else None,
                        ),
                    )
                if supervisor_id:
                    intent_type = None
                    if intent is not None:
                        raw_type = getattr(intent, "intent_type", None)
                        intent_type = getattr(raw_type, "value", raw_type)
                    rec.put_json_artifact(
                        supervisor_id,
                        {
                            "errors": errors,
                            "intent_type": intent_type,
                            "governance_level": (
                                int(governance_level) if governance_level is not None else None
                            ),
                        },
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
                meta = {"trace_id": trace, "action": decision.action}
                if self._memory_layers_on():
                    await self._memory_write_working(
                        text=decision.rationale,
                        symbol=symbol,
                        correlation_id=trace,
                        metadata=meta,
                        source_agent_id="portfolio_manager",
                    )
                else:
                    from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind

                    await self._memory.write(
                        MemoryKind.SHORT,
                        MemoryDoc(
                            kind=MemoryKind.SHORT,
                            symbol=symbol,
                            text=decision.rationale,
                            metadata=meta,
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
                "portfolio_advice": portfolio_advice.to_metadata() if portfolio_advice else None,
                "analyst_reports": reports,
                "debate": debate,
                "risk": risk,
                "decision": decision,
                "reasoning_chain": decision.reasoning_chain,
                "errors": errors,
            }
            if alpha_signals is not None:
                state["alpha_signals"] = alpha_signals
                from sigforge.layer7_evolution.alpha.shadow_comparison import (
                    attach_alpha_shadow,
                )

                attach_alpha_shadow(state, alpha_signals)
            elif alpha_resolver is not None:
                from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import (
                    attach_resolved_alpha,
                )

                if resolved_alpha is None:
                    try:
                        resolved_alpha = alpha_resolver(symbol, regime)
                    except Exception:  # noqa: BLE001 - fail-closed, never block
                        resolved_alpha = None
                if resolved_alpha is not None:
                    attach_resolved_alpha(state, resolved_alpha)
            if state.get("alpha_signals"):
                # Wave M Phase 2/3: advisory multi-alpha combination context
                # with regime/weight wiring. Only when eligible signals exist;
                # never produces an edge; default (no sources) == equal weights.
                from sigforge.layer7_evolution.alpha.combination import (
                    attach_routed_combination_to_state,
                )

                attach_routed_combination_to_state(state, regime=regime)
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
