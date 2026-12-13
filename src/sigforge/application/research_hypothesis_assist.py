"""Structured and optional LLM-assisted hypothesis + next-step workflow parser.

Parses raw free-text trading/factor ideas into a valid SigForge hypothesis draft,
identifies missing quantitative specifications, offers actionable completion advice,
and builds a pre-filled next-step draft for semi-automated guided creation of
``intraday_spec``, ``strategy_spec``, or ``factor_proposal`` objects.

Never edits persistent stores, never reads return series, and never fabricates LLM
authorship when no LLM API key is configured (transparently reports ``mode``).
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from sigforge.application import research_hypotheses as rh
from sigforge.intelligence import llm_client
from sigforge.layer7_evolution.research import intraday_backtest as ib
from sigforge.layer7_evolution.research import weekly_research_data as wrd

_COMMON_TICK_SIZE: dict[str, str] = {
    "BTCUSDT": "0.1",
    "ETHUSDT": "0.01",
    "SOLUSDT": "0.001",
    "BNBUSDT": "0.01",
    "XRPUSDT": "0.0001",
    "DOGEUSDT": "0.00001",
    "ADAUSDT": "0.0001",
    "AVAXUSDT": "0.001",
    "LINKUSDT": "0.001",
}

_SYMBOL_ALIASES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:BTCUSDT|BTC)\b|比特币|大饼", re.IGNORECASE), "BTCUSDT"),
    (re.compile(r"\b(?:ETHUSDT|ETH)\b|以太坊|姨太", re.IGNORECASE), "ETHUSDT"),
    (re.compile(r"\b(?:SOLUSDT|SOL)\b|索拉纳", re.IGNORECASE), "SOLUSDT"),
    (re.compile(r"\b(?:BNBUSDT|BNB)\b|币安币", re.IGNORECASE), "BNBUSDT"),
    (re.compile(r"\b(?:XRPUSDT|XRP)\b|瑞波", re.IGNORECASE), "XRPUSDT"),
    (re.compile(r"\b(?:DOGEUSDT|DOGE)\b|狗狗", re.IGNORECASE), "DOGEUSDT"),
    (re.compile(r"\b(?:ADAUSDT|ADA)\b", re.IGNORECASE), "ADAUSDT"),
    (re.compile(r"\b(?:AVAXUSDT|AVAX)\b", re.IGNORECASE), "AVAXUSDT"),
    (re.compile(r"\b(?:LINKUSDT|LINK)\b", re.IGNORECASE), "LINKUSDT"),
]


def _extract_symbols(text: str) -> list[str]:
    found: list[str] = []
    for pat, sym in _SYMBOL_ALIASES:
        if pat.search(text) and sym not in found:
            found.append(sym)
    for m in re.finditer(r"\b([A-Z]{2,10}USDT)\b", text.upper()):
        sym = m.group(1)
        if sym not in found:
            found.append(sym)
    return found


def _extract_tf_minutes(text: str, default_exec: int = 5) -> tuple[int, int]:
    """Return (exec_tf_minutes, div_or_htf_minutes)."""
    exec_tf = default_exec
    lower = text.lower()
    if re.search(r"1\s*(?:m|min|分钟)", lower):
        exec_tf = 1
    elif re.search(r"5\s*(?:m|min|分钟)", lower):
        exec_tf = 5
    elif re.search(r"15\s*(?:m|min|分钟)", lower):
        exec_tf = 15
    elif re.search(r"(?:60\s*m|1\s*h|1\s*小时)", lower):
        if "执行" in text and ("1h" in lower or "1小时" in lower):
            exec_tf = 60
    div_tf = exec_tf
    if "15m" in lower or "15分钟" in lower:
        div_tf = 15 if exec_tf < 15 else exec_tf
    elif "5m" in lower or "5分钟" in lower:
        div_tf = max(exec_tf, 5)
    return exec_tf, div_tf


def _enforce_intraday_tf_order(prefill: dict[str, Any]) -> dict[str, Any]:
    """Normalize common LLM alias keys and keep exec_tf <= div_tf."""
    alias_pairs = (
        ("risk_per_trade_usd", "risk_per_trade"),
        ("daily_max_loss_usd", "max_daily_loss"),
        ("direction", "trade_direction"),
    )
    for src, dst in alias_pairs:
        if src in prefill and prefill[src] not in (None, "") and prefill.get(dst) in (None, ""):
            val = prefill[src]
            prefill[dst] = str(val) if dst in ("risk_per_trade", "max_daily_loss") else val
    for numeric_txt_key in ("risk_per_trade", "max_daily_loss", "max_trades_per_day", "tp1_position_ratio", "tick_size"):
        if numeric_txt_key in prefill and isinstance(prefill[numeric_txt_key], (int, float)):
            prefill[numeric_txt_key] = f"{prefill[numeric_txt_key]:g}"
    try:
        exec_tf = int(prefill.get("exec_timeframe_minutes") or 0)
        div_tf = int(prefill.get("divergence_timeframe_minutes") or 0)
    except (TypeError, ValueError):
        return prefill
    if exec_tf > 0 and div_tf > 0 and div_tf < exec_tf:
        prefill["exec_timeframe_minutes"] = div_tf
    return prefill


def _extract_date_window(text: str) -> tuple[str | None, str | None]:
    dates = re.findall(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if len(dates) >= 2:
        a, b = dates[0], dates[1]
        return (a, b) if a <= b else (b, a)
    return None, None


def _extract_risk_numbers(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    m_risk = re.search(r"(?:每笔|单笔)[^\d]{0,8}(\d{2,6}(?:\.\d+)?)", text)
    if m_risk:
        out["risk_per_trade"] = m_risk.group(1)
    m_daily = re.search(r"(?:日最大亏损|每日最大亏损|单日亏损)[^\d]{0,8}(\d{2,6}(?:\.\d+)?)", text)
    if m_daily:
        out["max_daily_loss"] = m_daily.group(1)
    return out


def _extract_zones(text: str, keywords: tuple[str, ...]) -> list[str]:
    zones: list[str] = []
    lines = re.split(r"[\n\r;；。]+", text)
    for line in lines:
        if any(k in line.lower() for k in keywords):
            for m in re.finditer(r"(\d{2,6}(?:\.\d+)?)\s*[-~到至]\s*(\d{2,6}(?:\.\d+)?)", line):
                a, b = float(m.group(1)), float(m.group(2))
                lo, hi = min(a, b), max(a, b)
                if hi > lo:
                    zones.append(f"{lo:g}-{hi:g}")
    return zones[:4]


def _extract_url(text: str) -> str | None:
    m = re.search(r"https?://[^\s\)\]>\"']+", text)
    return m.group(0) if m else None


def _clean_sentence(text: str, max_len: int = 240) -> str:
    compact = re.sub(r"\s+", " ", text.strip())
    if len(compact) <= max_len:
        return compact
    return compact[: max_len - 1].rstrip() + "…"


def _sanitize_draft(raw: Mapping[str, Any], *, data_families_fallback: list[str]) -> tuple[dict[str, Any], dict[str, list[str]]]:
    kind = str(raw.get("kind") or "strategy").strip()
    if kind not in rh.KINDS:
        kind = "strategy"

    direction = str(raw.get("direction") or "").strip()
    allowed_dirs = rh.DIRECTIONS_BY_KIND[kind]
    if direction not in allowed_dirs:
        direction = allowed_dirs[0]

    frequency = str(raw.get("frequency") or "intraday").strip()
    if frequency not in rh.FREQUENCIES:
        frequency = "intraday" if kind == "strategy" else "weekly"

    shape = str(raw.get("shape") or "").strip()
    if shape not in rh.SHAPES:
        shape = "event" if frequency == "intraday" else "cross_section"

    raw_extra = raw.get("extra_data") if isinstance(raw.get("extra_data"), list) else []
    extra_data = [x for x in rh.EXTRA_DATA if x in raw_extra]

    raw_families = raw.get("data_families") if isinstance(raw.get("data_families"), list) else []
    families = [f for f in rh.FAMILIES if f in raw_families]
    if not families:
        families = list(data_families_fallback) or ["price"]

    fit_result = rh.fit(frequency, shape, extra_data)
    raw_plan = raw.get("plan") if isinstance(raw.get("plan"), list) else []
    plan = [p for p in raw_plan if p in fit_result["paths"]]
    if fit_result["paths"] and not plan:
        plan = [fit_result["paths"][0]]

    raw_sources = raw.get("other_sources") if isinstance(raw.get("other_sources"), list) else []
    other_sources: list[dict[str, str]] = []
    for item in raw_sources[: rh.MAX_OTHER_SOURCES]:
        if not isinstance(item, Mapping):
            continue
        note = _clean_sentence(str(item.get("note") or ""), rh.MAX_SOURCE_NOTE)
        url = str(item.get("url") or "").strip()[: rh.MAX_SOURCE_URL]
        if url and not url.startswith(("http://", "https://")):
            url = ""
        if note:
            other_sources.append({"note": note, "url": url})

    draft = {
        "kind": kind,
        "direction": direction,
        "statement": _clean_sentence(str(raw.get("statement") or ""), 500),
        "mechanism": _clean_sentence(str(raw.get("mechanism") or ""), 800),
        "falsification": _clean_sentence(str(raw.get("falsification") or ""), 600),
        "frequency": frequency,
        "shape": shape,
        "extra_data": extra_data,
        "data_families": families,
        "plan": plan,
        "other_sources": other_sources,
    }
    return draft, fit_result


def _rule_based_assist(
    idea_text: str,
    *,
    data_dir: Path,
    locale: str,
) -> dict[str, Any]:
    raw = idea_text.strip()
    lower = raw.lower()
    is_zh = not locale.lower().startswith("en")

    # Available stores (metadata only)
    try:
        minute_syms = sorted(ib.minute_klines_symbols(data_dir))
    except Exception:
        minute_syms = []
    try:
        u100_syms = wrd.available_symbols(data_dir, "u100")
    except (OSError, ValueError):
        u100_syms = []

    detected_syms = _extract_symbols(raw)
    explicit_symbol_given = len(detected_syms) > 0

    # Kind & shape heuristics
    has_divergence = any(k in lower for k in ("背离", "divergence", "macd", "钩头", "h2", "l2"))
    has_fib_or_sr = any(k in lower for k in ("斐波那契", "fib", "23.6", "38.2", "66", "支撑", "阻力", "volume profile", "poc", "hvn"))
    dual_momentum = any(k in lower for k in ("双窗口动量", "双窗口时序动量", "dual_tsmom"))
    has_ta_rule = dual_momentum or any(
        k in lower
        for k in (
            "均线", "ema", "sma", "hma", "rsi", "布林", "bollinger", "supertrend",
            "止损", "止盈", "开仓", "入场", "出场", "突破", "反转", "趋势策略",
        )
    )
    is_cross_sectional_factor = any(
        k in lower for k in ("因子", "排名", "排序", "横截面", "多空组合", "quintile", "rankic", "factor")
    ) and not (has_divergence or has_fib_or_sr)

    kind = "factor" if is_cross_sectional_factor else "strategy"

    if kind == "factor":
        if any(k in lower for k in ("做空高", "负相关", "反转", "反转因子", "short high")):
            direction = "short"
        elif any(k in lower for k in ("做多高", "正相关", "动量", "long high")):
            direction = "long"
        else:
            direction = "unspecified"
    else:
        only_long = any(k in lower for k in ("只做多", "仅做多", "做多策略", "long only", "long_only")) and not any(
            k in lower for k in ("做空", "short", "多空")
        )
        only_short = any(k in lower for k in ("只做空", "仅做空", "做空策略", "short only", "short_only")) and not any(
            k in lower for k in ("做多", "long", "多空")
        )
        if only_long:
            direction = "long_only"
        elif only_short:
            direction = "short_only"
        else:
            direction = "both"

    # Frequency & shape
    has_intraday_kw = bool(re.search(r"\b(?:1m|5m|15m|30m|1h|4h)\b|分钟|小时|日内|短线|斐波那契|背离", lower))
    has_weekly_kw = any(k in lower for k in ("周度", "每周", "周一", "weekly"))
    if has_weekly_kw and not has_intraday_kw:
        frequency = "weekly"
    elif has_intraday_kw or kind == "strategy":
        frequency = "intraday"
    else:
        frequency = "weekly"

    if kind == "factor" or any(k in lower for k in ("排序", "截面", "多空组合", "全市场", "u100")):
        shape = "cross_section"
    elif has_divergence or has_fib_or_sr or any(k in lower for k in ("事件", "形态", "背离", "突破", "反转", "止损", "止盈")):
        shape = "event"
    else:
        shape = "single_asset_timing"

    families: list[str] = ["price"]
    if any(k in lower for k in ("资金费", "funding")):
        families.append("funding")
    if any(k in lower for k in ("持仓量", "open interest", "多空比", "oi")):
        families.append("derivative_metrics")

    extra_data: list[str] = []
    if frequency == "intraday":
        extra_data.append("intraday_bars")
    if any(k in lower for k in ("订单簿", "盘口", "order book", "深度")):
        extra_data.append("order_book")
    if any(k in lower for k in ("市值", "行业", "基本面")):
        extra_data.append("classification_or_fundamentals")

    # Clean statement, mechanism, falsification
    first_chunk = re.split(r"[\n\r。！？!?]+", raw)[0].strip()
    statement = _clean_sentence(first_chunk or raw, 240)
    if len(raw) > len(first_chunk) + 10:
        mechanism = _clean_sentence(raw, 420)
    else:
        if is_zh:
            mechanism = f"基于所描述的市场结构与信号规则：{statement}；通过明确周期信号、仓位风控与成本约束验证是否存在稳定超额收益。"
        else:
            mechanism = f"Market structure and execution hypothesis: {statement}; verify edge net of fees and slippage."

    # Falsification check
    has_falsification_kw = any(k in lower for k in ("证伪", "失效", "止损", "回撤", "盈亏比", "夏普", "胜率", "bps", "负收益"))
    if is_zh:
        falsification = (
            "扣除双边手续费与滑点（>=8bps/侧）后，样本期净期望收益 <= 0、盈亏比 < 1.1 或信号数量不足导致统计不显著即证伪。"
        )
    else:
        falsification = (
            "Falsified if net expectancy <= 0, profit factor < 1.1 after round-trip fees & slippage, or sample trade count is insufficient."
        )

    url = _extract_url(raw)
    other_sources = [{"note": "导入的策略想法/外部笔记" if is_zh else "Imported strategy note", "url": url}] if url else []

    raw_draft = {
        "kind": kind,
        "direction": direction,
        "statement": statement,
        "mechanism": mechanism,
        "falsification": falsification,
        "frequency": frequency,
        "shape": shape,
        "extra_data": extra_data,
        "data_families": families,
        "plan": [],
        "other_sources": other_sources,
    }
    draft, fit_result = _sanitize_draft(raw_draft, data_families_fallback=families)

    # Gap checks & tailored recommendations
    missing_items: list[str] = []
    suggestions: list[str] = []

    if not explicit_symbol_given:
        missing_items.append("未明确指定交易币种或标的池（如 BTCUSDT / ETHUSDT 或 U100）" if is_zh else "Target symbol or universe not specified (e.g. BTCUSDT / ETHUSDT)")
    if not re.search(r"\b(?:1m|5m|15m|1h|4h|1d|1w)\b|分钟|小时|日线|周度", lower):
        missing_items.append("缺少明确的执行 K 线周期（如 1m / 5m / 15m / 周度调仓）" if is_zh else "Missing explicit execution timeframe (e.g. 5m / 15m / weekly)")
    if not any(k in lower for k in ("止损", "stop", "失效", "sl")):
        missing_items.append("缺少明确的止损价格/ATR倍数/结构失效规则" if is_zh else "Missing explicit stop-loss / invalidation rule")
    if not any(k in lower for k in ("止盈", "tp", "目标", "平仓", "出场")):
        missing_items.append("缺少止盈目标或分批平仓退出条件" if is_zh else "Missing take-profit or exit rule")
    if not any(k in lower for k in ("仓位", "风险", "每笔", "资金", "回撤", "日内最大")):
        missing_items.append("缺少单笔风险预算、每日最大亏损或最大交易次数限制" if is_zh else "Missing position sizing / risk-per-trade / daily loss cap")
    if not has_falsification_kw:
        missing_items.append("原文未给出可量化的“证伪门槛”（已自动补全保守默认证伪条件，请核对）" if is_zh else "No explicit quantitative falsification threshold in note (conservative default drafted)")
    missing_items.append("表单中「作者 (createdBy)」及回测「时间窗口 (start ~ end)」需人工确认填写" if is_zh else "Confirm Author name and backtest date window before running")

    if is_zh:
        suggestions.append("建议在正式回测前明确：① 目标币种、② 执行与高周期确认时间框、③ 止损/分批止盈比例、④ 手续费(4bps)与滑点(1tick)后是否仍保持正期望。")
        if has_divergence and not _extract_zones(raw, ("阻力", "pressure", "resistance", "支撑", "support")):
            suggestions.append("若需用「大背离反转策略」做精确位置回测，可在策略规格表单的“预设阻力区间 / 预设支撑区间”填入关键价格带（如 95000-95400），或保留启用 H1 Volume Profile POC/HVN 自动识别。")
        if detected_syms and minute_syms and any(s not in minute_syms for s in detected_syms):
            absent = [s for s in detected_syms if s not in minute_syms]
            suggestions.append(
                f"注意：标的 {', '.join(absent)} 暂未导入本地 minute_klines.db（当前已有 {', '.join(minute_syms) or '无'}）；若需回测该币种日内行情，请先同步分钟线或先切换已有分钟线标的。"
            )
        if not fit_result["paths"] and fit_result["missing"]:
            suggestions.append(f"当前频率/形态组合暂缺少底层能力（{', '.join(fit_result['missing'])}），将记为“暂无验证路径”供扩展优先级参考。")
    else:
        suggestions.append("Confirm target symbol(s), timeframes, stop/TP parameters, and realistic cost assumptions before running.")

    # Recommend next step + prefill
    if kind == "strategy" and frequency == "intraday" and shape != "cross_section":
        chosen_sym = next((s for s in detected_syms if s in minute_syms), None) or (
            detected_syms[0] if detected_syms else (minute_syms[0] if minute_syms else "BTCUSDT")
        )
        exec_tf, div_tf = _extract_tf_minutes(raw, 5)
        custom_ind_kws = (
            "vwap", "adx", "dmi", "ichimoku", "一目", "keltner", "肯特纳", "donchian", "唐奇安",
            "cci", "mfi", "obv", "cmf", "psar", "stoch", "kdj", "willr", "威廉", "量价", "volume profile", "突破",
        )
        uses_custom_engine = (
            any(k in lower for k in custom_ind_kws) and not has_divergence
        ) or ("自定义" in raw or "任意" in raw or "组合" in raw)
        if has_divergence or has_fib_or_sr:
            strategy_id = "divergence_reversal"
        elif dual_momentum:
            strategy_id = "configurable_ta_rule"
        elif uses_custom_engine:
            strategy_id = "generic_strategy"
        elif any(k in lower for k in ("均线", "ma20", "ma50", "金叉", "死叉")) and not any(
            k in lower for k in ("rsi", "布林", "supertrend", "背离", "4h", "高周期")
        ):
            strategy_id = "ma_crossover_intraday"
        elif has_ta_rule:
            strategy_id = "configurable_ta_rule"
        else:
            strategy_id = "generic_strategy"

        signal_kind = "macd_divergence"
        if dual_momentum and strategy_id == "configurable_ta_rule":
            signal_kind = "dual_tsmom"
        elif "rsi" in lower and "背离" in lower:
            signal_kind = "rsi_divergence"
        elif "rsi" in lower and any(k in lower for k in ("超买", "超卖", "oversold", "overbought", "<", ">")):
            signal_kind = "rsi_extremes"
        elif "布林" in lower or "bollinger" in lower or "bb" in lower:
            signal_kind = "bb_reversion"
        elif "supertrend" in lower or "超级趋势" in lower:
            signal_kind = "supertrend_flip"
        elif any(k in lower for k in ("均线", "ema", "sma", "hma", "金叉", "死叉")):
            signal_kind = "ma_cross"

        # Synthesize starter indicators & rules when generic_strategy is chosen from arbitrary spontaneous ideas
        gen_indicators: list[dict[str, Any]] = []
        gen_long: list[dict[str, Any]] = []
        gen_short: list[dict[str, Any]] = []
        if strategy_id == "generic_strategy":
            htf = max(exec_tf, 60)
            if "唐奇安" in lower or "donchian" in lower or "突破" in lower:
                gen_indicators.append({"alias": "dc_hi", "tf": exec_tf, "name": "dc", "params": {"length": 20}, "output": "upper"})
                gen_indicators.append({"alias": "dc_lo", "tf": exec_tf, "name": "dc", "params": {"length": 20}, "output": "lower"})
                gen_long.append({"left": "close", "op": ">", "right": "dc_hi", "offset_atr": -0.05, "offset_pct": 0.0})
                gen_short.append({"left": "close", "op": "<", "right": "dc_lo", "offset_atr": 0.05, "offset_pct": 0.0})
            if "vwap" in lower:
                gen_indicators.append({"alias": "vwap_d", "tf": exec_tf, "name": "vwap", "params": {"anchor": "day"}, "output": "vwap"})
                gen_long.append({"left": "close", "op": ">", "right": "vwap_d", "offset_atr": 0.0, "offset_pct": 0.0})
                gen_short.append({"left": "close", "op": "<", "right": "vwap_d", "offset_atr": 0.0, "offset_pct": 0.0})
            if "adx" in lower or "dmi" in lower:
                gen_indicators.append({"alias": "adx_htf", "tf": htf, "name": "dmi", "params": {"di_length": 14, "adx_smoothing": 14}, "output": "adx"})
                gen_long.append({"left": "adx_htf", "op": ">", "right": 20.0, "offset_atr": 0.0, "offset_pct": 0.0})
                gen_short.append({"left": "adx_htf", "op": ">", "right": 20.0, "offset_atr": 0.0, "offset_pct": 0.0})
            if not gen_indicators:
                gen_indicators = [
                    {"alias": "ema_fast", "tf": exec_tf, "name": "ema", "params": {"length": 20, "source": "close"}, "output": "value"},
                    {"alias": "ema_slow", "tf": exec_tf, "name": "ema", "params": {"length": 50, "source": "close"}, "output": "value"},
                    {"alias": "rsi_exec", "tf": exec_tf, "name": "rsi", "params": {"length": 14, "source": "close"}, "output": "rsi"},
                ]
                gen_long = [
                    {"left": "ema_fast", "op": "cross_above", "right": "ema_slow", "offset_atr": 0.0, "offset_pct": 0.0},
                    {"left": "rsi_exec", "op": "<", "right": 70.0, "offset_atr": 0.0, "offset_pct": 0.0},
                ]
                gen_short = [
                    {"left": "ema_fast", "op": "cross_below", "right": "ema_slow", "offset_atr": 0.0, "offset_pct": 0.0},
                    {"left": "rsi_exec", "op": ">", "right": 30.0, "offset_atr": 0.0, "offset_pct": 0.0},
                ]

        res_zones = _extract_zones(raw, ("阻力", "pressure", "resistance", "压力"))
        sup_zones = _extract_zones(raw, ("支撑", "support"))
        trigger_mode = "close" if ("收盘" in raw and "触发" in raw) else "trade"
        start_day, end_day = _extract_date_window(raw)
        risk_nums = _extract_risk_numbers(raw)

        next_step = {
            "target": "intraday_spec",
            "rationale": (
                f"检测到日内{'背离反转' if strategy_id == 'divergence_reversal' else ('通用自定义多周期规则' if strategy_id == 'generic_strategy' else '多周期指标')}策略逻辑，"
                f"已自动匹配标的 {chosen_sym} 与引擎 `{strategy_id}` ({exec_tf}m)。"
                if is_zh
                else f"Detected intraday rule logic; pre-filled {chosen_sym} on `{strategy_id}` ({exec_tf}m)."
            ),
            "prefill": {
                "name": _clean_sentence(first_chunk or ("策略探索回测" if is_zh else "Exploratory Backtest"), 64),
                "symbol": chosen_sym,
                "strategy_id": strategy_id,
                "exec_timeframe_minutes": exec_tf,
                "divergence_timeframe_minutes": div_tf,
                **({"start": start_day, "end": end_day} if start_day and end_day else {}),
                "trigger_mode": trigger_mode,
                "preset_resistance_text": "; ".join(res_zones),
                "preset_support_text": "; ".join(sup_zones),
                "tick_size": _COMMON_TICK_SIZE.get(chosen_sym, "0.01"),
                "signal_kind": signal_kind,
                "trade_direction": direction if direction in ("both", "long_only", "short_only") else "both",
                "htf_filter_mode": "ema_trend" if any(k in lower for k in ("4h", "1h", "d1", "高周期", "大周期", "顺大势")) else "none",
                **({"indicators": gen_indicators, "long_entry_rules": gen_long, "short_entry_rules": gen_short} if gen_indicators else {}),
                **risk_nums,
            },
        }
    elif kind == "strategy" and frequency == "weekly":
        valid_u100 = [s for s in detected_syms if not u100_syms or s in u100_syms]
        next_step = {
            "target": "strategy_spec",
            "rationale": "检测到周度趋势/组合规则，已准备预填「周度策略规格 (SP-*)」表单。" if is_zh else "Detected weekly strategy idea; pre-filled Strategy Spec draft.",
            "prefill": {
                "name": _clean_sentence(first_chunk or "周度策略回测", 64),
                "universe": "u100",
                "symbols": valid_u100,
                "rule": "trend_sign" if shape != "cross_section" else "quantile_long_short",
                "direction": "short" if direction == "short_only" else "long",
            },
        }
    elif kind == "factor" and fit_result["paths"]:
        expr_hint = "cs_zscore(ret_7d)"
        if "波动" in lower or "vol" in lower:
            expr_hint = "-ts_std(ret_1d, 28)"
        elif "成交" in lower or "量" in lower:
            expr_hint = "cs_rank(ts_mean(volume, 7) / ts_mean(volume, 28))"
        next_step = {
            "target": "factor_proposal",
            "rationale": "检测到横截面因子想法，已准备预填「新因子提案 (FP-*)」表达式草稿。" if is_zh else "Detected cross-sectional factor idea; pre-filled Factor Proposal draft.",
            "prefill": {
                "expression": expr_hint,
                "direction": "short" if direction == "short" else "long",
                "rationale": statement,
            },
        }
    else:
        next_step = {
            "target": "none",
            "rationale": "请先补充策略执行频率与决策规则后选择对应验证路径。" if is_zh else "Clarify frequency and rule structure before creating downstream spec.",
            "prefill": {},
        }

    return {
        "mode": "rule_fallback",
        "llm_configured": False,
        "model": None,
        "provider": None,
        "llm_error": None,
        "draft": draft,
        "fit": fit_result,
        "missing_items": missing_items,
        "suggestions": suggestions,
        "next_step": next_step,
        "available_symbols": {"minute": minute_syms, "u100_count": len(u100_syms)},
    }


def _strip_json_fences(raw: str) -> str:
    txt = raw.strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt, flags=re.IGNORECASE)
        txt = re.sub(r"\s*```$", "", txt)
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end > start:
        return txt[start : end + 1]
    return txt


async def assist_hypothesis(
    data_dir: Path | str,
    idea_text: str,
    *,
    locale: str = "zh",
    root: Path | str | None = None,
    chat_client: Any = None,
) -> dict[str, Any]:
    """Parse free-text strategy/factor idea via LLM (if configured) or deterministic rules."""
    data_path = Path(data_dir)
    baseline = _rule_based_assist(idea_text, data_dir=data_path, locale=locale)

    owns_client = False
    client = chat_client
    if client is None:
        try:
            client = llm_client.create_chat_client(temperature=0.1)
            owns_client = client is not None
        except Exception as exc:
            baseline["llm_error"] = str(exc)
            return baseline

    if client is None:
        note = (
            "当前运行本地结构化解析（未检测到 LLM API Key，可在环境变量配置 OPENAI_API_KEY / LLM_API_KEY 启用 AI 深度分析）。"
            if not locale.lower().startswith("en")
            else "Using local rule-based structured extraction (no LLM API key configured)."
        )
        baseline["suggestions"] = [note, *baseline["suggestions"]]
        return baseline

    lang_hint = "简体中文" if not locale.lower().startswith("en") else "English"
    minute_syms = baseline["available_symbols"]["minute"]
    system_prompt = (
        "You are SigForge Quant Research Copilot. Convert the user's raw trading or factor idea into strict JSON "
        "matching SigForge's hypothesis schema, audit missing quantitative details, provide concrete improvement "
        f"suggestions in {lang_hint}, and recommend the best next-step execution template.\n\n"
        "Allowed enums (STRICT):\n"
        f"- kind: {list(rh.KINDS)}\n"
        f"- direction for factor: {list(rh.DIRECTIONS_BY_KIND['factor'])}\n"
        f"- direction for strategy: {list(rh.DIRECTIONS_BY_KIND['strategy'])}\n"
        f"- frequency: {list(rh.FREQUENCIES)}\n"
        f"- shape: {list(rh.SHAPES)}\n"
        f"- extra_data: {list(rh.EXTRA_DATA)}\n"
        f"- data_families: {list(rh.FAMILIES)}\n"
        f"- intraday_spec strategy_id: ['generic_strategy', 'divergence_reversal', 'configurable_ta_rule', 'ma_crossover_intraday']\n"
        "- PREFER `strategy_id: 'generic_strategy'` for ANY novel, combined, or spontaneous intraday idea outside exact MACD divergence+Fib! "
        "For `generic_strategy`, populate `prefill.indicators` ([{\"alias\",\"tf\",\"name\",\"params\",\"output\"}]) using registered indicators "
        "(sma,ema,rma,wma,vwma,dema,tema,hma,macd,rsi,stoch,stoch_rsi,cci,willr,mom,roc,mfi,atr,bb,kc,dc,supertrend,dmi,psar,ichimoku,obv,cmf,vwap,volume_profile,pivot,price,macd_divergence,rsi_divergence), "
        "`prefill.long_entry_rules` / `prefill.short_entry_rules` ([{\"left\",\"op\",\"right\"}]), plus entry_order_mode ('market'|'atr_breakout'|'pullback_pct'|'dynamic_fib_zone'), stop_mode ('atr'|'pct'|'swing_hl'), tp_mode ('rr'|'atr'|'pct'|'none').\n"
        f"- configurable_ta_rule signal_kind: ['macd_divergence', 'rsi_divergence', 'ma_cross', 'dual_tsmom', 'rsi_extremes', 'bb_reversion', 'supertrend_flip']\n"
        f"- available minute symbols on disk: {minute_syms}\n"
        "- For target=='intraday_spec', prefill MUST use canonical keys only when known: "
        "symbol, strategy_id, exec_timeframe_minutes (int <= divergence_timeframe_minutes), "
        "divergence_timeframe_minutes (int), start ('YYYY-MM-DD'), end ('YYYY-MM-DD'), "
        "trigger_mode ('trade'|'close'), trade_direction ('both'|'long_only'|'short_only'), "
        "risk_per_trade (string digits), max_daily_loss (string digits), signal_kind, htf_filter_mode.\n\n"
        "Output ONLY valid JSON (keep text fields concise so reasoning + output fit cleanly) with top-level keys: "
        '{"draft": {"kind","direction","statement","mechanism","falsification","frequency","shape","extra_data","data_families","plan","other_sources"}, '
        '"missing_items": [str...], "suggestions": [str...], '
        '"next_step": {"target": "intraday_spec"|"strategy_spec"|"factor_proposal"|"none", "rationale": str, "prefill": {...}}}'
    )

    try:
        raw_reply = await client.chat(
            system=system_prompt,
            user=idea_text.strip(),
            max_tokens=6000,
            temperature=0.1,
        )
        if not raw_reply.strip():
            # Reasoning models can occasionally burn the token budget on internal thinking;
            # retry once with a compact-output hint and higher ceiling before falling back.
            raw_reply = await client.chat(
                system=system_prompt + "\nCRITICAL: Keep internal reasoning brief and return compact JSON now.",
                user=idea_text.strip(),
                max_tokens=8192,
                temperature=0.1,
            )
        if not raw_reply.strip():
            raise ValueError("LLM returned empty content (reasoning/token limit exhausted before JSON output)")
        cleaned = _strip_json_fences(raw_reply)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            snippet = cleaned.strip().replace("\n", " ")[:120] or "(empty)"
            raise ValueError(f"LLM did not return valid JSON ({exc.msg}; preview={snippet!r})") from exc
        if not isinstance(parsed, Mapping):
            raise ValueError("LLM output root must be a JSON object")

        raw_draft = parsed.get("draft") if isinstance(parsed.get("draft"), Mapping) else {}
        merged_draft = {**baseline["draft"], **{k: v for k, v in raw_draft.items() if v not in (None, "")}}
        draft, fit_result = _sanitize_draft(merged_draft, data_families_fallback=baseline["draft"]["data_families"])

        raw_missing = parsed.get("missing_items")
        missing_items = [str(x).strip() for x in raw_missing if str(x).strip()] if isinstance(raw_missing, list) else baseline["missing_items"]
        raw_sugg = parsed.get("suggestions")
        suggestions = [str(x).strip() for x in raw_sugg if str(x).strip()] if isinstance(raw_sugg, list) else baseline["suggestions"]

        raw_next = parsed.get("next_step") if isinstance(parsed.get("next_step"), Mapping) else {}
        target = str(raw_next.get("target") or baseline["next_step"]["target"])
        if target not in ("intraday_spec", "strategy_spec", "factor_proposal", "none"):
            target = baseline["next_step"]["target"]
        base_prefill = baseline["next_step"]["prefill"] if target == baseline["next_step"]["target"] else {}
        raw_prefill = raw_next.get("prefill") if isinstance(raw_next.get("prefill"), Mapping) else {}
        norm_raw = {k: v for k, v in raw_prefill.items() if v is not None}
        if target == "intraday_spec":
            _enforce_intraday_tf_order(norm_raw)
        merged_prefill = {**base_prefill, **norm_raw}
        if target == "intraday_spec":
            _enforce_intraday_tf_order(merged_prefill)

        return {
            "mode": "llm",
            "llm_configured": True,
            "model": getattr(client, "model", None),
            "provider": getattr(client, "provider", None),
            "llm_error": None,
            "draft": draft,
            "fit": fit_result,
            "missing_items": missing_items,
            "suggestions": suggestions,
            "next_step": {
                "target": target,
                "rationale": str(raw_next.get("rationale") or baseline["next_step"]["rationale"]),
                "prefill": merged_prefill,
            },
            "available_symbols": baseline["available_symbols"],
        }
    except Exception as exc:
        baseline["llm_configured"] = True
        baseline["model"] = getattr(client, "model", None)
        baseline["provider"] = getattr(client, "provider", None)
        baseline["llm_error"] = str(exc)
        warn = (
            f"AI 模型调用失败（{exc}），已自动切换为本地结构化解析。"
            if not locale.lower().startswith("en")
            else f"LLM call failed ({exc}); fell back to local structured extraction."
        )
        baseline["suggestions"] = [warn, *baseline["suggestions"]]
        return baseline
    finally:
        if owns_client and hasattr(client, "aclose"):
            try:
                await client.aclose()
            except Exception:
                pass
