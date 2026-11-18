"""TradingView-aligned Technical Indicator Registry and unified compute engine.

This catalog gives SigForge an explicit, inspectable vocabulary of market indicators (``ta.*``
semantics: moving averages, MACD, RSI, Bollinger Bands, ATR, SuperTrend, Ichimoku, VWAP,
Volume Profile, Pivots, etc.). They operate on single-asset OHLCV time series and are strictly
distinct from cross-sectional panel factors in ``sigforge.layer2_factor``.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from sigforge.indicators.moving_averages import dema, ema, hma, rma, sma, tema, vwma, wma
from sigforge.indicators.oscillators import cci, macd, mfi, mom, roc, rsi, stoch, stoch_rsi, willr
from sigforge.indicators.series import OHLCVSeries
from sigforge.indicators.volatility_trend import atr, bb, dc, dmi, ichimoku, kc, psar, supertrend, true_range
from sigforge.indicators.volume_structure import cmf, obv, pivothigh, pivotlow, volume_profile, vwap

SCOPE_SINGLE_ASSET_SERIES = "single_asset_time_series"


@dataclass(frozen=True)
class ParamSpec:
    name: str
    kind: str  # "int" | "float" | "str" | "bool"
    default: int | float | str | bool
    min_value: int | float | None = None
    max_value: int | float | None = None
    choices: tuple[str, ...] | None = None
    description: str = ""


@dataclass(frozen=True)
class OutputSpec:
    name: str
    description: str


@dataclass(frozen=True)
class IndicatorSpec:
    id: str
    display_name: str
    tv_name: str
    category: str  # "moving_average" | "momentum" | "volatility" | "trend" | "volume" | "structure"
    inputs: tuple[str, ...]
    params: tuple[ParamSpec, ...]
    outputs: tuple[OutputSpec, ...]
    warmup_formula: str
    description: str
    compute_fn: Callable[[OHLCVSeries, Mapping[str, Any]], dict[str, np.ndarray]]


def _src(series: OHLCVSeries, source: str) -> np.ndarray:
    if source == "close":
        return series.close
    if source == "open":
        return series.open
    if source == "high":
        return series.high
    if source == "low":
        return series.low
    if source == "hl2":
        return 0.5 * (series.high + series.low)
    if source == "hlc3":
        return (series.high + series.low + series.close) / 3.0
    if source == "ohlc4":
        return 0.25 * (series.open + series.high + series.low + series.close)
    raise ValueError(f"unsupported price source {source!r}")


_SOURCE_PARAM = ParamSpec(
    "source",
    "str",
    "close",
    choices=("close", "open", "high", "low", "hl2", "hlc3", "ohlc4"),
    description="输入价格序列",
)


def _ma_spec(
    ind_id: str,
    display_name: str,
    tv_name: str,
    fn: Callable[[np.ndarray, int], np.ndarray],
    default_len: int,
    description: str,
    warmup: str,
) -> IndicatorSpec:
    return IndicatorSpec(
        id=ind_id,
        display_name=display_name,
        tv_name=tv_name,
        category="moving_average",
        inputs=("close",),
        params=(
            ParamSpec("length", "int", default_len, 1, 1000, description="均线周期"),
            _SOURCE_PARAM,
        ),
        outputs=(OutputSpec("value", f"{display_name} 序列"),),
        warmup_formula=warmup,
        description=description,
        compute_fn=lambda s, p, _fn=fn: {"value": _fn(_src(s, str(p["source"])), int(p["length"]))},
    )


def _compute_vwma(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    return {"value": vwma(_src(s, str(p["source"])), s.volume, int(p["length"]))}


def _compute_macd(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = macd(_src(s, str(p["source"])), fast=int(p["fast"]), slow=int(p["slow"]), signal_length=int(p["signal"]))
    return {"macd": res.macd, "signal": res.signal, "histogram": res.histogram}


def _compute_rsi(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    return {"rsi": rsi(_src(s, str(p["source"])), length=int(p["length"]))}


def _compute_stoch(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = stoch(s.high, s.low, s.close, k_length=int(p["k_length"]), k_smoothing=int(p["k_smoothing"]), d_length=int(p["d_length"]))
    return {"k": res.k, "d": res.d}


def _compute_stoch_rsi(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = stoch_rsi(
        _src(s, str(p["source"])),
        rsi_length=int(p["rsi_length"]),
        stoch_length=int(p["stoch_length"]),
        k_length=int(p["k_length"]),
        d_length=int(p["d_length"]),
    )
    return {"k": res.k, "d": res.d}


def _compute_bb(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = bb(_src(s, str(p["source"])), length=int(p["length"]), mult=float(p["mult"]))
    return {"basis": res.basis, "upper": res.upper, "lower": res.lower, "bandwidth": res.bandwidth, "percent_b": res.percent_b}


def _compute_kc(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = kc(s.high, s.low, s.close, length=int(p["length"]), mult=float(p["mult"]), use_true_range=bool(p["use_true_range"]))
    return {"basis": res.basis, "upper": res.upper, "lower": res.lower}


def _compute_dc(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = dc(s.high, s.low, length=int(p["length"]))
    return {"basis": res.basis, "upper": res.upper, "lower": res.lower}


def _compute_supertrend(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = supertrend(s.high, s.low, s.close, factor=float(p["factor"]), atr_period=int(p["atr_period"]))
    return {"supertrend": res.supertrend, "direction": res.direction}


def _compute_dmi(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = dmi(s.high, s.low, s.close, di_length=int(p["di_length"]), adx_smoothing=int(p["adx_smoothing"]))
    return {"plus_di": res.plus_di, "minus_di": res.minus_di, "adx": res.adx}


def _compute_ichimoku(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    res = ichimoku(
        s.high,
        s.low,
        tenkan_len=int(p["tenkan"]),
        kijun_len=int(p["kijun"]),
        senkou_b_len=int(p["senkou_b"]),
        displacement=int(p["displacement"]),
    )
    return {"tenkan": res.tenkan, "kijun": res.kijun, "senkou_a": res.senkou_a, "senkou_b": res.senkou_b}


def _compute_pivots(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    left, right = int(p["left"]), int(p["right"])
    ph = pivothigh(s.high, left=left, right=right)
    pl = pivotlow(s.low, left=left, right=right)
    hi_series = np.full(len(s), np.nan, dtype=np.float64)
    lo_series = np.full(len(s), np.nan, dtype=np.float64)
    # Placed causally at the confirmation bar (`index + right`), never back-painted onto `index`.
    if len(ph.confirmed_indices):
        hi_series[ph.confirmed_indices] = ph.values
    if len(pl.confirmed_indices):
        lo_series[pl.confirmed_indices] = pl.values
    return {"pivot_high": hi_series, "pivot_low": lo_series}


def _compute_volume_profile_series(s: OHLCVSeries, p: Mapping[str, Any]) -> dict[str, np.ndarray]:
    """Causal rolling Volume Profile (POC / VAH / VAL) over the trailing ``lookback`` bars."""
    lookback = int(p["lookback"])
    bins = int(p["bins"])
    va_pct = float(p["value_area_pct"])
    n = len(s)
    poc = np.full(n, np.nan, dtype=np.float64)
    vah = np.full(n, np.nan, dtype=np.float64)
    val = np.full(n, np.nan, dtype=np.float64)
    for i in range(lookback - 1, n):
        start = max(0, i - lookback + 1)
        vp = volume_profile(
            s.high[start : i + 1],
            s.low[start : i + 1],
            s.close[start : i + 1],
            s.volume[start : i + 1],
            bins=bins,
            value_area_pct=va_pct,
        )
        if vp is not None:
            poc[i], vah[i], val[i] = vp.poc, vp.vah, vp.val
    return {"poc": poc, "vah": vah, "val": val}


_SPECS: tuple[IndicatorSpec, ...] = (
    # Moving Averages
    _ma_spec("sma", "简单移动平均线 (SMA)", "ta.sma", sma, 20, "等权算术移动平均（如 MA20 / MA50 / MA200）", "length"),
    _ma_spec("ema", "指数移动平均线 (EMA)", "ta.ema", ema, 20, "SMA 种子的指数加权均线（TradingView 口径）", "length"),
    _ma_spec("rma", "Wilder 平滑均线 (RMA/SMMA)", "ta.rma", rma, 14, "Wilder 平滑均线（RSI/ATR 基础）", "length"),
    _ma_spec("wma", "线性加权移动平均线 (WMA)", "ta.wma", wma, 20, "权重线性递增的移动平均线", "length"),
    IndicatorSpec(
        id="vwma",
        display_name="成交量加权移动平均线 (VWMA)",
        tv_name="ta.vwma",
        category="moving_average",
        inputs=("close", "volume"),
        params=(ParamSpec("length", "int", 20, 1, 1000, description="均线周期"), _SOURCE_PARAM),
        outputs=(OutputSpec("value", "VWMA 序列"),),
        warmup_formula="length",
        description="按成交量加权的移动平均线",
        compute_fn=_compute_vwma,
    ),
    _ma_spec("dema", "双指数移动平均线 (DEMA)", "DEMA", dema, 20, "2*EMA - EMA(EMA)，减少滞后", "2 * length - 1"),
    _ma_spec("tema", "三指数移动平均线 (TEMA)", "TEMA", tema, 20, "3*EMA - 3*EMA2 + EMA3，低滞后均线", "3 * length - 2"),
    _ma_spec("hma", "Hull 移动平均线 (HMA)", "ta.hma", hma, 20, "加权均线嵌套以兼顾平滑与低滞后", "length + sqrt(length)"),
    # Momentum & Oscillators
    IndicatorSpec(
        id="macd",
        display_name="MACD 指数平滑异同平均线",
        tv_name="ta.macd",
        category="momentum",
        inputs=("close",),
        params=(
            ParamSpec("fast", "int", 12, 1, 200, description="快线 EMA 周期"),
            ParamSpec("slow", "int", 26, 2, 500, description="慢线 EMA 周期"),
            ParamSpec("signal", "int", 9, 1, 200, description="信号线 EMA 周期"),
            _SOURCE_PARAM,
        ),
        outputs=(
            OutputSpec("macd", "MACD 快线 (DIF = EMA(fast) - EMA(slow))"),
            OutputSpec("signal", "MACD 信号线 (DEA = EMA(macd, signal))"),
            OutputSpec("histogram", "动能柱 (MACD - Signal)"),
        ),
        warmup_formula="slow + signal - 1",
        description="MACD 趋势动能与背离核心指标（TradingView ta.macd）",
        compute_fn=_compute_macd,
    ),
    IndicatorSpec(
        id="rsi",
        display_name="相对强弱指数 (RSI)",
        tv_name="ta.rsi",
        category="momentum",
        inputs=("close",),
        params=(ParamSpec("length", "int", 14, 1, 200, description="RSI 周期"), _SOURCE_PARAM),
        outputs=(OutputSpec("rsi", "RSI 值 [0, 100]"),),
        warmup_formula="length + 1",
        description="Wilder 平滑相对强弱指标（常配超买 70 / 超卖 30）",
        compute_fn=_compute_rsi,
    ),
    IndicatorSpec(
        id="stoch",
        display_name="随机指标 (Stochastic)",
        tv_name="ta.stoch",
        category="momentum",
        inputs=("high", "low", "close"),
        params=(
            ParamSpec("k_length", "int", 14, 1, 200, description="%K 回看周期"),
            ParamSpec("k_smoothing", "int", 1, 1, 50, description="%K 平滑周期"),
            ParamSpec("d_length", "int", 3, 1, 50, description="%D 平滑周期"),
        ),
        outputs=(OutputSpec("k", "%K 线"), OutputSpec("d", "%D 线")),
        warmup_formula="k_length + k_smoothing + d_length - 2",
        description="随机震荡指标（KD）",
        compute_fn=_compute_stoch,
    ),
    IndicatorSpec(
        id="stoch_rsi",
        display_name="随机 RSI (StochRSI)",
        tv_name="StochRSI",
        category="momentum",
        inputs=("close",),
        params=(
            ParamSpec("rsi_length", "int", 14, 1, 200, description="RSI 周期"),
            ParamSpec("stoch_length", "int", 14, 1, 200, description="Stoch 周期"),
            ParamSpec("k_length", "int", 3, 1, 50, description="%K 平滑"),
            ParamSpec("d_length", "int", 3, 1, 50, description="%D 平滑"),
            _SOURCE_PARAM,
        ),
        outputs=(OutputSpec("k", "StochRSI %K"), OutputSpec("d", "StochRSI %D")),
        warmup_formula="rsi_length + stoch_length + k_length + d_length",
        description="对 RSI 序列计算随机指标",
        compute_fn=_compute_stoch_rsi,
    ),
    IndicatorSpec(
        id="cci",
        display_name="顺势指标 (CCI)",
        tv_name="ta.cci",
        category="momentum",
        inputs=("high", "low", "close"),
        params=(ParamSpec("length", "int", 20, 1, 500, description="CCI 周期"),),
        outputs=(OutputSpec("value", "CCI 值"),),
        warmup_formula="length",
        description="典型价格偏离平均绝对偏差的标准化动量",
        compute_fn=lambda s, p: {"value": cci(s.high, s.low, s.close, length=int(p["length"]))},
    ),
    IndicatorSpec(
        id="willr",
        display_name="威廉指标 (Williams %R)",
        tv_name="ta.wpr",
        category="momentum",
        inputs=("high", "low", "close"),
        params=(ParamSpec("length", "int", 14, 1, 500, description="回看周期"),),
        outputs=(OutputSpec("value", "Williams %R [-100, 0]"),),
        warmup_formula="length",
        description="收盘价在区间高低点中的相对位置",
        compute_fn=lambda s, p: {"value": willr(s.high, s.low, s.close, length=int(p["length"]))},
    ),
    IndicatorSpec(
        id="mom",
        display_name="动量指标 (Momentum)",
        tv_name="ta.mom",
        category="momentum",
        inputs=("close",),
        params=(ParamSpec("length", "int", 10, 1, 500, description="动量步长"), _SOURCE_PARAM),
        outputs=(OutputSpec("value", "价格差值"),),
        warmup_formula="length + 1",
        description="当前价与 N 根前价格之差",
        compute_fn=lambda s, p: {"value": mom(_src(s, str(p["source"])), length=int(p["length"]))},
    ),
    IndicatorSpec(
        id="roc",
        display_name="变动率 (ROC)",
        tv_name="ta.roc",
        category="momentum",
        inputs=("close",),
        params=(ParamSpec("length", "int", 9, 1, 500, description="ROC 步长"), _SOURCE_PARAM),
        outputs=(OutputSpec("value", "百分比变化 (%)"),),
        warmup_formula="length + 1",
        description="N 根价格百分比变化率",
        compute_fn=lambda s, p: {"value": roc(_src(s, str(p["source"])), length=int(p["length"]))},
    ),
    IndicatorSpec(
        id="mfi",
        display_name="资金流量指标 (MFI)",
        tv_name="ta.mfi",
        category="momentum",
        inputs=("high", "low", "close", "volume"),
        params=(ParamSpec("length", "int", 14, 1, 500, description="MFI 周期"),),
        outputs=(OutputSpec("value", "MFI [0, 100]"),),
        warmup_formula="length + 1",
        description="结合成交量的 RSI 资金流量强弱指标",
        compute_fn=lambda s, p: {"value": mfi(s.high, s.low, s.close, s.volume, length=int(p["length"]))},
    ),
    # Volatility & Channels
    IndicatorSpec(
        id="tr",
        display_name="真实波幅 (True Range)",
        tv_name="ta.tr",
        category="volatility",
        inputs=("high", "low", "close"),
        params=(),
        outputs=(OutputSpec("value", "True Range"),),
        warmup_formula="1",
        description="考虑跳空的单根真实波动幅度",
        compute_fn=lambda s, p: {"value": true_range(s.high, s.low, s.close, handle_na=True)},
    ),
    IndicatorSpec(
        id="atr",
        display_name="平均真实波幅 (ATR)",
        tv_name="ta.atr",
        category="volatility",
        inputs=("high", "low", "close"),
        params=(ParamSpec("length", "int", 14, 1, 500, description="ATR 周期"),),
        outputs=(OutputSpec("atr", "Wilder ATR 值"),),
        warmup_formula="length",
        description="Wilder 平滑平均真实波幅（关键位容差与止损尺度）",
        compute_fn=lambda s, p: {"atr": atr(s.high, s.low, s.close, length=int(p["length"]))},
    ),
    IndicatorSpec(
        id="bb",
        display_name="布林带 (Bollinger Bands)",
        tv_name="ta.bb",
        category="volatility",
        inputs=("close",),
        params=(
            ParamSpec("length", "int", 20, 1, 500, description="中轨均线周期"),
            ParamSpec("mult", "float", 2.0, 0.1, 10.0, description="标准差倍数"),
            _SOURCE_PARAM,
        ),
        outputs=(
            OutputSpec("basis", "中轨 SMA"),
            OutputSpec("upper", "上轨"),
            OutputSpec("lower", "下轨"),
            OutputSpec("bandwidth", "带宽"),
            OutputSpec("percent_b", "%B 位置"),
        ),
        warmup_formula="length",
        description="基于总体标准差的布林带通道",
        compute_fn=_compute_bb,
    ),
    IndicatorSpec(
        id="kc",
        display_name="肯特纳通道 (Keltner Channels)",
        tv_name="ta.kc",
        category="volatility",
        inputs=("high", "low", "close"),
        params=(
            ParamSpec("length", "int", 20, 1, 500, description="EMA 周期"),
            ParamSpec("mult", "float", 1.5, 0.1, 10.0, description="波幅倍数"),
            ParamSpec("use_true_range", "bool", True, description="是否使用真实波幅"),
        ),
        outputs=(OutputSpec("basis", "中轨 EMA"), OutputSpec("upper", "上轨"), OutputSpec("lower", "下轨")),
        warmup_formula="length",
        description="EMA 与真实波幅构成的趋势波动通道",
        compute_fn=_compute_kc,
    ),
    IndicatorSpec(
        id="dc",
        display_name="唐奇安通道 (Donchian Channels)",
        tv_name="Donchian",
        category="volatility",
        inputs=("high", "low"),
        params=(ParamSpec("length", "int", 20, 1, 500, description="通道回看周期"),),
        outputs=(OutputSpec("basis", "中轨"), OutputSpec("upper", "N 周期最高价"), OutputSpec("lower", "N 周期最低价")),
        warmup_formula="length",
        description="最近 N 根最高与最低构成的突破通道",
        compute_fn=_compute_dc,
    ),
    # Trend Systems
    IndicatorSpec(
        id="supertrend",
        display_name="超级趋势 (SuperTrend)",
        tv_name="ta.supertrend",
        category="trend",
        inputs=("high", "low", "close"),
        params=(
            ParamSpec("factor", "float", 3.0, 0.5, 20.0, description="ATR 乘数"),
            ParamSpec("atr_period", "int", 10, 1, 200, description="ATR 周期"),
        ),
        outputs=(OutputSpec("supertrend", "趋势跟踪止损线"), OutputSpec("direction", "趋势方向 (+1 多 / -1 空)")),
        warmup_formula="atr_period",
        description="ATR 跟踪止损与趋势状态切换指标",
        compute_fn=_compute_supertrend,
    ),
    IndicatorSpec(
        id="dmi",
        display_name="趋向指标 (DMI / ADX)",
        tv_name="ta.dmi",
        category="trend",
        inputs=("high", "low", "close"),
        params=(
            ParamSpec("di_length", "int", 14, 1, 200, description="DI 周期"),
            ParamSpec("adx_smoothing", "int", 14, 1, 200, description="ADX 平滑周期"),
        ),
        outputs=(OutputSpec("plus_di", "+DI"), OutputSpec("minus_di", "-DI"), OutputSpec("adx", "ADX 趋势强度")),
        warmup_formula="di_length + adx_smoothing",
        description="方向运动指数与 ADX 趋势强度",
        compute_fn=_compute_dmi,
    ),
    IndicatorSpec(
        id="psar",
        display_name="抛物线转向 (Parabolic SAR)",
        tv_name="ta.sar",
        category="trend",
        inputs=("high", "low"),
        params=(
            ParamSpec("start", "float", 0.02, 0.001, 0.5, description="初始加速因子"),
            ParamSpec("inc", "float", 0.02, 0.001, 0.5, description="步进增量"),
            ParamSpec("maximum", "float", 0.2, 0.01, 1.0, description="最大加速因子"),
        ),
        outputs=(OutputSpec("sar", "SAR 转向价位"),),
        warmup_formula="2",
        description="抛物线追踪止损点",
        compute_fn=lambda s, p: {"sar": psar(s.high, s.low, start=float(p["start"]), inc=float(p["inc"]), maximum=float(p["maximum"]))},
    ),
    IndicatorSpec(
        id="ichimoku",
        display_name="一目均衡表 (Ichimoku Cloud)",
        tv_name="Ichimoku",
        category="trend",
        inputs=("high", "low"),
        params=(
            ParamSpec("tenkan", "int", 9, 1, 200, description="转换线周期"),
            ParamSpec("kijun", "int", 26, 1, 300, description="基准线周期"),
            ParamSpec("senkou_b", "int", 52, 1, 500, description="先行带 B 周期"),
            ParamSpec("displacement", "int", 26, 1, 200, description="云带前移根数"),
        ),
        outputs=(
            OutputSpec("tenkan", "转换线 Tenkan-sen"),
            OutputSpec("kijun", "基准线 Kijun-sen"),
            OutputSpec("senkou_a", "先行带 A（按 displacement 因果对齐至当前柱）"),
            OutputSpec("senkou_b", "先行带 B（按 displacement 因果对齐至当前柱）"),
        ),
        warmup_formula="senkou_b + displacement",
        description="一目均衡表多线支撑阻力与云层",
        compute_fn=_compute_ichimoku,
    ),
    # Volume & Structure
    IndicatorSpec(
        id="obv",
        display_name="能量潮 (OBV)",
        tv_name="ta.obv",
        category="volume",
        inputs=("close", "volume"),
        params=(),
        outputs=(OutputSpec("obv", "累积量能"),),
        warmup_formula="1",
        description="按收盘涨跌符号累积的成交量指标",
        compute_fn=lambda s, p: {"obv": obv(s.close, s.volume)},
    ),
    IndicatorSpec(
        id="cmf",
        display_name="蔡金资金流 (CMF)",
        tv_name="CMF",
        category="volume",
        inputs=("high", "low", "close", "volume"),
        params=(ParamSpec("length", "int", 20, 1, 500, description="CMF 周期"),),
        outputs=(OutputSpec("cmf", "CMF [-1, 1]"),),
        warmup_formula="length",
        description="收盘位置加权的区间资金流强度",
        compute_fn=lambda s, p: {"cmf": cmf(s.high, s.low, s.close, s.volume, length=int(p["length"]))},
    ),
    IndicatorSpec(
        id="vwap",
        display_name="成交量加权均价 (VWAP)",
        tv_name="ta.vwap",
        category="volume",
        inputs=("high", "low", "close", "volume", "ts"),
        params=(ParamSpec("anchor", "str", "day", choices=("day", "week", "session"), description="重置锚点"),),
        outputs=(OutputSpec("vwap", "VWAP 均价"),),
        warmup_formula="1",
        description="按自然日/周/时段锚定累积的成交量加权平均价",
        compute_fn=lambda s, p: {"vwap": vwap(s.high, s.low, s.close, s.volume, s.ts, anchor=str(p["anchor"]))},
    ),
    IndicatorSpec(
        id="volume_profile",
        display_name="成交密集区 (Volume Profile POC/VA)",
        tv_name="Volume Profile",
        category="structure",
        inputs=("high", "low", "close", "volume"),
        params=(
            ParamSpec("lookback", "int", 120, 10, 5000, description="滚动回看 K 线根数"),
            ParamSpec("bins", "int", 24, 5, 200, description="价格分桶数"),
            ParamSpec("value_area_pct", "float", 0.70, 0.3, 0.95, description="价值区成交量占比"),
        ),
        outputs=(OutputSpec("poc", "控制点 POC（成交最密集价格）"), OutputSpec("vah", "价值区上沿 VAH"), OutputSpec("val", "价值区下沿 VAL")),
        warmup_formula="lookback",
        description="滚动量价分布控制点与价值区间（用于关键支撑阻力识别）",
        compute_fn=_compute_volume_profile_series,
    ),
    IndicatorSpec(
        id="pivot",
        display_name="分形摆动高低点 (Pivot High / Low)",
        tv_name="ta.pivothigh / ta.pivotlow",
        category="structure",
        inputs=("high", "low"),
        params=(
            ParamSpec("left", "int", 3, 1, 50, description="左侧比较 K 线数"),
            ParamSpec("right", "int", 3, 1, 50, description="右侧确认 K 线数"),
        ),
        outputs=(OutputSpec("pivot_high", "确认后的摆动高点（写在确认柱）"), OutputSpec("pivot_low", "确认后的摆动低点（写在确认柱）")),
        warmup_formula="left + right + 1",
        description="因果确认的摆动结构点，右侧 K 线走完才出现，杜绝未来函数",
        compute_fn=_compute_pivots,
    ),
)

INDICATOR_REGISTRY: Mapping[str, IndicatorSpec] = {spec.id: spec for spec in _SPECS}
CATEGORIES = ("moving_average", "momentum", "volatility", "trend", "volume", "structure")


def get_indicator(name: str) -> IndicatorSpec:
    spec = INDICATOR_REGISTRY.get(name)
    if spec is None:
        raise KeyError(f"unknown technical indicator: {name!r}")
    return spec


def resolve_params(spec: IndicatorSpec, raw: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Validate and fill default parameters for an indicator."""
    supplied = dict(raw or {})
    unknown = set(supplied) - {p.name for p in spec.params}
    if unknown:
        raise ValueError(f"{spec.id}: unknown parameter(s) {sorted(unknown)}")
    resolved: dict[str, Any] = {}
    for p in spec.params:
        val = supplied.get(p.name, p.default)
        if p.kind == "int":
            if isinstance(val, bool) or not isinstance(val, (int, float)) or int(val) != val:
                raise ValueError(f"{spec.id}.{p.name}: expected int, got {val!r}")
            v = int(val)
            if p.min_value is not None and v < p.min_value:
                raise ValueError(f"{spec.id}.{p.name}: {v} < {p.min_value}")
            if p.max_value is not None and v > p.max_value:
                raise ValueError(f"{spec.id}.{p.name}: {v} > {p.max_value}")
            resolved[p.name] = v
        elif p.kind == "float":
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"{spec.id}.{p.name}: expected float, got {val!r}")
            v_f = float(val)
            if p.min_value is not None and v_f < float(p.min_value):
                raise ValueError(f"{spec.id}.{p.name}: {v_f} < {p.min_value}")
            if p.max_value is not None and v_f > float(p.max_value):
                raise ValueError(f"{spec.id}.{p.name}: {v_f} > {p.max_value}")
            resolved[p.name] = v_f
        elif p.kind == "bool":
            if not isinstance(val, bool):
                raise ValueError(f"{spec.id}.{p.name}: expected bool, got {val!r}")
            resolved[p.name] = val
        elif p.kind == "str":
            s_val = str(val)
            if p.choices and s_val not in p.choices:
                raise ValueError(f"{spec.id}.{p.name}: {s_val!r} not in {p.choices}")
            resolved[p.name] = s_val
    return resolved


