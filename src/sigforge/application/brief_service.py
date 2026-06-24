from __future__ import annotations

from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError
from sigforge.layer4_decision.reports.renderer import ReportRenderer


class BriefAllSymbolsUnavailableError(RuntimeError):
    """Raised when every symbol in a brief lacks tradeable OHLCV."""

    def __init__(self, message: str, *, markdown: str) -> None:
        super().__init__(message)
        self.markdown = markdown


class BriefService:
    """Daily market brief — DSA daily_market_context style for crypto."""

    def __init__(self, app: SigForgeApp) -> None:
        self._app = app
        self._analyze = AnalyzeService(app)

    async def brief(self, symbols: list[str] | None = None) -> str:
        text, ok_count = await self.brief_with_stats(symbols)
        if ok_count == 0:
            raise BriefAllSymbolsUnavailableError(
                "所有品种行情数据不足，无法生成简报",
                markdown=text,
            )
        return text

    async def brief_with_stats(self, symbols: list[str] | None = None) -> tuple[str, int]:
        symbols = symbols or (
            self._app.settings.symbols if self._app.settings else ["BTC/USDT", "ETH/USDT"]
        )
        sections: list[str] = [
            "# SigForge 市场简报",
            "",
            f"模式: `{self._app.mode}`",
            "",
        ]
        ok_count = 0
        for symbol in symbols:
            try:
                result = await self._analyze.analyze(symbol)
            except InsufficientMarketDataError as exc:
                sections.extend(
                    [
                        f"## {symbol}",
                        f"- 状态: **数据不可用** ({exc.ohlcv_bars}/{exc.min_bars} 根 K 线)",
                        f"- {exc}",
                        "",
                    ]
                )
                continue
            if result.report is None:
                continue
            ok_count += 1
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
        return "\n".join(sections), ok_count

    async def brief_markdown_per_symbol(self, symbol: str) -> str:
        try:
            result = await self._analyze.analyze(symbol)
        except InsufficientMarketDataError as exc:
            return (
                f"# {symbol}\n\n"
                f"**数据不可用** ({exc.ohlcv_bars}/{exc.min_bars} 根 K 线)\n\n"
                f"{exc}"
            )
        if result.report:
            return ReportRenderer.render_markdown(result.report)
        return f"No report for {symbol}"
