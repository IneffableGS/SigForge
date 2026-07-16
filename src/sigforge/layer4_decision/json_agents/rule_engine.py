from __future__ import annotations

from time import perf_counter
from typing import Any

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import ToolContext
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.json_agents.schema import AgentDefinition
from sigforge.layer4_decision.schema import AnalystReport

_ERROR_TEXT_LIMIT = 200
_SUMMARY_LIMIT = 80


def _error_text(value: Any) -> str:
    text = str(value)
    if len(text) <= _ERROR_TEXT_LIMIT:
        return text
    return f"{text[:_ERROR_TEXT_LIMIT]}..."


def _tool_result_summary(name: str, data: dict[str, Any]) -> str | None:
    if data.get("empty") is True:
        return "empty"

    if name == "get_forecast_summary":
        trend = data.get("trend")
        conf = data.get("confidence")
        parts: list[str] = []
        if trend is not None:
            parts.append(f"trend={trend}")
        if conf is not None:
            parts.append(f"conf={conf}")
        return " ".join(parts) if parts else None

    if name == "get_scenario_summary":
        bull = data.get("scenario_bull_prob")
        bear = data.get("scenario_bear_prob")
        parts = []
        if bull is not None:
            parts.append(f"bull={bull}")
        if bear is not None:
            parts.append(f"bear={bear}")
        return " ".join(parts) if parts else None

    if name == "get_research_summary":
        sentiment = data.get("sentiment_score")
        if sentiment is not None:
            return f"sentiment={sentiment}"
        summary = data.get("market_summary")
        if isinstance(summary, str) and summary:
            return summary[:_SUMMARY_LIMIT]
        return None

    if name == "datahub_get_funding":
        rate = data.get("funding_rate")
        if rate is not None:
            return f"funding_rate={rate}"
        oi = data.get("open_interest")
        if oi is not None:
            return f"open_interest={oi}"
        return None

    if name == "datahub_get_onchain":
        netflow = data.get("exchange_netflow_proxy")
        if netflow is not None:
            return f"netflow={netflow}"
        whale = data.get("whale_activity")
        if whale is not None:
            return f"whale={whale}"
        return None

    if name == "get_alpha_gate_summary":
        allowed = data.get("allowed")
        if allowed is not None:
            return f"allowed={allowed}"
        return None

    return None


def _snapshot_fetch_needed(definition: AgentDefinition, snapshot: MarketSnapshot | None) -> bool:
    if snapshot is None:
        return True

    missing_ohlcv = not bool(snapshot.ohlcv)
    required = set(definition.required_data_kinds)
    missing_funding = "funding" in required and (
        snapshot.funding_rate is None or snapshot.open_interest is None
    )
    missing_onchain = "onchain" in required and not bool(snapshot.onchain)
    return missing_ohlcv or missing_funding or missing_onchain


async def _call_tool_with_trace(
    tools: ToolRegistry,
    ctx: ToolContext,
    trace: list[dict[str, Any]],
    *,
    name: str,
    args: dict[str, Any],
):
    started = perf_counter()
    result = await tools.call(name, args, ctx)
    latency_ms = round((perf_counter() - started) * 1000, 3)
    entry: dict[str, Any] = {"name": name, "ok": bool(result.ok), "latency_ms": latency_ms}
    if not result.ok and result.error:
        entry["error"] = _error_text(result.error)
    if result.ok and isinstance(result.data, dict):
        summary = _tool_result_summary(name, result.data)
        if summary:
            entry["summary"] = summary[:_SUMMARY_LIMIT]
    trace.append(entry)
    return result, entry


