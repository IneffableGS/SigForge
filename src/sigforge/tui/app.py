from __future__ import annotations

import asyncio
from typing import ClassVar

from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.application.symbols.registry import SymbolRegistry
from sigforge.application.timeframe import VALID_TIMEFRAMES


def _sparkline(closes: list[float], width: int = 40) -> str:
    if len(closes) < 2:
        return ""
    sample = closes[-width:]
    lo, hi = min(sample), max(sample)
    if hi == lo:
        return "─" * len(sample)
    chars = "▁▂▃▄▅▆▇█"
    return "".join(
        chars[int((c - lo) / (hi - lo) * (len(chars) - 1))] for c in sample
    )


class DashboardApp:
    """Textual TUI dashboard — requires textual (pip install sigforge[dashboard])."""

    def __init__(self, app: SigForgeApp) -> None:
        self._sf_app = app
        settings = app.settings
        self._symbol = settings.symbols[0] if settings.symbols else "BTC/USDT"
        self._timeframe = settings.default_timeframe
        self._symbols = self._registry().list_symbols()

    def _registry(self) -> SymbolRegistry:
        return SymbolRegistry(
            watchlist=list(self._sf_app.settings.symbols),
            favorites_path=self._sf_app.data_dir / "watchlist.json",
            markets_cache_path=self._sf_app.data_dir / "markets_cache.json",
        )

    def run(self) -> None:
        from textual.app import App, ComposeResult
        from textual.binding import Binding
        from textual.containers import Horizontal, Vertical
        from textual.widgets import Footer, Header, Input, Label, ListItem, ListView, Static

        outer = self

        class _App(App):
            TITLE = "SigForge Dashboard"
            CSS = """
            Screen { layout: vertical; }
            #body { height: 1fr; }
            #symbols { width: 24; border-right: solid $primary; }
            #main { width: 1fr; padding: 1 2; }
            """

            BINDINGS: ClassVar[list] = [
                Binding("q", "quit", "退出"),
                Binding("r", "refresh", "刷新"),
                Binding("/", "focus_search", "搜索"),
                Binding("1", "timeframe_1m", "1m", show=False),
                Binding("2", "timeframe_5m", "5m", show=False),
                Binding("3", "timeframe_15m", "15m", show=False),
                Binding("4", "timeframe_1h", "1h", show=False),
                Binding("5", "timeframe_4h", "4h", show=False),
                Binding("6", "timeframe_1d", "1d", show=False),
            ]

            def compose(self) -> ComposeResult:
                yield Header()
                with Horizontal(id="body"):
                    items = [ListItem(Label(sym)) for sym in outer._symbols]
                    yield ListView(*items, id="symbols")
                    with Vertical(id="main"):
                        yield Static("", id="headline")
                        yield Static("", id="spark")
                        yield Static("", id="metrics")
                        yield Static("", id="analysis")
                        yield Input(placeholder="搜索币种，回车确认", id="search")
                yield Footer()

            def on_mount(self) -> None:
                self.run_worker(self._load(), exclusive=True)

            def _switch_timeframe(self, tf: str) -> None:
                if tf not in VALID_TIMEFRAMES:
                    return
                outer._timeframe = tf
                self.run_worker(self._load(), exclusive=True)

            async def _load(self) -> None:
                self.query_one("#headline", Static).update(
                    f"{outer._symbol} · {outer._timeframe} — 加载中…"
                )
                try:
                    result = await AnalyzeService(outer._sf_app).analyze(
                        outer._symbol,
                        timeframe=outer._timeframe,
                    )
                except Exception as exc:  # noqa: BLE001
                    self.query_one("#analysis", Static).update(f"[red]错误: {exc}[/red]")
                    return
                closes = [b.close for b in result.snapshot.ohlcv]
                report = result.report
                if report is None:
                    self.query_one("#analysis", Static).update("无报告")
                    return
                c = report.core_conclusion
                d = report.data_perspective
                wp = report.watch_plan
                chg = ""
                if len(closes) >= 2 and closes[-2]:
                    pct = (closes[-1] - closes[-2]) / closes[-2] * 100
                    chg = f" ({pct:+.2f}%)"
                self.query_one("#headline", Static).update(
                    f"{outer._symbol} · {outer._timeframe} · {closes[-1]:.2f}{chg}"
                )
                self.query_one("#spark", Static).update(_sparkline(closes))
                self.query_one("#metrics", Static).update(
                    f"RSI {d.rsi or '—'} · MA20 {d.vs_ma20 or '—'} · FGI {d.fear_greed_index or '—'}"
                )
                action = result.decision.action if result.decision else "hold"
                supports = ", ".join(f"{x:.0f}" for x in wp.support_levels[:2]) or "—"
                resistances = ", ".join(f"{x:.0f}" for x in wp.resistance_levels[:2]) or "—"
                self.query_one("#analysis", Static).update(
                    f"[bold]{c.bias}[/bold] {c.trend} {(c.confidence * 100):.0f}%\n"
                    f"{c.one_liner}\n\n"
                    f"决策: {action} · Regime: {result.regime}\n"
                    f"支撑 {supports} · 阻力 {resistances}\n"
                    f"trace {result.trace_id}"
                )

            def on_list_view_selected(self, event: ListView.Selected) -> None:
                label = event.item.query_one(Label)
                outer._symbol = str(label.render())
                self.run_worker(self._load(), exclusive=True)

            def action_refresh(self) -> None:
                self.run_worker(self._load(), exclusive=True)

            def action_focus_search(self) -> None:
                self.query_one("#search", Input).focus()

            def action_timeframe_1m(self) -> None:
                self._switch_timeframe("1m")

            def action_timeframe_5m(self) -> None:
                self._switch_timeframe("5m")

            def action_timeframe_15m(self) -> None:
                self._switch_timeframe("15m")

            def action_timeframe_1h(self) -> None:
                self._switch_timeframe("1h")

            def action_timeframe_4h(self) -> None:
                self._switch_timeframe("4h")

            def action_timeframe_1d(self) -> None:
                self._switch_timeframe("1d")

            def on_input_submitted(self, event: Input.Submitted) -> None:
                q = event.value.strip()
                if not q:
                    return
                found = outer._registry().fetch_markets(search=q, limit=20)
                if not found:
                    return
                lv = self.query_one("#symbols", ListView)
                lv.clear()
                for sym in found:
                    lv.append(ListItem(Label(sym)))
                outer._symbols = found
                outer._symbol = found[0]
                lv.index = 0
                event.input.value = ""
                self.run_worker(self._load(), exclusive=True)

        _App().run()


def run_dashboard(app: SigForgeApp) -> None:
    DashboardApp(app).run()
