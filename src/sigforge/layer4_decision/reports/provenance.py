from __future__ import annotations

from typing import Any

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import Forecast
from sigforge.layer3_research.schema import Research
from sigforge.layer4_decision.reports.schema import ProvenanceSection

_L1_FIELD_LABELS: dict[str, str] = {
    "ohlcv": "K线",
    "funding": "资金费率",
    "open_interest": "持仓量",
    "orderbook": "订单簿",
    "orderflow": "成交流",
    "social": "恐惧贪婪",
    "news": "新闻",
    "onchain": "链上",
    "derivatives": "衍生品",
    "defi": "DeFi",
    "macro": "宏观",
}

_SOURCE_EXCHANGE: dict[str, str] = {
    "binance_futures_mark": "Binance",
    "binance_futures_open_interest": "Binance",
    "binance_futures_ohlcv": "Binance",
    "binance_vision_spot_ohlcv": "Binance Vision",
    "binance_spot_ohlcv": "Binance Spot",
    "ccxt_funding": "Binance",
    "ccxt_open_interest": "Binance",
    "ccxt_binance_future_open_interest": "Binance",
    "ccxt_binance_future_funding": "Binance",
    "enhanced_macro": "FRED/Frankfurter",
    "fear_greed": "Alternative.me",
    "fallback_news": "RSS",
    "cache": "本地缓存",
}


def _exchange_from_source_id(source_id: str) -> str:
    if source_id in _SOURCE_EXCHANGE:
        return _SOURCE_EXCHANGE[source_id]
    if source_id.startswith("ccxt_okx"):
        return "OKX"
    if source_id.startswith("ccxt_bybit"):
        return "Bybit"
    if source_id.startswith("ccxt_binance"):
        return "Binance"
    if "vision" in source_id:
        return "Binance Vision"
    if "coingecko" in source_id:
        return "CoinGecko"
    if "okx" in source_id:
        return "OKX"
    if "bybit" in source_id:
        return "Bybit"
    if "binance" in source_id:
        return "Binance"
    return source_id


def _format_l1_line(field: str, meta: dict[str, Any]) -> str:
    label = _L1_FIELD_LABELS.get(field, field)
    source = str(meta.get("source", "unknown"))
    exchange = _exchange_from_source_id(source)
    if meta.get("cache_hit"):
        return f"L1 {label}: {exchange}（缓存）"
    primary = meta.get("primary_source")
    if meta.get("degraded") and primary and primary != source:
        primary_ex = _exchange_from_source_id(str(primary))
        return f"L1 {label}: {exchange}（降级，主源 {primary_ex} 不可用）"
    if meta.get("degraded") or meta.get("fallback_errors"):
        return f"L1 {label}: {exchange}（降级备用源）"
    return f"L1 {label}: {exchange}"


def build_provenance(
    *,
    snapshot: MarketSnapshot,
    forecast: Forecast | None = None,
    research: Research | None = None,
) -> ProvenanceSection:
    sources_meta = snapshot.metadata.get("sources") or {}
    l1: dict[str, str] = {}
    lines: list[str] = []
    degraded = False

    if isinstance(sources_meta, dict):
        for field, meta in sources_meta.items():
            if not isinstance(meta, dict) or meta.get("skipped"):
                continue
            if meta.get("error"):
                line = f"L1 { _L1_FIELD_LABELS.get(field, field) }: 拉取失败"
                l1[field] = line.removeprefix("L1 ").split(": ", 1)[-1]
                lines.append(line)
                degraded = True
                continue
            line = _format_l1_line(field, meta)
            l1[field] = line.split(": ", 1)[-1]
            lines.append(line)
            if meta.get("degraded") or meta.get("fallback_errors"):
                degraded = True

    l2: dict[str, str] = {}
    if forecast and forecast.model_health:
        for model, status in forecast.model_health.items():
            if status == "ok":
                l2[model] = "ok"
                continue
            l2[model] = status
            lines.append(f"L2 预测 {model}: {status}（降级）")
            degraded = True

    l3: dict[str, str] = {}

    if snapshot.news:
        news_src = snapshot.news[0].source or "rss"
        l3["news"] = news_src
        if news_src == "sigforge_fallback":
            lines.append("L3 新闻: fallback（降级）")
            degraded = True

    quality = snapshot.metadata.get("data_quality") or {}
    if isinstance(quality, dict):
        score = quality.get("score")
        if score is not None and score < 80:
            lines.append(f"L1 数据质量: {score}/100（偏低，部分字段降级/缺失）")
            degraded = True

    return ProvenanceSection(
        degraded=degraded,
        l1_sources=l1,
        l2_models=l2,
        l3_sources=l3,
        lines=lines,
    )


def format_provenance_suffix(provenance: ProvenanceSection | None, *, max_len: int = 120) -> str:
    if provenance is None or not provenance.lines:
        return ""
    text = " · ".join(provenance.lines)
    if len(text) > max_len:
        return " · " + text[: max_len - 3] + "..."
    return " · " + text
