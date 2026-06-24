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
        signal_section = self._signal_review_section(symbols)
        if signal_section:
            sections.extend(["", signal_section])
        return "\n".join(sections), ok_count

    def _signal_review_section(self, symbols: list[str]) -> str | None:
        store = self._app.signal_store
        if store is None:
            return None
        lines = ["## L7 信号回顾", ""]
        any_row = False
        for symbol in symbols:
            summary = store.symbol_accuracy_summary(symbol)
            if summary["total_evaluated"] == 0:
                continue
            any_row = True
            lines.append(
                f"- **{symbol}**: 胜率 {summary['accuracy']:.0%} "
                f"({summary['correct']}/{summary['total_evaluated']})"
            )
        if not any_row:
            overall = store.accuracy_summary()
            if overall["total_evaluated"] == 0:
                return None
            lines.append(
                f"- **全品种**: 胜率 {overall['accuracy']:.0%} "
                f"({overall['correct']}/{overall['total_evaluated']})"
            )
        return "\n".join(lines)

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