async def _ensure_inputs(
    definition: AgentDefinition,
    ctx: ToolContext,
    tools: ToolRegistry | None,
) -> tuple[ToolContext, dict[str, Any] | None, list[dict[str, Any]]]:
    tool_trace: list[dict[str, Any]] = []
    snapshot = ctx.snapshot if isinstance(ctx.snapshot, MarketSnapshot) else None
    if snapshot is None and hasattr(ctx.snapshot, "model_dump"):
        try:
            snapshot = MarketSnapshot.model_validate(ctx.snapshot.model_dump(mode="json"))
        except Exception:  # noqa: BLE001
            snapshot = None

    working_ctx = ctx.model_copy(update={"snapshot": snapshot})
    indicators: dict[str, Any] | None = None
    if tools is None:
        return working_ctx, indicators, tool_trace

    declared_tools = set(definition.tools)
    has_snapshot_tool = "datahub_get_snapshot" in declared_tools

    if has_snapshot_tool and _snapshot_fetch_needed(definition, snapshot):
        symbol = working_ctx.symbol or (snapshot.symbol if snapshot else "")
        timeframe = snapshot.timeframe if snapshot else "1h"
        result, trace_entry = await _call_tool_with_trace(
            tools,
            working_ctx,
            tool_trace,
            name="datahub_get_snapshot",
            args={"symbol": symbol, "timeframe": timeframe},
        )
        if result.ok:
            if isinstance(result.data, dict):
                try:
                    snapshot = MarketSnapshot.model_validate(result.data)
                except Exception as exc:  # noqa: BLE001
                    trace_entry["ok"] = False
                    trace_entry["error"] = _error_text(f"invalid snapshot payload: {exc}")
            else:
                trace_entry["ok"] = False
                trace_entry["error"] = "invalid snapshot payload"
        working_ctx = working_ctx.model_copy(update={"snapshot": snapshot})

    if "compute_indicators" in declared_tools:
        ohlcv = ohlcv_bars_to_dicts(getattr(snapshot, "ohlcv", []) or [])
        result, trace_entry = await _call_tool_with_trace(
            tools,
            working_ctx,
            tool_trace,
            name="compute_indicators",
            args={"ohlcv": ohlcv},
        )
        if result.ok and isinstance(result.data, dict):
            indicators = result.data
        else:
            indicators = {}
            if result.ok:
                trace_entry["ok"] = False
                trace_entry["error"] = "invalid indicators payload"

    if "get_forecast_summary" in declared_tools:
        await _call_tool_with_trace(
            tools,
            working_ctx,
            tool_trace,
            name="get_forecast_summary",
            args={},
        )

    if "get_scenario_summary" in declared_tools:
        await _call_tool_with_trace(
            tools,
            working_ctx,
            tool_trace,
            name="get_scenario_summary",
            args={},
        )

    if "get_research_summary" in declared_tools:
        await _call_tool_with_trace(
            tools,
            working_ctx,
            tool_trace,
            name="get_research_summary",
            args={},
        )

    if "datahub_get_funding" in declared_tools and (
        snapshot is None
        or snapshot.funding_rate is None
        or snapshot.open_interest is None
    ):
        result, _ = await _call_tool_with_trace(
            tools,
            working_ctx,
            tool_trace,
            name="datahub_get_funding",
            args={},
        )
        if result.ok and isinstance(result.data, dict) and snapshot is not None:
            updates: dict[str, Any] = {}
            if "funding_rate" in result.data and snapshot.funding_rate is None:
                updates["funding_rate"] = result.data["funding_rate"]
            if "open_interest" in result.data and snapshot.open_interest is None:
                updates["open_interest"] = result.data["open_interest"]
            if updates:
                snapshot = snapshot.model_copy(update=updates)
                working_ctx = working_ctx.model_copy(update={"snapshot": snapshot})

    if "datahub_get_onchain" in declared_tools and (
        snapshot is None or not bool(snapshot.onchain)
    ):
        result, _ = await _call_tool_with_trace(
            tools,
            working_ctx,
            tool_trace,
            name="datahub_get_onchain",
            args={},
        )
        if result.ok and isinstance(result.data, dict) and snapshot is not None:
            snapshot = snapshot.model_copy(update={"onchain": result.data})
            working_ctx = working_ctx.model_copy(update={"snapshot": snapshot})

    return working_ctx, indicators, tool_trace


def _score_to_bias(score: float) -> tuple[str, float]:
    if score >= 0.25:
        return "long", min(0.5 + score, 0.95)
    if score <= -0.25:
        return "short", min(0.5 + abs(score), 0.95)
    return "neutral", 0.4


def _weight(definition: AgentDefinition, key: str) -> float:
    value = definition.scoring_weights.get(key, 0.0)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _forecast_signal(forecast: Forecast | None) -> float:
    if forecast is None:
        return 0.0
    if forecast.trend == "up":
        return 1.0
    if forecast.trend == "down":
        return -1.0
    return 0.0


