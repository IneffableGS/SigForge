"""Human-readable metadata for every registered factor (read-only).

Each entry is written from the factor's actual compute code; the source
location is noted next to it.  ``registry.ALL_FACTOR_IDS`` stays the single
source of truth for which factors exist, ``registry.FACTOR_SETS`` for the
category.  This module only describes; it never computes.
"""

from __future__ import annotations

from dataclasses import dataclass

from sigforge.layer2_factor.registry import FACTOR_SETS


@dataclass(frozen=True)
class FactorMeta:
    factor_id: str
    category: str
    description: str
    inputs: tuple[str, ...]
    formula: str
    unit: str


def _category_of(factor_id: str) -> str:
    for name, ids in FACTOR_SETS.items():
        if factor_id in ids:
            return name
    raise KeyError(factor_id)


def _m(factor_id: str, description: str, inputs: tuple[str, ...], formula: str, unit: str) -> FactorMeta:
    return FactorMeta(
        factor_id=factor_id,
        category=_category_of(factor_id),
        description=description,
        inputs=inputs,
        formula=formula,
        unit=unit,
    )


_CLOSE = ("ohlcv.close",)

_ENTRIES: tuple[FactorMeta, ...] = (
    # technical: registry.compute_technical / apply_volume_rank_cs; volume_ping.py
    _m("return_1d", "近 1 日收益率（按周期折算根数的动量）", _CLOSE,
       "(close[-1] - close[-1-n]) / close[-1-n]，n = bars_for_days(timeframe, 1)，样本不足时取可用最大回看", "ratio"),
    _m("return_7d", "近 7 日收益率", _CLOSE,
       "(close[-1] - close[-1-n]) / close[-1-n]，n = bars_for_days(timeframe, 7)", "ratio"),
    _m("return_30d", "近 30 日收益率", _CLOSE,
       "(close[-1] - close[-1-n]) / close[-1-n]，n = bars_for_days(timeframe, 30)", "ratio"),
    _m("volatility_20d", "近 20 日收盘价波动率（总体标准差除以均值）", _CLOSE,
       "std(close[-w:]) / mean(close[-w:])，w = min(bars_for_days(timeframe, 20), 样本数)", "ratio"),
    _m("rsi_14", "14 周期相对强弱指标，归一化到 0 到 1（简单求和，非 Wilder 平滑）", _CLOSE,
       "gains / (gains + losses)，取最近 14 个收盘价差分的正负部分求和；样本不足返回 0.5；"
       "losses == 0 时 gains > 0 返回 1.0，否则返回 0.5", "ratio"),
    _m("ma_dev_20", "收盘价相对 20 根均线的偏离", _CLOSE,
       "(close[-1] - MA20) / MA20，MA20 = mean(close[-20:])", "ratio"),
    _m("volume_ratio", "最新一根成交量相对 20 根平均成交量的倍数", ("ohlcv.volume",),
       "volume[-1] / mean(volume[-20:])；均量为 0 时取 1.0", "ratio"),
    _m("volume_rank_cs", "成交额在当期截面内的百分位排名（0 最低，1 最高）", ("universe 24h 成交额",),
       "rank_asc(volume_24h) / (N - 1)；仅 1 个标的时为 0.5", "ratio"),
    _m("volume_ping_1h", "近 1 小时 1 分钟 K 线中出现主动净买入脉冲的根数",
       ("ohlcv_1m.taker_buy_volume", "ohlcv_1m.volume", "ohlcv_1m.close", "24h 报价成交额", "BTC 价格"),
       "count(bar: net_base > 0 且 (bar 报价成交额 / 24h 报价成交额 * 100 > ping_vol_pct_threshold "
       "或 净买入折 BTC >= ping_net_btc_threshold))，net_base = 2 * taker_buy_volume - volume", "count"),
    _m("net_vol_1h_pct", "近 1 小时主动净买入报价额占 24h 报价成交额的百分比",
       ("ohlcv_1m.taker_buy_volume", "ohlcv_1m.volume", "ohlcv_1m.close", "24h 报价成交额"),
       "sum((2 * taker_buy_volume - volume) * close) / vol_24h_quote * 100；24h 成交额为 0 时为 0", "pct"),
    # derivatives: registry.compute_derivatives
    _m("funding_rate", "永续合约资金费率原值", ("snapshot.funding_rate",), "funding_rate", "ratio"),
    _m("funding_zscore", "资金费率标准化；缺少元数据 z 值时用 funding_rate / 0.001 近似",
       ("snapshot.funding_rate", "snapshot.metadata.funding_zscore"),
       "metadata.funding_zscore，缺失则 funding_rate / 0.001", "zscore"),
    _m("oi_change_24h", "未平仓量 24 小时变化（直接取快照元数据，不在此处计算）",
       ("snapshot.open_interest", "snapshot.metadata.oi_change_24h"),
       "metadata.oi_change_24h；open_interest 与该元数据都存在才输出", "ratio"),
    _m("long_short_ratio", "多空比相对均衡点 1 的偏离", ("snapshot.derivatives.long_short_ratio",),
       "long_short_ratio - 1.0", "ratio"),
    _m("liq_bias", "爆仓热力图偏向的离散打分", ("snapshot.derivatives.liquidation_heatmap_bias",),
       "short_squeeze_risk -> +0.5；long_cascade_risk -> -0.5；其他非空标签 -> 0.0", "ratio"),
    # onchain: registry.compute_onchain
    _m("exchange_netflow_proxy", "交易所净流入代理指标，截断到 [-1, 1]（缺失时回退日缓存）",
       ("snapshot.onchain.exchange_netflow_proxy", "daily_cache"),
       "clip(exchange_netflow_proxy, -1, 1)", "ratio"),
    _m("active_addresses_proxy", "活跃地址数代理指标（原值，缺失时回退日缓存）",
       ("snapshot.onchain.active_addresses_proxy 或 active_addresses", "daily_cache"),
       "active_addresses_proxy，否则 active_addresses", "count"),
    # news: registry.compute_news / layer2_forecast.news_features
    _m("macro_news_sentiment",
       "宏观新闻情绪信号（关键词；有 LLM 信号时按 0.4/0.6 混合），取自 settings.factor_lab.news_macro_symbol "
       "的快照，同一批次内所有标的共用该值",
       ("settings.factor_lab.news_macro_symbol", "宏观快照 snapshot.news.title",
        "宏观快照 snapshot.metadata.llm_news_signal"),
       "clip((bull_count - bear_count) / headline_count, -1, 1)；有 LLM 信号时 clip(0.4 * keyword + 0.6 * llm, -1, 1)", "ratio"),
    _m("symbol_news_count_24h", "标题中含该标的代码的新闻条数（上限 24）", ("snapshot.news.title", "symbol"),
       "min(count(base in title.upper()), 24)", "count"),
    _m("symbol_news_sentiment", "标的新闻情绪信号（与宏观情绪使用同一提取函数，作用于该标的自己的快照新闻）",
       ("snapshot.news.title", "snapshot.metadata.llm_news_signal"),
       "extract_news_event_features(snapshot).news_signal，取值范围 [-1, 1]", "ratio"),
    # graph: layer2_graph/features.py, panel_graph.py, message_pass.py, defi_graph.py
    _m("btc_corr_7d", "与 BTC 简单收益率的皮尔逊相关（回看 lookback 根，默认 24 根）", ("ohlcv.close", "anchor BTC close"),
       "pearson(simple_returns(anchor)[-lookback:], simple_returns(symbol)[-lookback:])", "ratio"),
    _m("btc_lead_lag", "BTC 领先该标的 1 到 max_lag 根的最大正相关", ("ohlcv.close", "anchor BTC close"),
       "max over lag=1..3 of pearson(ret_btc[:-lag], ret_symbol[-n:])，只保留正值；标的即锚点时为 0", "ratio"),
    _m("graph_neighbor_mom", "相关性加权的一跳邻居动量（仅 |corr| >= 0.3 的邻居）", ("symbol_closes", "相关矩阵"),
       "sum(|c| * (mom_j * c)) / sum(|c|)，mom_j = close[-1] / close[-1-lookback] - 1", "ratio"),
    _m("defi_systemic_score", "DeFi 链上 TVL 压力聚合分，截断到 [-1, 1]",
       ("defi.chains.*.tvl_change_7d_pct", "defi.stablecoin_change_7d_pct"),
       "-(avg_tvl_chg_7d / 10) + max|chg - avg| / 20，clip 到 [-1, 1]；chains 缺失或为空时为 0.0；"
       "chains 存在但没有任何数值 tvl_change_7d_pct 时用 clip(-stablecoin_change_7d_pct / 10, -1, 1)"
       "（stablecoin 也缺失或非数值时为 0.0）", "ratio"),
    # orderbook: orderbook.py
    _m("ob_imbalance", "盘口买卖名义价值失衡", ("orderbook.bids", "orderbook.asks", "orderbook.imbalance"),
       "(bid_notional - ask_notional) / (bid_notional + ask_notional)；快照自带 imbalance 时直接使用", "ratio"),
    _m("ob_spread_bps", "买卖价差的相反数（价差越小因子越大）",
       ("orderbook.best_bid", "orderbook.best_ask", "orderbook.spread_bps"),
       "-(best_ask - best_bid) / mid * 10000，mid = (best_bid + best_ask) / 2", "bps"),
    _m("ob_microprice_dev", "微观价格相对中间价的偏离", ("orderbook.best_bid", "orderbook.best_ask", "orderbook 顶档买卖量"),
       "(microprice - mid) / mid * 10000，microprice = (bid * ask_qty0 + ask * bid_qty0) / (bid_qty0 + ask_qty0)", "bps"),
    _m("ob_depth_slope", "前 5 档名义价值占全部档位名义价值的比例", ("orderbook.bids", "orderbook.asks"),
       "near_notional(前 5 档买卖) / total_notional", "ratio"),
    _m("ob_tob_concentration", "最优一档名义价值占全部档位名义价值的比例", ("orderbook.bids", "orderbook.asks"),
       "(best_bid * bid_qty0 + best_ask * ask_qty0) / total_notional", "ratio"),
    # orderbook_timeseries.py
    _m("ob_ofi_1m", "1 分钟窗口订单流失衡（来自 diffDepth 顶档数量变化）", ("orderbook diff 事件 bids/asks 顶档数量",),
       "clip(sum(bid_delta - ask_delta) / sum(|bid_delta| + |ask_delta|), -1, 1)", "ratio"),
    _m("ob_depth_slope_trend", "窗口内 ob_depth_slope 比例随时间的线性漂移", ("orderbook 快照序列 levels",),
       "clip(OLS 斜率(near_depth_ratio ~ ts_sec) * 100, -1, 1)；有效点少于 2 时无输出", "ratio"),
    # trades.py
    _m("ob_cvd_slope_1m", "1 分钟窗口累计成交量差（CVD）的线性斜率，来自真实 aggTrade", ("aggTrade CVD 序列",),
       "clip(OLS 斜率(cvd ~ ts_sec) * 10, -1, 1)；点数少于 2 时无输出", "ratio"),
)

FACTOR_CATALOG: dict[str, FactorMeta] = {m.factor_id: m for m in _ENTRIES}


def catalog_rows() -> list[dict]:
    rows: list[dict] = []
    for fid in sorted(FACTOR_CATALOG):
        meta = FACTOR_CATALOG[fid]
        rows.append(
            {
                "factor_id": meta.factor_id,
                "category": meta.category,
                "description": meta.description,
                "inputs": list(meta.inputs),
                "formula": meta.formula,
                "unit": meta.unit,
            }
        )
    return rows
