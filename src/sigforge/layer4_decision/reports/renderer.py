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
            ),
            f"- 衍生品: funding {d.funding_rate or '—'} · OI {d.open_interest or '—'}",
            f"- 情绪: FGI {d.fear_greed_index or '—'} · RSI {d.rsi:.1f}"
            if d.rsi is not None
            else f"- 情绪: FGI {d.fear_greed_index or '—'}",
            f"- 布林带位置: {d.bb_position or '—'}",
        ]
        if d.sparkline:
            lines.append(f"- K线迷你图: `{d.sparkline}`")
        lines.extend(
            [
                f"- **数据质量**: {q.score}/100"
                + (f" ⚠ {', '.join(q.warnings[:3])}" if q.warnings else ""),
                "",
                "## 3. 情报层",
                "",
                f"**市场摘要**: {i.market_summary or '—'}",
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
            ]
        )
        return "\n".join(lines)
