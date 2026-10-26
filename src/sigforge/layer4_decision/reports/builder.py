from __future__ import annotations

import asyncio

from datetime import datetime, timezone

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer4_decision.reports.narrative import build_cio_narrative
from sigforge.layer3_research.schema import Research
from sigforge.layer1_data.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.reports.provenance import build_provenance
from sigforge.layer4_decision.reports.schema import (
    AgentSummary,
    AnalysisReport,
    CommitteeSection,
    CoreConclusion,
    DataPerspective,
    IntelligenceSection,
    ScenarioSection,
    TradeHint,
    WatchPlan,
)
from sigforge.layer4_decision.reports.tool_trace import compress_tool_trace
from sigforge.layer4_decision.schema import AnalystReport, DebateConclusion, TradeDecision
from sigforge.layer4_decision.state import DecisionState
from sigforge.contracts.intent import TradeIntent
from sigforge.layer1_data.quality import assess_data_quality


def _news_digest_text(research: Research | None, snapshot: MarketSnapshot) -> str:
    if research and research.news_signal is not None:
        parts = [
            f"news_signal={research.news_signal:+.2f}",
            f"headlines={research.news_headline_count}",
        ]
        if research.market_summary and "news_digest" in research.market_summary:
            # Prefer digest segment from merged summaries
            for seg in research.market_summary.split(" | "):
                if "news_digest" in seg:
                    return f"{seg} ({', '.join(parts)})"
        return f"RSS/情报摘要 ({', '.join(parts)})"
    n = len(snapshot.news or [])
    if n:
        return f"快照含 {n} 条新闻标题（未单独计算 news_signal）"
    return "无新闻条目"


def _bias_to_trend(bias: str, forecast: Forecast | None) -> str:
    if forecast and forecast.trend in {"up", "down", "flat"}:
        if bias == "neutral" and forecast.trend == "flat":
            return "flat"
        if bias == "long" and forecast.trend == "up":
            return "up"
        if bias == "short" and forecast.trend == "down":
            return "down"
    if bias == "long":
        return "up"
    if bias == "short":
        return "down"
    return "uncertain"


def _core_bias(debate: DebateConclusion | None, decision: TradeDecision | None) -> str:
    if decision and decision.action in {"open_long", "add"}:
        return "bullish"
    if decision and decision.action in {"open_short", "reduce", "close"}:
        return "bearish"
    if debate:
        if debate.bias == "long":
            return "bullish"
        if debate.bias == "short":
            return "bearish"
    return "neutral"


def _bb_position(price: float, indicators: dict) -> str | None:
    upper, lower, mid = indicators.get("bb_upper"), indicators.get("bb_lower"), indicators.get("bb_mid")
    if not all(v is not None for v in (upper, lower, mid)):
        return None
    if price >= upper:
        return "above_upper"
    if price <= lower:
        return "below_lower"
    if price >= mid:
        return "upper_half"
    return "lower_half"


def _sparkline(closes: list[float], width: int = 24) -> str:
    if len(closes) < 2:
        return ""
    sample = closes[-width:]
    lo, hi = min(sample), max(sample)
    if hi == lo:
        return "─" * len(sample)
    chars = "▁▂▃▄▅▆▇█"
    out = []
    for c in sample:
        idx = int((c - lo) / (hi - lo) * (len(chars) - 1))
        out.append(chars[idx])
    return "".join(out)


def _agreement(reports: list[AnalystReport]) -> float:
    if not reports:
        return 0.0
    longs = sum(1 for r in reports if r.bias == "long")
    shorts = sum(1 for r in reports if r.bias == "short")
    majority = max(longs, shorts, len(reports) - longs - shorts)
    return majority / len(reports)


def _format_data_gate_line(metadata: dict) -> str | None:
    gate = metadata.get("data_gate")
    if not gate or not isinstance(gate, dict):
        return None
    verdict = gate.get("verdict", "—")
    core = gate.get("core_score", "—")
    ctx = gate.get("context_score", "—")
    reasons = gate.get("reasons") or []
    reasons_txt = ", ".join(str(r) for r in reasons)
    return f"数据门禁: verdict={verdict} core={core} ctx={ctx} reasons=[{reasons_txt}]"


