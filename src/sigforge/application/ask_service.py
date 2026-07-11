from __future__ import annotations

import re
from dataclasses import dataclass

from sigforge.application.factory import SigForgeApp
from sigforge.intelligence.news_intelligence import score_headlines
from sigforge.layer1_data.hub import SnapshotQuery

_SYMBOL_RE = re.compile(
    r"\b([A-Za-z]{2,10})\s*/\s*(USDT|USDC|USD)\b|\b([A-Za-z]{2,10})(USDT|USDC)\b",
    re.IGNORECASE,
)


@dataclass
class AskResult:
    answer: str
    symbol: str | None
    suggested_command: str | None = None


def _guess_symbol(query: str, explicit: str | None) -> str | None:
    if explicit:
        return explicit.strip().upper().replace("-", "/")
    m = _SYMBOL_RE.search(query)
    if not m:
        # bare tickers commonly asked
        for tok in ("BTC", "ETH", "SOL", "BNB"):
            if re.search(rf"\b{tok}\b", query, re.IGNORECASE):
                return f"{tok}/USDT"
        return None
    if m.group(1) and m.group(2):
        return f"{m.group(1).upper()}/{m.group(2).upper()}"
    return f"{m.group(3).upper()}/{m.group(4).upper()}"


class AskService:
    """ValueCell-inspired triage: cheap read-only answer; never trades or runs full analyze."""

    def __init__(self, app: SigForgeApp) -> None:
        self._app = app

    async def ask(self, query: str, *, symbol: str | None = None) -> AskResult:
        q = (query or "").strip()
        if not q:
            return AskResult(answer="请提供问题内容。", symbol=None)
        settings = self._app.settings
        max_chars = settings.ask.max_context_chars if settings else 4000
        sym = _guess_symbol(q, symbol)
        if sym is None:
            return AskResult(
                answer=(
                    "未能识别交易对。请加 --symbol BTC/USDT，或使用完整分析：\n"
                    "  sig-forge analyze BTC/USDT"
                ),
                symbol=None,
                suggested_command="sig-forge analyze BTC/USDT",
            )

        tf = settings.default_timeframe if settings else "1h"
        limit = min(40, settings.ohlcv_limit if settings else 40)
        try:
            snapshot = await self._app.hub.get_snapshot(
                SnapshotQuery(symbol=sym, timeframe=tf, ohlcv_limit=limit)
            )
        except Exception as exc:
            return AskResult(
                answer=f"无法拉取 {sym} 行情摘要：{exc}\n提示: sig-forge analyze {sym}",
                symbol=sym,
                suggested_command=f"sig-forge analyze {sym}",
            )

        lines: list[str] = [f"## {sym} 轻量摘要（ask · 非满血 analyze）"]
        if snapshot.ohlcv:
            last = snapshot.ohlcv[-1]
            lines.append(f"- 最新收盘: {last.close} @ {last.timestamp}")
            if len(snapshot.ohlcv) >= 2:
                prev = snapshot.ohlcv[-2].close
                if prev:
                    chg = (float(last.close) - float(prev)) / float(prev)
                    lines.append(f"- 近一根涨跌: {chg:+.2%}")
        if snapshot.funding_rate is not None:
            lines.append(f"- funding: {snapshot.funding_rate:.4%}")
        if snapshot.fear_greed_index is not None:
            lines.append(f"- Fear&Greed: {snapshot.fear_greed_index}")
        news = list(snapshot.news or [])
        if news:
            hs = score_headlines(news)
            lines.append(f"- 新闻条数: {len(news)} · headline_score={hs:+.2f}")
            for item in news[:5]:
                title = (item.title or "")[:100]
                lines.append(f"  · [{item.source or 'rss'}] {title}")
        else:
            lines.append("- 新闻: （当前快照无条目）")

        # Heuristic intent: user wants depth → suggest analyze
        depth_words = ("为什么", "深度", "合议", "预测", "该不该", "开仓", "analyze", "详细")
        suggest = None
        if any(w in q.lower() for w in depth_words) or any(w in q for w in depth_words):
            suggest = f"sig-forge analyze {sym}"
            lines.append(f"\n需要 L1→L4 满血分析请运行: `{suggest}`")
        else:
            suggest = f"sig-forge analyze {sym}"
            lines.append(f"\n（ask 不跑 L2/L3.5/L4；深度分析: `{suggest}`）")

        answer = "\n".join(lines)
        if len(answer) > max_chars:
            answer = answer[: max_chars - 20] + "\n…(truncated)"
        # Spec: enable_llm reserved; default false — no LLM path in v0
        return AskResult(answer=answer, symbol=sym, suggested_command=suggest)