def compute_indicator(name: str, series: OHLCVSeries, **params: Any) -> dict[str, np.ndarray]:
    """Compute a registered TradingView-aligned indicator on ``series``."""
    spec = get_indicator(name)
    resolved = resolve_params(spec, params)
    return spec.compute_fn(series, resolved)


def compute_bundle(
    series: OHLCVSeries,
    requests: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Evaluate a list of ``{"name": ..., "params": {...}, "alias": ...}`` indicator requests on ``series``."""
    results: list[dict[str, Any]] = []
    for req in requests:
        name = str(req.get("name") or "")
        spec = get_indicator(name)
        resolved = resolve_params(spec, req.get("params") if isinstance(req.get("params"), Mapping) else None)
        outputs = spec.compute_fn(series, resolved)
        serial = {
            k: [None if not np.isfinite(float(v)) else round(float(v), 8) for v in arr]
            for k, arr in outputs.items()
        }
        latest = {k: (vals[-1] if vals else None) for k, vals in serial.items()}
        results.append(
            {
                "id": spec.id,
                "alias": str(req.get("alias") or spec.id),
                "tv_name": spec.tv_name,
                "params": resolved,
                "outputs": serial,
                "latest": latest,
            }
        )
    return results


def catalog_view() -> dict[str, Any]:
    """Read-only metadata view of all registered market technical indicators."""
    items = []
    for spec in _SPECS:
        items.append(
            {
                "id": spec.id,
                "display_name": spec.display_name,
                "tv_name": spec.tv_name,
                "category": spec.category,
                "scope": SCOPE_SINGLE_ASSET_SERIES,
                "inputs": list(spec.inputs),
                "params": [asdict(p) for p in spec.params],
                "outputs": [asdict(o) for o in spec.outputs],
                "warmup_formula": spec.warmup_formula,
                "description": spec.description,
            }
        )
    return {
        "indicators": items,
        "categories": list(CATEGORIES),
        "count": len(items),
        "scope": SCOPE_SINGLE_ASSET_SERIES,
        "distinction": (
            "Technical indicators compute causal single-asset OHLCV time-series values aligned with TradingView ta.* "
            "semantics; they are separate from cross-sectional panel factors in layer2_factor."
        ),
        "source": "sigforge.indicators.catalog",
    }