def _run_trend_follower(
    definition: AgentDefinition,
    ctx: ToolContext,
    *,
    indicators: dict[str, Any] | None,
) -> tuple[float, list[str], dict[str, Any]]:
    if indicators is None:
        ohlcv = ohlcv_bars_to_dicts(getattr(ctx.snapshot, "ohlcv", []) or [])
        indicators = compute_indicators(ohlcv)
    evidence: list[str] = []
    score = 0.0
    components: dict[str, float] = {}

    ma20 = indicators.get("ma20")
    ma50 = indicators.get("ma50")
    ma_signal = 0.0
    if ma20 is not None and ma50 is not None:
        if ma20 > ma50:
            ma_signal = 1.0
            evidence.append(f"MA20 {ma20:.2f} above MA50 {ma50:.2f}")
        elif ma20 < ma50:
            ma_signal = -1.0
            evidence.append(f"MA20 {ma20:.2f} below MA50 {ma50:.2f}")
    ma_weight = _weight(definition, "ma_trend")
    score += ma_signal * ma_weight
    components["ma_trend"] = ma_signal * ma_weight

    rsi_value = indicators.get("rsi")
    rsi_signal = 0.0
    if rsi_value is not None:
        if rsi_value < 35:
            rsi_signal = 1.0
            evidence.append(f"RSI oversold ({rsi_value:.1f})")
        elif rsi_value > 65:
            rsi_signal = -1.0
            evidence.append(f"RSI overbought ({rsi_value:.1f})")
    rsi_weight = _weight(definition, "rsi")
    score += rsi_signal * rsi_weight
    components["rsi"] = rsi_signal * rsi_weight

    fc_signal = _forecast_signal(ctx.forecast)
    fc_weight = _weight(definition, "forecast_align")
    score += fc_signal * fc_weight
    components["forecast_align"] = fc_signal * fc_weight
    if fc_weight > 0 and ctx.forecast is None:
        evidence.append("forecast:missing")
    elif fc_signal > 0:
        evidence.append("Forecast trend up")
    elif fc_signal < 0:
        evidence.append("Forecast trend down")

    meta = {
        "score": score,
        "components": components,
        "indicators": indicators,
    }
    return score, evidence, meta


def _run_funding_carry(
    definition: AgentDefinition,
    ctx: ToolContext,
) -> tuple[float, list[str], dict[str, Any]]:
    funding = getattr(ctx.snapshot, "funding_rate", None)
    open_interest = getattr(ctx.snapshot, "open_interest", None)

    evidence: list[str] = []
    score = 0.0
    components: dict[str, float] = {}

    funding_signal = 0.0
    if funding is None:
        evidence.append("funding:missing")
    elif funding > 0.0001:
        funding_signal = -1.0
        evidence.append(f"Funding elevated ({funding:.5f})")
    elif funding < -0.0001:
        funding_signal = 1.0
        evidence.append(f"Funding negative ({funding:.5f})")
    funding_weight = _weight(definition, "funding_rate")
    score += funding_signal * funding_weight
    components["funding_rate"] = funding_signal * funding_weight

    oi_signal = 0.0
    if open_interest is not None and funding_signal != 0:
        oi_signal = funding_signal
        evidence.append(f"Open interest confirms carry crowding ({open_interest:,.0f})")
    oi_weight = _weight(definition, "open_interest")
    score += oi_signal * oi_weight
    components["open_interest"] = oi_signal * oi_weight

    fc_signal = _forecast_signal(ctx.forecast)
    fc_weight = _weight(definition, "forecast_align")
    score += fc_signal * fc_weight
    components["forecast_align"] = fc_signal * fc_weight
    if fc_signal > 0:
        evidence.append("Forecast trend up")
    elif fc_signal < 0:
        evidence.append("Forecast trend down")

    meta = {
        "score": score,
        "components": components,
        "funding_rate": funding,
        "open_interest": open_interest,
    }
    return score, evidence, meta


