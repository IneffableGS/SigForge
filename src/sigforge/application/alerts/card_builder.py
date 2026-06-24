from __future__ import annotations

from sigforge.layer4_decision.reports.schema import AnalysisReport


def build_alert_markdown(
    report: AnalysisReport,
    *,
    action: str,
    timeframe: str,
    signal_accuracy_line: str | None = None,
) -> str:
    side = "做多" if action == "open_long" else "做空"
    emoji = "🟢" if action == "open_long" else "🔴"
    c = report.core_conclusion
    wp = report.watch_plan
    lines = [
        f"{emoji} **{side}提醒** · `{report.symbol}` · `{timeframe}`",
        "",
        f"- **置信度**: {c.confidence:.0%} · **Regime**: {report.regime}",
        f"- **价格**: {report.data_perspective.price:.2f}",
        f"- **一句话**: {c.one_liner}",
    ]
    if wp.support_levels:
        lines.append(f"- **支撑**: {', '.join(f'{x:.2f}' for x in wp.support_levels[:2])}")
    if wp.resistance_levels:
        lines.append(f"- **阻力**: {', '.join(f'{x:.2f}' for x in wp.resistance_levels[:2])}")
    if wp.invalidation:
        lines.append(f"- **失效**: {wp.invalidation}")
    if report.committee.dissent:
        lines.append("")
        lines.append("**委员会分歧**:")
        for item in report.committee.dissent[:2]:
            lines.append(f"- {item}")
    if signal_accuracy_line:
        lines.append(f"- **L7 信号**: {signal_accuracy_line}")
    lines.extend(["", f"trace: `{report.trace_id}`"])
    return "\n".join(lines)