def _format_source_health_line(metadata: dict) -> str | None:
    """This run's failed / degraded inputs plus the latest external probe digest."""
    parts: list[str] = []
    sources = metadata.get("sources") or {}
    run_failed = sorted(
        key for key, meta in sources.items()
        if isinstance(meta, dict) and (meta.get("error") or meta.get("degraded"))
    )
    if run_failed:
        parts.append("本次取数失败/降级: " + ", ".join(run_failed))
    digest = metadata.get("source_health")
    if isinstance(digest, dict):
        failing = [f"{f.get('name') or f.get('source_id')}({f.get('status')})" for f in digest.get("failing") or []]
        probe = "外部源探测: " + (", ".join(failing) if failing else "无故障")
        if digest.get("stale"):
            probe += "（探测结果已过期）"
        parts.append(probe)
    return " · ".join(parts) or None


_STATE_ZH = {"trending": "趋势", "ranging": "震荡", "high_volatility": "高波动"}


def _format_regime_state_line(snapshot: MarketSnapshot) -> str:
    """Canonical market-state judgement with the condition that would invalidate it."""
    from sigforge.layer2_forecast.regime_engine_v3 import WARMUP_BARS, describe_state

    described = describe_state(snapshot)
    if described is None:
        return f"市场状态: 预热中（{len(snapshot.ohlcv)}/{WARMUP_BARS} 根 K 线，不下结论）"
    name = _STATE_ZH.get(described["state"], described["state"])
    if described["direction"]:
        name += "上行" if described["direction"] == "up" else "下行"
    inv = described["invalidation"]
    return (f"市场状态: {name}（置信度 {described['confidence']:.0%}）· 失效条件: {inv['condition']}"
            f"（当前 {inv['metric']}={inv['value']}，距阈值 {inv['distance']}）")


def _dissent(reports: list[AnalystReport], limit: int = 3) -> list[str]:
    if not reports:
        return []
    avg_conf = sum(r.confidence for r in reports) / len(reports)
    scored = sorted(reports, key=lambda r: abs(r.confidence - avg_conf), reverse=True)
    return [f"{r.agent_id}: {r.bias} ({r.thesis[:60]})" for r in scored[:limit]]