def _run_onchain_flow(
    definition: AgentDefinition,
    ctx: ToolContext,
) -> tuple[float, list[str], dict[str, Any]]:
    onchain = getattr(ctx.snapshot, "onchain", None) or {}

    evidence: list[str] = []
    score = 0.0
    components: dict[str, float] = {}

    netflow = onchain.get("exchange_netflow_proxy")
    netflow_signal = 0.0
    if isinstance(netflow, (int, float)):
        if netflow > 0:
            netflow_signal = 1.0
            evidence.append(f"Exchange netflow proxy positive ({netflow:,.0f})")
        elif netflow < 0:
            netflow_signal = -1.0
            evidence.append(f"Exchange netflow proxy negative ({netflow:,.0f})")
    netflow_weight = _weight(definition, "exchange_netflow")
    score += netflow_signal * netflow_weight
    components["exchange_netflow"] = netflow_signal * netflow_weight

    whale = onchain.get("whale_activity")
    whale_signal = 0.0
    if whale == "accumulating":
        whale_signal = 1.0
        evidence.append("Whales accumulating")
    elif whale == "distributing":
        whale_signal = -1.0
        evidence.append("Whales distributing")
    whale_weight = _weight(definition, "whale_activity")
    score += whale_signal * whale_weight
    components["whale_activity"] = whale_signal * whale_weight

    if not isinstance(netflow, (int, float)) and whale not in ("accumulating", "distributing"):
        evidence.append("onchain:missing")

    dominance = onchain.get("btc_dominance_pct")
    dom_signal = 0.0
    if isinstance(dominance, (int, float)):
        if dominance >= 55:
            dom_signal = 1.0
            evidence.append(f"BTC dominance strong ({dominance:.1f}%)")
        elif dominance <= 45:
            dom_signal = -1.0
            evidence.append(f"BTC dominance weak ({dominance:.1f}%)")
    dom_weight = _weight(definition, "btc_dominance")
    score += dom_signal * dom_weight
    components["btc_dominance"] = dom_signal * dom_weight

    meta = {
        "score": score,
        "components": components,
        "onchain": onchain,
    }
    return score, evidence, meta


def _rule_calc_steps(
    definition_id: str,
    score: float,
    metadata: dict[str, Any],
) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    indicators = metadata.get("indicators") or {}
    if definition_id == "trend_follower":
        ma20 = indicators.get("ma20")
        ma50 = indicators.get("ma50")
        ma_signal = 0.0
        if ma20 is not None and ma50 is not None:
            if ma20 > ma50:
                ma_signal = 1.0
            elif ma20 < ma50:
                ma_signal = -1.0
        steps.append({"op": "ma_signal", "value": ma_signal})
        rsi_value = indicators.get("rsi")
        rsi_signal = 0.0
        if rsi_value is not None:
            if rsi_value < 35:
                rsi_signal = 1.0
            elif rsi_value > 65:
                rsi_signal = -1.0
        steps.append({"op": "rsi_signal", "value": rsi_signal})
    for op, value in (metadata.get("components") or {}).items():
        steps.append({"op": op, "value": value})
    steps.append({"op": "score", "value": score})
    return steps


def _record_rule_calc(definition_id: str, score: float, metadata: dict[str, Any]) -> None:
    from sigforge.core.observability.analysis_trace.context import get_recorder
    from sigforge.core.observability.analysis_trace.models import SpanKind
    from sigforge.core.observability.analysis_trace.recorder import NullRecorder

    rec = get_recorder()
    if isinstance(rec, NullRecorder) or not getattr(rec, "_capture_calc", True):
        return
    calc_id = rec.start_span(SpanKind.CALC, f"rule:{definition_id}")
    if not calc_id:
        return
    try:
        steps = _rule_calc_steps(definition_id, score, metadata)
        rec.record_calc_steps(calc_id, steps)
        rec.end_span(calc_id, status="ok")
    except Exception:
        try:
            rec.end_span(calc_id, status="error")
        except Exception:
            pass


async def run(
    definition: AgentDefinition,
    ctx: ToolContext,
    tools: ToolRegistry | None = None,
) -> AnalystReport:
    prepared_ctx, indicators, tool_trace = await _ensure_inputs(definition, ctx, tools)

    if definition.id == "trend_follower":
        score, evidence, metadata = _run_trend_follower(
            definition,
            prepared_ctx,
            indicators=indicators,
        )
    elif definition.id == "funding_carry":
        score, evidence, metadata = _run_funding_carry(definition, prepared_ctx)
    elif definition.id == "onchain_flow":
        score, evidence, metadata = _run_onchain_flow(definition, prepared_ctx)
    else:
        score = 0.0
        evidence = [f"no rule handler for {definition.id}"]
        metadata = {"score": score, "components": {}}

    bias, confidence = _score_to_bias(score)
    if not evidence:
        evidence = ["rule signals unavailable"]

    _record_rule_calc(definition.id, score, metadata)

    metadata["engine"] = "rule"
    metadata["tool_trace"] = tool_trace
    return AnalystReport(
        agent_id=definition.id,
        bias=bias,
        confidence=confidence,
        thesis=f"{definition.name} rule signal is {bias}",
        evidence=evidence,
        metadata=metadata,
    )
