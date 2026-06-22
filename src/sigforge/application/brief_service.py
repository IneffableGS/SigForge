from __future__ import annotations

from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.layer4_decision.reports.renderer import ReportRenderer


class BriefService:
    """Daily market brief — DSA daily_market_context style for crypto."""

    def __init__(self, app: SigForgeApp) -> None:
        self._app = app
        self._analyze = AnalyzeService(app)

    async def brief(self, symbols: list[str] | None = None) -> str:
        symbols = symbols or (
            self._app.settings.symbols if self._app.settings else ["BTC/USDT", "ETH/USDT"]
        )
        sections: list[str] = [
            "# SigForge 市场简报",
            "",
            f"模式: `{self._app.mode}`",
            "",
        ]
        for symbol in symbols:
            result = await self._analyze.analyze(symbol)
            if result.report is None:
                continue
            r = result.report
            c = r.core_conclusion
            d = r.data_perspective
            sections.extend(
                [
                    f"## {symbol}",
                    f"- 结论: **{c.bias}** / 趋势 {c.trend} ({c.confidence:.0%})",
                    f"- {c.one_liner}",
                    f"- 价格 {d.price:.2f} · FGI {d.fear_greed_index or '—'} · "
                    f"funding {d.funding_rate or '—'}",
                    f"- 数据质量 {d.data_quality.score}/100",
                    "",
                ]
            )
        sections.append("---")
        sections.append("*执行交易请使用 `sig-forge trade`，本简报仅分析。*")
        return "\n".join(sections)

    async def brief_markdown_per_symbol(self, symbol: str) -> str:
        result = await self._analyze.analyze(symbol)
        if result.report:
            return ReportRenderer.render_markdown(result.report)
        return f"No report for {symbol}"