class ReportBuilder:
    @staticmethod
    def build(
      *,
      trace_id: str,
      state: DecisionState,
      intent: TradeIntent | None = None,
  ) -> AnalysisReport:
      snapshot: MarketSnapshot = state["snapshot"]
      forecast: Forecast | None = state.get("forecast")
      research: Research | None = state.get("research")
      debate: DebateConclusion | None = state.get("debate")
      decision: TradeDecision | None = state.get("decision")
      reports: list[AnalystReport] = state.get("analyst_reports") or []
      regime: str = state.get("regime") or "unknown"
      scenario = state.get("scenario")
      dual_brain = state.get("dual_brain") or {}

      quality = assess_data_quality(snapshot)
      indicators = compute_indicators(ohlcv_bars_to_dicts(snapshot.ohlcv))
      ob = snapshot.orderbook or {}
      flow = snapshot.orderflow or {}
      oc = snapshot.onchain or {}
      defi_data = snapshot.defi or {}
      derivatives = snapshot.derivatives or {}
      defi_chains = defi_data.get("chains") or {}
      price = indicators.get("price") or snapshot.mark_price or 0.0
      closes = [b.close for b in snapshot.ohlcv]
      change_pct = None
      if len(closes) >= 2 and closes[-2]:
          change_pct = (closes[-1] - closes[-2]) / closes[-2] * 100

      ma20, ma50 = indicators.get("ma20"), indicators.get("ma50")
      core_bias = _core_bias(debate, decision)
      debate_bias = debate.bias if debate else "neutral"
      conf = decision.confidence if decision else (debate.confidence if debate else 0.45)

      bull_case = debate.rounds[-1].bull_thesis if debate and debate.rounds else "—"
      bear_case = debate.rounds[-1].bear_thesis if debate and debate.rounds else "—"
      debate_summary = debate.summary if debate else "无辩论结论"

      cio = build_cio_narrative(research, debate, decision, snapshot)

      risks: list[str] = []
      catalysts: list[str] = []
      if snapshot.funding_rate is not None and abs(snapshot.funding_rate) > 0.0005:
          risks.append(f"资金费率偏高: {snapshot.funding_rate:.4%}")
      if snapshot.fear_greed_index is not None:
          if snapshot.fear_greed_index >= 75:
              risks.append("FGI 极度贪婪")
          elif snapshot.fear_greed_index <= 25:
              catalysts.append("FGI 极度恐惧，或存反弹机会")
      if quality.score < 60:
          risks.append(f"数据质量偏低 (score={quality.score})")

      support = [indicators.get("low_20") or price * 0.97]
      resistance = [indicators.get("high_20") or price * 1.03]
      if indicators.get("bb_lower"):
          support.append(indicators["bb_lower"])
      if indicators.get("bb_upper"):
          resistance.append(indicators["bb_upper"])

      invalidation = (
          f"收盘价有效跌破 {support[0]:.2f} 则看多逻辑失效"
          if core_bias == "bullish"
          else f"收盘价有效突破 {resistance[0]:.2f} 则看空逻辑失效"
          if core_bias == "bearish"
          else "区间震荡，等待方向选择"
      )

      suggested = decision.action if decision else "hold"
      would_be = intent.intent_type.value if intent else None

      provenance = build_provenance(snapshot=snapshot, forecast=forecast, research=research)

      one_liner = decision.rationale if decision else debate_summary
      if len(one_liner) > 120:
          one_liner = one_liner[:117] + "..."

      scenario_section = None
      if scenario is not None:
          note = dual_brain.get("note", "") if dual_brain else ""
          scenario_section = ScenarioSection(
              enabled=True,
              scenario_bull_prob=scenario.scenario_bull_prob,
              scenario_bear_prob=scenario.scenario_bear_prob,
              agent_consensus=scenario.agent_consensus,
              key_triggers=scenario.key_triggers,
              sentiment_path=scenario.sentiment_path,
              engine=scenario.engine,
              model_divergence_note=note,
          )

      return AnalysisReport(
          trace_id=trace_id,
          symbol=snapshot.symbol,
          timeframe=snapshot.timeframe,
          regime=regime,
          generated_at=datetime.now(timezone.utc),
          data_market_mode=str(snapshot.metadata.get("data_market_mode", "mainnet")),
          execution_profile=str(snapshot.metadata.get("execution_mode", "analysis")),
          core_conclusion=CoreConclusion(
              bias=core_bias,  # type: ignore[arg-type]
              trend=_bias_to_trend(debate_bias, forecast),  # type: ignore[arg-type]
              confidence=conf,
              one_liner=one_liner,
              horizon="short" if (forecast and forecast.horizon <= 12) else "medium",
          ),
          data_perspective=DataPerspective(
              price=price,
              change_pct=change_pct,
              vs_ma20="above" if ma20 and price > ma20 else "below" if ma20 else None,
              vs_ma60="above" if ma50 and price > ma50 else "below" if ma50 else None,
              forecast_trend=forecast.trend if forecast else None,
              forecast_return=forecast.forecast_return if forecast else None,
              direction_prob=forecast.direction_prob if forecast else None,
              direction_prob_status=forecast.direction_prob_status if forecast else None,
              forecast_quantile_low=(forecast.quantiles.get("p10") if forecast else None),
              forecast_quantile_high=(forecast.quantiles.get("p90") if forecast else None),
              forecast_models=forecast.model_health if forecast else {},
              funding_rate=snapshot.funding_rate,
              open_interest=snapshot.open_interest,
              fear_greed_index=snapshot.fear_greed_index,
              rsi=indicators.get("rsi"),
              bb_position=_bb_position(price, indicators),
              mark_price=snapshot.mark_price,
              index_price=snapshot.index_price,
              orderbook_imbalance=ob.get("imbalance"),
              spread_bps=ob.get("spread_bps"),
              orderflow_cvd=flow.get("cvd"),
              onchain_netflow_proxy=oc.get("exchange_netflow_proxy"),
              whale_activity=oc.get("whale_activity"),
              derivatives_long_short_ratio=derivatives.get("long_short_ratio"),
              liquidation_24h_usd=derivatives.get("liquidation_24h_usd"),
              defi_stablecoin_mcap=defi_data.get("stablecoin_mcap_usd"),
              defi_eth_tvl=(defi_chains.get("ethereum") or {}).get("tvl_usd"),
              defi_sol_tvl=(defi_chains.get("solana") or {}).get("tvl_usd"),
              defi_primary_chain=defi_data.get("primary_chain"),
              liquidation_heatmap_bias=derivatives.get("liquidation_heatmap_bias"),
              etf_flow_24h_usd=derivatives.get("etf_flow_24h_usd"),
              active_addresses_24h=oc.get("active_addresses_24h"),
              hyperliquid_whale_alerts=oc.get("hyperliquid_whale_alerts"),
              usd_strength_proxy=(snapshot.macro or {}).get("usd_strength_proxy"),
              treasury_10y_yield_pct=(snapshot.macro or {}).get("treasury_10y_yield_pct"),
              market_type=snapshot.market_type,
              sparkline=_sparkline(closes),
              data_quality=quality,
              data_gate_line=_format_data_gate_line(snapshot.metadata),
              source_health_line=_format_source_health_line(snapshot.metadata),
              regime_state_line=_format_regime_state_line(snapshot),
          ),
          intelligence=IntelligenceSection(
              market_summary=research.market_summary if research else "",
              bull_case=bull_case,
              bear_case=bear_case,
              debate_summary=debate_summary,
              cio_narrative=cio,
              key_events=[e.title for e in (research.key_events if research else [])[:5]],
              risks=risks,
              catalysts=catalysts,
              news_digest=_news_digest_text(research, snapshot),
              news_headlines=[n.title for n in (snapshot.news or [])[:8]],
              news_signal=research.news_signal if research else None,
          ),
          watch_plan=WatchPlan(
              support_levels=[round(x, 2) for x in support if x],
              resistance_levels=[round(x, 2) for x in resistance if x],
              invalidation=invalidation,
              triggers=[
                  f"放量突破 {resistance[0]:.2f}" if core_bias != "bearish" else f"跌破 {support[0]:.2f}",
              ],
              checklist=[
                  "确认数据质量 score ≥ 60" if quality.score < 70 else "数据质量可接受",
                  "核对资金费率与 OI 变化",
                  "关注 FGI 极端值",
              ],
          ),
          committee=CommitteeSection(
              agent_summaries=[
                  AgentSummary(
                      agent_id=r.agent_id,
                      bias=r.bias,
                      confidence=r.confidence,
                      thesis=r.thesis,
                      tool_trace_summary=compress_tool_trace(
                          r.metadata.get("tool_trace") if r.metadata else None
                      ),
                  )
                  for r in reports
              ],
              agreement=_agreement(reports),
              dissent=_dissent(reports),
          ),
          scenario=scenario_section,
          model_divergence=float(dual_brain.get("model_divergence", 0.0)),
          vs_baseline=dual_brain.get("vs_baseline"),
          trade_hint=TradeHint(
              suggested_action=suggested,
              would_be_intent=would_be,
          ),
          provenance=provenance,
      )


async def build_report_async(
    *,
    trace_id: str,
    state: DecisionState,
    intent: TradeIntent | None = None,
) -> AnalysisReport:
    """``ReportBuilder.build`` off the event loop: the CIO narrative is a blocking LLM call."""
    return await asyncio.to_thread(ReportBuilder.build, trace_id=trace_id, state=state, intent=intent)
