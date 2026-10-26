from __future__ import annotations

from sigforge.layer4_decision.reports.schema import AnalysisReport


class ReportRenderer:
    @staticmethod
    def render_markdown(report: AnalysisReport) -> str:
        c = report.core_conclusion
        d = report.data_perspective
        i = report.intelligence
        w = report.watch_plan
        q = d.data_quality

        lines = [
            f"# SigForge 决策仪表盘 — {report.symbol}",
            "",
            f"> trace `{report.trace_id}` · regime `{report.regime}` · "
            f"{report.generated_at.strftime('%Y-%m-%d %H:%M UTC')}",
            "",
            "## 1. 核心结论",
            "",
            f"- **偏向**: {c.bias} · **趋势**: {c.trend} · **置信度**: {c.confidence:.0%}",
            f"- **一句话**: {c.one_liner}",
            "",
            "## 2. 数据视角",
            "",
            f"- 价格: **{d.price:.2f}**"
            + (f" ({d.change_pct:+.2f}%)" if d.change_pct is not None else ""),
            f"- 均线: MA20 {d.vs_ma20 or '—'} · MA60 {d.vs_ma60 or '—'}",
            f"- 预测: {d.forecast_trend or '—'}"
            + (
                f" ({d.forecast_return:+.2%})" if d.forecast_return is not None else ""
            )
            + (
                f" · P(up) {d.direction_prob:.0%}"
                if d.direction_prob is not None
                else (" · P(up) 弃权（无经验证的方向模型）"
                      if (d.direction_prob_status or "").startswith("abstain") else "")
            )
            + (
                f" · 区间 [{d.forecast_quantile_low:.2f}, {d.forecast_quantile_high:.2f}]"
                if d.forecast_quantile_low is not None and d.forecast_quantile_high is not None
                else ""
            ),
            f"- 衍生品: funding {d.funding_rate or '—'} · OI {d.open_interest or '—'}"
            + (
                f" · mark {d.mark_price:.2f} / index {d.index_price:.2f}"
                if d.mark_price is not None and d.index_price is not None
                else ""
            ),
            f"- 盘口: imbalance {d.orderbook_imbalance:+.3f}"
            if d.orderbook_imbalance is not None
            else "- 盘口: —",
            f"- 成交流: CVD {d.orderflow_cvd:+.4f} · spread {d.spread_bps:.1f} bps"
            if d.orderflow_cvd is not None and d.spread_bps is not None
            else (
                f"- 成交流: CVD {d.orderflow_cvd:+.4f}"
                if d.orderflow_cvd is not None
                else "- 成交流: —"
            ),
            f"- 情绪: FGI {d.fear_greed_index or '—'} · RSI {d.rsi:.1f}"
            if d.rsi is not None
            else f"- 情绪: FGI {d.fear_greed_index or '—'}",
            f"- 布林带位置: {d.bb_position or '—'}",
        ]
        if d.sparkline:
            lines.append(f"- K线迷你图: `{d.sparkline}`")
        lines.append(
            f"- 链上资金流: netflow {d.onchain_netflow_proxy:,.0f} · whale {d.whale_activity or '—'}"
            + (f" · HL鲸鱼 {d.hyperliquid_whale_alerts}" if d.hyperliquid_whale_alerts else "")
            if d.onchain_netflow_proxy is not None
            else f"- 链上资金流: whale {d.whale_activity or '—'}"
            if d.whale_activity
            else "- 链上资金流: —"
        )
        lines.append(
            f"- 衍生品结构: L/S {d.derivatives_long_short_ratio:.2f} · 清算24h ${d.liquidation_24h_usd:,.0f}"
            + (f" · 热力图 {d.liquidation_heatmap_bias}" if d.liquidation_heatmap_bias else "")
            + (f" · ETF ${d.etf_flow_24h_usd:,.0f}" if d.etf_flow_24h_usd is not None else "")
            if d.derivatives_long_short_ratio is not None and d.liquidation_24h_usd is not None
            else (
                f"- 衍生品结构: L/S {d.derivatives_long_short_ratio:.2f}"
                if d.derivatives_long_short_ratio is not None
                else "- 衍生品结构: —"
            )
        )
        lines.append(
            f"- 多链 DeFi: 稳定币 ${d.defi_stablecoin_mcap:,.0f} · ETH TVL ${d.defi_eth_tvl:,.0f} · SOL TVL ${d.defi_sol_tvl:,.0f}"
            + (f" · 主链 `{d.defi_primary_chain}`" if d.defi_primary_chain else "")
            if d.defi_stablecoin_mcap is not None
            else "- 多链 DeFi: —"
        )
        lines.append(
            f"- 宏观: USD强度 {d.usd_strength_proxy:.3f} · 10Y {d.treasury_10y_yield_pct:.2f}%"
            if d.usd_strength_proxy is not None and d.treasury_10y_yield_pct is not None
            else (
                f"- 宏观: USD强度 {d.usd_strength_proxy:.3f}"
                if d.usd_strength_proxy is not None
                else "- 宏观: —"
            )
        )
        lines.extend(
            [
                f"- **数据质量**: {q.score}/100"
                + (f" ⚠ {', '.join(q.warnings[:3])}" if q.warnings else ""),
            ]
        )
        if d.data_gate_line:
            lines.append(f"- **{d.data_gate_line}**")
        if d.source_health_line:
            lines.append(f"- 数据源: {d.source_health_line}")
        if d.regime_state_line:
            lines.append(f"- {d.regime_state_line}")
        lines.append("")
        if report.provenance and report.provenance.lines:
            lines.extend(
                [
                    "## 2.1 数据来源 / 降级说明",
                    "",
                ]
            )
            lines.extend(f"- {line}" for line in report.provenance.lines)
            lines.append("")
        lines.extend(
            [
                "## 3. 情报层",
                "",
                f"**市场摘要**: {i.market_summary or '—'}",
                "",
                f"**新闻摘要**: {i.news_digest or '—'}",
            ]
        )
        if i.news_signal is not None:
            lines.append(f"**新闻信号权重**: {i.news_signal:+.2f}")
        if i.news_headlines:
            lines.append("**新闻标题**:")
            lines.extend(f"- {h}" for h in i.news_headlines[:8])
        lines.extend(
            [
                "",
                f"**CIO 叙事**: {i.cio_narrative or '—'}",
                "",
                f"**多方**: {i.bull_case}",
                "",
                f"**空方**: {i.bear_case}",
                "",
                f"**辩论收敛**: {i.debate_summary}",
                "",
            ]
        )
        if i.key_events:
            lines.append("**关键事件**:")
            lines.extend(f"- {e}" for e in i.key_events)
            lines.append("")
        if i.risks:
            lines.append("**风险**:")
            lines.extend(f"- ⚠ {r}" for r in i.risks)
            lines.append("")
        if i.catalysts:
            lines.append("**催化**:")
            lines.extend(f"- ✦ {x}" for x in i.catalysts)
            lines.append("")

        if report.scenario and report.scenario.enabled:
            s = report.scenario
            lines.extend(
                [
                    "## 3.5 情景仿真",
                    "",
                    f"- **牛市概率**: {s.scenario_bull_prob:.0%}"
                    if s.scenario_bull_prob is not None
                    else "- **牛市概率**: —",
                    f"- **熊市概率**: {s.scenario_bear_prob:.0%}"
                    if s.scenario_bear_prob is not None
                    else "- **熊市概率**: —",
                    f"- **Agent 共识**: {s.agent_consensus or '—'}",
                    f"- **引擎**: {s.engine or '—'}",
                ]
            )
            if s.key_triggers:
                lines.append("- **触发因素**:")
                lines.extend(f"  - {t}" for t in s.key_triggers)
            if s.sentiment_path:
                path_txt = " → ".join(f"{p:.0%}" for p in s.sentiment_path)
                lines.append(f"- **情绪路径**: {path_txt}")
            if s.model_divergence_note:
                lines.append(f"- **双脑备注**: {s.model_divergence_note}")
            if report.model_divergence > 0:
                lines.append(f"- **模型分歧度**: {report.model_divergence:.0%}")
            lines.append("")

        lines.extend(
            [
                "## 4. 观察清单",
                "",
                f"**支撑**: {', '.join(str(x) for x in w.support_levels) or '—'}",
                f"**阻力**: {', '.join(str(x) for x in w.resistance_levels) or '—'}",
                f"**失效条件**: {w.invalidation}",
                "",
            ]
        )
        if w.triggers:
            lines.append("**触发条件**:")
            lines.extend(f"- {t}" for t in w.triggers)
            lines.append("")
        if w.checklist:
            lines.append("**检查清单**:")
            lines.extend(f"- [ ] {item}" for item in w.checklist)
            lines.append("")

        lines.extend(
            [
                "## 委员会摘要",
                "",
                f"- 一致度: {report.committee.agreement:.0%}",
            ]
        )
        for a in report.committee.agent_summaries:
            line = f"- `{a.agent_id}`: {a.bias} ({a.confidence:.0%}) — {a.thesis}"
            if a.tool_trace_summary:
                line += f" · tools: {a.tool_trace_summary}"
            lines.append(line)
        if report.committee.dissent:
            lines.append("- 主要分歧:")
            lines.extend(f"  - {x}" for x in report.committee.dissent)

        th = report.trade_hint
        lines.extend(
            [
                "",
                "## 交易提示（不自动执行）",
                "",
                f"- 建议动作: `{th.suggested_action}`",
                f"- 若执行 intent: `{th.would_be_intent or 'none'}`",
                f"- {th.note}",
                "",
                "---",
                f"*数据: `{report.data_market_mode}` mainnet 行情 · 执行配置: `{report.execution_profile}` · "
                "analyze 不下单；实盘/testnet 请用 `sf trade`*",
            ]
        )
        return "\n".join(lines)
