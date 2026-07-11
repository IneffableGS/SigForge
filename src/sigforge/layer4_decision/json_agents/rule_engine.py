from __future__ import annotations

from typing import Any

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import ToolContext
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.json_agents.schema import AgentDefinition
from sigforge.layer4_decision.schema import AnalystReport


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
) -> tuple[float, list[str], dict[str, Any]]:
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
    if fc_signal > 0:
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
    if funding is not None:
        if funding > 0.0001:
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


def run(
    definition: AgentDefinition,
    ctx: ToolContext,
    tools: ToolRegistry | None = None,
) -> AnalystReport:
    del tools  # reserved for future rule-tool execution paths

    if definition.id == "trend_follower":
        score, evidence, metadata = _run_trend_follower(definition, ctx)
    elif definition.id == "funding_carry":
        score, evidence, metadata = _run_funding_carry(definition, ctx)
    elif definition.id == "onchain_flow":
        score, evidence, metadata = _run_onchain_flow(definition, ctx)
    else:
        score = 0.0
        evidence = [f"no rule handler for {definition.id}"]
        metadata = {"score": score, "components": {}}

    bias, confidence = _score_to_bias(score)
    if not evidence:
        evidence = ["rule signals unavailable"]

    metadata["engine"] = "rule"
    return AnalystReport(
        agent_id=definition.id,
        bias=bias,
        confidence=confidence,
        thesis=f"{definition.name} rule signal is {bias}",
        evidence=evidence,
        metadata=metadata,
    )
