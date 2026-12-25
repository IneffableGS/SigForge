"""Authoritative machine-readable parameter schema & validator for the three CS-MAPT workbenches.

Schema version: ``cs_mapt_param_schema/1``
Strategies:
  - ``CS-MAPT-CS``: Cross-Sectional Multi-Factor Momentum
  - ``CS-MAPT-INTRA``: Intraday Multi-Clock Trend & Structure Timing
  - ``CS-MAPT-EVT``: Dual-Alpha, Probabilistic Expectancy & EVT Tail Risk Fusion

Design invariants:
  1. Single source of truth for frontend & backend; zero unconsumed pseudo-parameters.
  2. Every EDITABLE parameter is consumed by the corresponding parameterized runner.
  3. Data-deficient or uncalibrated items are explicitly marked DATA_BLOCKED or
     GOVERNANCE_LOCKED with concrete blocker codes, never silently faked.
  4. Research-only: authorizes_orders is always False; Holdout (>= 2026-12-01 UTC) is sealed.
"""
from __future__ import annotations

import copy
import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

from sigforge.application.research_records import spec_sha256

SCHEMA_VERSION = "cs_mapt_param_schema/1"
HOLDOUT_CUTOFF_UTC = "2026-12-01"
DEFAULT_START_UTC = "2025-10-27"
DEFAULT_END_UTC = "2026-09-26"
MAX_SENSITIVITY_POINTS = 9

STRATEGY_IDS = ("CS-MAPT-CS", "CS-MAPT-INTRA", "CS-MAPT-EVT")
STRATEGY_KIND_MAP = {
    "CS-MAPT-CS": "cs_mapt_cs",
    "CS-MAPT-INTRA": "cs_mapt_intra",
    "CS-MAPT-EVT": "cs_mapt_evt",
}
KIND_STRATEGY_MAP = {v: k for k, v in STRATEGY_KIND_MAP.items()}

FIXED_20_UNIVERSE = (
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
    "DOGEUSDT", "ADAUSDT", "LINKUSDT", "LTCUSDT", "TRXUSDT",
    "UNIUSDT", "NEARUSDT", "AAVEUSDT", "SUIUSDT", "TAOUSDT",
    "ENAUSDT", "WLDUSDT", "ZECUSDT", "1000PEPEUSDT", "PUMPUSDT",
)

COST_SCENARIOS: dict[str, dict[str, float]] = {
    "LOW": {"taker_bps": 3.0, "slippage_bps": 2.0},
    "BASE": {"taker_bps": 5.0, "slippage_bps": 3.5},
    "HIGH": {"taker_bps": 8.0, "slippage_bps": 7.0},
}

# ---------------------------------------------------------------------------
# Parameter definitions
# ---------------------------------------------------------------------------


def _p(
    param_id: str,
    group: str,
    tier: str,
    label_zh: str,
    label_en: str,
    math_symbol: str,
    description_zh: str,
    ptype: str,
    default: Any,
    *,
    unit: str = "",
    min_val: float | int | None = None,
    max_val: float | int | None = None,
    step: float | int | None = None,
    options: Sequence[Mapping[str, Any]] | None = None,
    state: str = "EDITABLE",
    blocker_code: str | None = None,
    blocker_reason_zh: str | None = None,
    data_source: str = "1h_ohlcv",
    warmup_hint: str = "0h",
    depends_on: Mapping[str, Any] | None = None,
    consumer: str = "",
    sensitivity_eligible: bool = False,
) -> dict[str, Any]:
    return {
        "id": param_id,
        "group": group,
        "tier": tier,  # basic | advanced
        "label_zh": label_zh,
        "label_en": label_en,
        "math_symbol": math_symbol,
        "description_zh": description_zh,
        "type": ptype,  # enum | number | integer | boolean | multi_enum | weight_map | date | string
        "default": copy.deepcopy(default),
        "unit": unit,
        "min": min_val,
        "max": max_val,
        "step": step,
        "options": [dict(o) for o in options] if options else None,
        "state": state,  # EDITABLE | DERIVED_READONLY | DATA_BLOCKED | GOVERNANCE_LOCKED
        "blocker_code": blocker_code,
        "blocker_reason_zh": blocker_reason_zh,
        "data_source": data_source,
        "warmup_hint": warmup_hint,
        "depends_on": dict(depends_on) if depends_on else None,
        "consumer": consumer,
        "sensitivity_eligible": sensitivity_eligible,
    }


def _shared_backtest_params(consumer_prefix: str) -> list[dict[str, Any]]:
    return [
        _p(
            "window.start_utc", "backtest", "basic",
            "回测起始日期 (UTC)", "Backtest Start (UTC)", "t_0",
            "样本窗口起始日（含），须早于结束日且预留预热期。",
            "date", DEFAULT_START_UTC, unit="UTC",
            data_source="1m/1h_ohlcv", warmup_hint="按所选策略预热",
            consumer=f"{consumer_prefix}:window_start_ms",
        ),
        _p(
            "window.end_utc", "backtest", "basic",
            "回测结束日期 (UTC)", "Backtest End (UTC)", "t_T",
            "样本窗口截止日（不含），硬锁严格小于 2026-12-01 UTC 以保护确认性 Holdout。",
            "date", DEFAULT_END_UTC, unit="UTC",
            data_source="1m/1h_ohlcv", warmup_hint="Holdout < 2026-12-01",
            consumer=f"{consumer_prefix}:window_end_ms",
        ),
        _p(
            "universe.pool", "backtest", "basic",
            "资产池模式", "Universe Pool", "U",
            "L2 探索默认使用固定 20 币快照（显式披露幸存者偏差）；PIT 历史名册因外部缺证阻塞。",
            "enum", "fixed_20",
            options=[
                {"value": "fixed_20", "label_zh": "固定 20 币快照（披露幸存者偏差）", "label_en": "Fixed-20 Snapshot (Survivorship Disclosed)", "blocked": False},
                {"value": "top12_liquid", "label_zh": "前 12 高流动性子集", "label_en": "Top-12 Liquid Subset", "blocked": False},
                {"value": "pit_index20", "label_zh": "时间点 PIT Index20 名册", "label_en": "PIT Index20 Roster", "blocked": True, "blocker_code": "BLOCKED_MISSING_PIT_ROSTER"},
            ],
            data_source="universe_snapshot",
            consumer=f"{consumer_prefix}:universe_symbols",
        ),
        _p(
            "capital.initial_usdt", "backtest", "basic",
            "初始研究资金", "Initial Capital", "E_0",
            "回测账户期初净值（研究用假设资金，与真实账户完全隔离）。",
            "number", 100000.0, unit="USDT", min_val=10000.0, max_val=10000000.0, step=10000.0,
            data_source="simulation",
            consumer=f"{consumer_prefix}:initial_equity",
        ),
        _p(
            "cost.scenario", "cost", "basic",
            "执行成本情景", "Cost Scenario", "c_{cfg}",
            "L2 假设成本三档预设（低/基准/高）或自定义；实际手续费契约仅在 L3 生效。",
            "enum", "BASE",
            options=[
                {"value": "LOW", "label_zh": "低成本 (3.0 + 2.0 bps)", "label_en": "Low (3.0 + 2.0 bps)"},
                {"value": "BASE", "label_zh": "基准假设 (5.0 + 3.5 bps)", "label_en": "Base (5.0 + 3.5 bps)"},
                {"value": "HIGH", "label_zh": "压力高成本 (8.0 + 7.0 bps)", "label_en": "High Stress (8.0 + 7.0 bps)"},
                {"value": "CUSTOM", "label_zh": "自定义费率与滑点", "label_en": "Custom Fee & Slippage"},
            ],
            data_source="l2_cost_contract",
            consumer=f"{consumer_prefix}:cost_model",
        ),
        _p(
            "cost.taker_bps", "cost", "advanced",
            "单边 Taker 手续费", "Taker Fee (bps/side)", "c_{fee}",
            "单边成交显性手续费（bps）；选择 CUSTOM 时生效，预设情景下自动派生。",
            "number", 5.0, unit="bps", min_val=0.0, max_val=50.0, step=0.5,
            depends_on={"cost.scenario": "CUSTOM"},
            data_source="l2_cost_contract",
            consumer=f"{consumer_prefix}:taker_bps",
            sensitivity_eligible=True,
        ),
        _p(
            "cost.slippage_bps", "cost", "advanced",
            "单边假设滑点", "Assumed Slippage (bps/side)", "c_{slip}",
            "单边成交假设滑点冲击（bps）；选择 CUSTOM 时生效。",
            "number", 3.5, unit="bps", min_val=0.0, max_val=100.0, step=0.5,
            depends_on={"cost.scenario": "CUSTOM"},
            data_source="l2_cost_contract",
            consumer=f"{consumer_prefix}:slippage_bps",
            sensitivity_eligible=True,
        ),
        _p(
            "cost.funding_mode", "cost", "advanced",
            "资金费处理方式", "Funding Treatment", "f_{mode}",
            "严格禁止静默补零：优先消费已观测历史资金费事件；缺失时仅在获准 L2 假设合同下使用显式代理利率或阻塞。",
            "enum", "OBSERVED_OR_BLOCK",
            options=[
                {"value": "OBSERVED_OR_BLOCK", "label_zh": "仅观测资金费（缺失即阻塞）", "label_en": "Observed Funding Only (Block on Gap)"},
                {"value": "L2_CONTRACT_PROXY", "label_zh": "观测优先 + 获准 L2 假设代理", "label_en": "Observed + Approved L2 Proxy"},
            ],
            data_source="funding_settlements",
            consumer=f"{consumer_prefix}:funding_mode",
        ),
        _p(
            "governance.holdout_cutoff_utc", "governance", "advanced",
            "确认性 Holdout 隔离截止日", "Confirmatory Holdout Cutoff", "t_{HO}",
            "2026-12-01 UTC 起样本永久封印用于确认性验证，研究工作台硬性禁止访问。",
            "string", HOLDOUT_CUTOFF_UTC, unit="UTC",
            state="GOVERNANCE_LOCKED",
            blocker_code="GOVERNANCE_HOLDOUT_SEALED",
            blocker_reason_zh="确认性 Holdout 隔离窗（>= 2026-12-01 UTC）受治理锁定",
            data_source="governance",
            consumer="cs_mapt_workbench_schema:holdout_guard",
        ),
        _p(
            "governance.live_eligible", "governance", "advanced",
            "实盘/模拟盘执行授权", "Live / Demo Execution Eligible", "\\mathbb{I}_{live}",
            "研究工作台永久锁定为 False，绝不连通层 5 执行、OMS 或下单权限。",
            "boolean", False,
            state="GOVERNANCE_LOCKED",
            blocker_code="GOVERNANCE_RESEARCH_ONLY",
            blocker_reason_zh="研究工作台严格与生产执行隔离（P5_FAIL_CLOSED）",
            data_source="governance",
            consumer="cs_mapt_workbench_schema:live_guard",
        ),
    ]


def _cs_params() -> list[dict[str, Any]]:
    return [
        _p(
            "cs.model_family", "variant", "basic",
            "信号合成模型", "Signal Model Family", "M_{CS}",
            "FIXED_MULTI_SCALE 对应经典多尺度截面动量；CUSTOM_WEIGHTED 使用勾选因子与归一化自定义权重。",
            "enum", "CUSTOM_WEIGHTED",
            options=[
                {"value": "FIXED_MULTI_SCALE", "label_zh": "经典多尺度动量 (5d/20d/60d 均秩)", "label_en": "Fixed Multi-Scale Momentum (5d/20d/60d)"},
                {"value": "CUSTOM_WEIGHTED", "label_zh": "自定义多因子加权合成", "label_en": "Custom Weighted Multi-Factor"},
            ],
            data_source="1h_ohlcv", warmup_hint="60d (1440h)",
            consumer="cs_mapt_cs_runner:combine_custom_factors",
        ),
        _p(
            "cs.portfolio_variant", "variant", "basic",
            "组合构建形态", "Portfolio Variant", "V_{CS}",
            "LS=多空美元中性，LO=纯多头，BN=Beta 中性（需逐日封存），REGIME=状态切换（默认禁用）。",
            "enum", "LS",
            options=[
                {"value": "LS", "label_zh": "多空美元中性 (LS)", "label_en": "Dollar-Neutral Long-Short (LS)"},
                {"value": "LO", "label_zh": "纯多头截面 (LO)", "label_en": "Long-Only (LO)"},
                {"value": "BN", "label_zh": "BTC Beta 中性 (BN)", "label_en": "BTC Beta-Neutral (BN)"},
                {"value": "REGIME", "label_zh": "状态切换 (REGIME · 缺实证阻塞)", "label_en": "Regime Switch (Blocked)", "blocked": True, "blocker_code": "BLOCKED_REGIME_EVIDENCE"},
            ],
            data_source="1h_ohlcv",
            consumer="cs_mapt_cs_runner:build_variant_weights",
        ),
        _p(
            "cs.weighting", "variant", "basic",
            "腿内加权方式", "Intra-Leg Weighting", "w_{leg}",
            "入围标的多头/空头腿内部按等权或倒数波动率加权。",
            "enum", "inv_vol",
            options=[
                {"value": "equal", "label_zh": "等权 (Equal)", "label_en": "Equal Weight"},
                {"value": "inv_vol", "label_zh": "倒数波动率加权 (Inv-Vol)", "label_en": "Inverse Volatility"},
            ],
            data_source="1h_ohlcv",
            consumer="cs_mapt_cs_runner:build_variant_weights",
        ),
        _p(
            "cs.absolute_filter", "variant", "basic",
            "绝对动量过滤", "Absolute Momentum Filter", "\\mathbb{I}_{abs}",
            "仅做多绝对趋势为正且做空绝对趋势为负的入围标的。",
            "boolean", False,
            data_source="1h_ohlcv",
            consumer="cs_mapt_cs_runner:select_symbols",
        ),
        _p(
            "cs.factors.enabled", "factors", "basic",
            "启用因子集合", "Enabled Factors", "\\mathcal{F}_{on}",
            "支持 F1/F2/F3/F5/F6/F7/F8；F4 因缺 PIT 板块分类快照永久数据阻塞。",
            "multi_enum", ["F1", "F6"],
            options=[
                {"value": "F1", "label_zh": "F1 波动率调整多尺度动量（L1 优先候选）", "label_en": "F1 Vol-Adjusted Multi-Scale Momentum", "blocked": False},
                {"value": "F2", "label_zh": "F2 跳期动量（剔除短期反转）", "label_en": "F2 Skip-Period Momentum", "blocked": False},
                {"value": "F3", "label_zh": "F3 短期动量 (14d)", "label_en": "F3 Short-Horizon Momentum", "blocked": False},
                {"value": "F4", "label_zh": "F4 板块中性动量（缺 PIT 板块分类阻塞）", "label_en": "F4 Sector-Neutral Momentum (Blocked)", "blocked": True, "blocker_code": "BLOCKED_MISSING_PIT_CLASSIFICATION"},
                {"value": "F5", "label_zh": "F5 BTC 因果残差动量", "label_en": "F5 Causal BTC Residual Momentum", "blocked": False},
                {"value": "F6", "label_zh": "F6 相对成交量加权动量 (RVOL)", "label_en": "F6 Relative Volume Momentum", "blocked": False},
                {"value": "F7", "label_zh": "F7 分钟 CVD 代理量价动量（参数化新口径 · L1 未验证）", "label_en": "F7 Minute-CVD Proxy Momentum (Parameterized · Unverified in L1)", "blocked": False},
                {"value": "F8", "label_zh": "F8 波动率迁移 / 资金费状态特征", "label_en": "F8 Volatility Shift / Funding State", "blocked": False},
            ],
            data_source="1h_ohlcv+minute_cvd+funding", warmup_hint="60d",
            consumer="cs_mapt_cs_runner:compute_parameterized_factors",
        ),
        _p(
            "cs.factors.weights", "factors", "basic",
            "因子权重配置", "Factor Weights", "w_f",
            "仅在 CUSTOM_WEIGHTED 下生效，自动对已启用因子绝对值求和归一化至 100%。",
            "weight_map",
            {"F1": 0.65, "F2": 0.0, "F3": 0.0, "F5": 0.0, "F6": 0.35, "F7": 0.0, "F8": 0.0},
            min_val=0.0, max_val=1.0, step=0.05,
            depends_on={"cs.model_family": "CUSTOM_WEIGHTED"},
            data_source="derived",
            consumer="cs_mapt_cs_runner:combine_custom_factors",
        ),
        _p(
            "cs.factors.f1_window_days", "factors", "advanced",
            "F1 主回看窗口", "F1 Lookback Window", "L_{F1}",
            "F1 波动率调整动量主窗口长度（天），通过外围参数化计算器真实生效。",
            "integer", 60, unit="d", min_val=20, max_val=120, step=5,
            data_source="1h_ohlcv", warmup_hint="等于 L_F1 天",
            consumer="cs_mapt_cs_runner:compute_parameterized_factors",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.factors.f2_skip_days", "factors", "advanced",
            "F2 跳期天数", "F2 Skip Days", "L_{skip}",
            "F2 剔除最近若干天短期反转噪声的跳期长度。",
            "integer", 7, unit="d", min_val=1, max_val=14, step=1,
            data_source="1h_ohlcv", warmup_hint="30d",
            consumer="cs_mapt_cs_runner:compute_parameterized_factors",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.factors.f3_window_days", "factors", "advanced",
            "F3 短期动量窗口", "F3 Short Window", "L_{F3}",
            "F3 短期动量回看窗口（天）。",
            "integer", 14, unit="d", min_val=5, max_val=30, step=1,
            data_source="1h_ohlcv", warmup_hint="14d",
            consumer="cs_mapt_cs_runner:compute_parameterized_factors",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.factors.f5_beta_window_days", "factors", "advanced",
            "F5 因果 Beta 回归窗口", "F5 Causal Beta Window", "L_{\\beta}",
            "F5 相对 BTC 因果滚回归计算残差动量的窗口（天）。",
            "integer", 30, unit="d", min_val=15, max_val=90, step=5,
            data_source="1h_ohlcv", warmup_hint="等于 L_beta 天",
            consumer="cs_mapt_cs_runner:compute_parameterized_factors",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.factors.f6_rvol_window_days", "factors", "advanced",
            "F6 相对成交量基准窗口", "F6 RVOL Window", "L_{rvol}",
            "F6 相对成交量比率（RVOL）基线均值窗口（天）。",
            "integer", 20, unit="d", min_val=7, max_val=60, step=1,
            data_source="1h_ohlcv", warmup_hint="等于 L_rvol 天",
            consumer="cs_mapt_cs_runner:compute_parameterized_factors",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.factors.f7_cvd_source", "factors", "advanced",
            "F7 CVD 数据口径", "F7 CVD Source", "S_{CVD}",
            "严格区分已恢复的分钟级 CVD（11,314,080 行 taker_buy 聚合，无分钟内顺序）与逐笔 Tick CVD（数据阻塞）。",
            "enum", "MINUTE_CVD_TAKER_PROXY",
            options=[
                {"value": "MINUTE_CVD_TAKER_PROXY", "label_zh": "分钟级 CVD（已恢复 1m taker_buy 聚合）", "label_en": "Minute-Level CVD (1m Taker-Buy Aggregated)", "blocked": False},
                {"value": "TICK_CVD", "label_zh": "逐笔成交 Tick CVD（缺少全历史逐笔流）", "label_en": "Tick-Level CVD (Blocked)", "blocked": True, "blocker_code": "BLOCKED_MISSING_TICK_CVD"},
            ],
            data_source="minute_cvd", warmup_hint="14d",
            consumer="cs_mapt_cs_runner:compute_parameterized_factors",
        ),
        _p(
            "cs.factors.f8_funding_window_hours", "factors", "advanced",
            "F8 波动/资金费迁移窗口", "F8 Vol/Funding Shift Window", "L_{F8}",
            "F8 短期相对长期波动率比与资金费率累积回看窗口（小时）。",
            "integer", 72, unit="h", min_val=24, max_val=168, step=24,
            data_source="1h_ohlcv+funding", warmup_hint="14d",
            consumer="cs_mapt_cs_runner:compute_parameterized_factors",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.factors.winsor_z", "factors", "advanced",
            "截面 z-score 截尾阈值", "Winsorization Z-Cap", "z_{cap}",
            "截面标准化后截尾上下界 [-z_cap, +z_cap]。",
            "number", 3.0, unit="σ", min_val=1.5, max_val=5.0, step=0.25,
            data_source="derived",
            consumer="cs_mapt_cs_runner:standardize_winsor",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.selection.entry_quantile", "selection", "basic",
            "入围分位阈值", "Entry Quantile", "q_{in}",
            "多空入围的头部/尾部截面分位比例，须 <= 滞回保留分位。",
            "number", 0.30, unit="ratio", min_val=0.10, max_val=0.45, step=0.05,
            data_source="derived",
            consumer="cs_mapt_cs_runner:select_symbols",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.selection.retain_quantile", "selection", "basic",
            "滞回保留分位阈值", "Hysteresis Retain Quantile", "q_{keep}",
            "已有持仓维持在仓的排名缓冲分位，降低不必要换手。",
            "number", 0.50, unit="ratio", min_val=0.20, max_val=0.65, step=0.05,
            data_source="derived",
            consumer="cs_mapt_cs_runner:select_symbols",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.selection.min_symbols", "selection", "advanced",
            "最小有效截面标的数量", "Min Valid Symbols", "N_{min}",
            "有效标的不足该阈值时当期空仓观望，避免小样本极端集中。",
            "integer", 10, unit="symbols", min_val=6, max_val=20, step=1,
            data_source="universe_snapshot",
            consumer="cs_mapt_cs_runner:select_symbols",
        ),
        _p(
            "cs.rebalance_hours", "selection", "basic",
            "调仓周期", "Rebalance Interval", "\\Delta t_{reb}",
            "截面再平衡间隔（小时），默认 168h（周频）以匹配高成本约束。",
            "integer", 168, unit="h", min_val=24, max_val=336, step=24,
            data_source="1h_ohlcv",
            consumer="cs_mapt_cs_runner:run_cs_l2_backtest",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.turnover_penalty", "selection", "advanced",
            "换手惩罚系数", "Turnover Penalty", "\\lambda_{to}",
            "目标权重相对当前持仓的平滑阻尼（0=无惩罚，越大换手越低）。",
            "number", 0.0, unit="ratio", min_val=0.0, max_val=0.02, step=0.001,
            data_source="derived",
            consumer="cs_mapt_cs_runner:apply_turnover_damping",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.max_single_weight", "risk", "basic",
            "单币最大绝对权重", "Max Single Symbol Weight", "w_{max}",
            "单标的绝对权重硬上限，防止单币尾部集中。",
            "number", 0.20, unit="ratio", min_val=0.05, max_val=0.50, step=0.05,
            data_source="derived",
            consumer="cs_mapt_cs_runner:build_variant_weights",
            sensitivity_eligible=True,
        ),
        _p(
            "cs.l1_horizons_h", "l1", "advanced",
            "L1 前向统计期限 (小时)", "L1 Forward Horizons (h)", "H_{L1}",
            "仅 L1 因子统计模式使用，计算各期限 IC / RankIC / 衰减与 Q1-Q4 分组收益。",
            "multi_enum", [24, 72, 168],
            options=[
                {"value": 24, "label_zh": "24h (1d)", "label_en": "24h (1d)"},
                {"value": 72, "label_zh": "72h (3d)", "label_en": "72h (3d)"},
                {"value": 168, "label_zh": "168h (7d 主期限)", "label_en": "168h (7d Primary)"},
                {"value": 336, "label_zh": "336h (14d)", "label_en": "336h (14d)"},
            ],
            data_source="1h_ohlcv",
            consumer="cs_mapt_cs_runner:run_cs_l1_study",
        ),
        _p(
            "risk.max_gross_leverage", "risk", "basic",
            "账户最大总杠杆", "Max Gross Leverage", "L_{max}",
            "硬约束 <= 1.0x，与现行研究风控上限对齐。",
            "number", 1.0, unit="x", min_val=0.2, max_val=1.0, step=0.1,
            data_source="risk",
            consumer="cs_mapt_cs_runner:apply_risk_controls",
        ),
        _p(
            "risk.drawdown_soft_pct", "risk", "advanced",
            "回撤软降仓阈值", "Soft Drawdown De-Risk", "DD_{soft}",
            "组合回撤超过此比例时目标敞口减半。",
            "number", 0.08, unit="ratio", min_val=0.03, max_val=0.25, step=0.01,
            data_source="risk",
            consumer="cs_mapt_cs_runner:apply_risk_controls",
        ),
        _p(
            "risk.drawdown_hard_pct", "risk", "advanced",
            "回撤硬熔断阈值", "Hard Drawdown Stop", "DD_{hard}",
            "组合回撤触及此比例时强制平仓降为零敞口进入冷静期。",
            "number", 0.15, unit="ratio", min_val=0.05, max_val=0.35, step=0.01,
            data_source="risk",
            consumer="cs_mapt_cs_runner:apply_risk_controls",
        ),
        *_shared_backtest_params("cs_mapt_cs_runner"),
    ]


def _intra_params() -> list[dict[str, Any]]:
    return [
        _p(
            "intra.model", "variant", "basic",
            "日内策略模型臂", "Intraday Model Arm", "M_{IN}",
            "严格对齐 select_intraday 合法枚举：TSMOM(4h 趋势)、CSMOM(1h 截面)、STRUCTURE(15m 结构择时)。",
            "enum", "STRUCTURE",
            options=[
                {"value": "TSMOM", "label_zh": "INTRA_TSMOM · 4h 时序趋势基线", "label_en": "INTRA_TSMOM (4h Trend Baseline)"},
                {"value": "CSMOM", "label_zh": "INTRA_CSMOM · 1h 截面动量基线", "label_en": "INTRA_CSMOM (1h Cross-Sectional Baseline)"},
                {"value": "STRUCTURE", "label_zh": "STRUCTURE · 15m 修正结构择时", "label_en": "STRUCTURE (15m Corrected Structure Timing)"},
            ],
            data_source="1m_ohlcv", warmup_hint="30h (120×15m)",
            consumer="cs_mapt_intra_runner:run_intra_backtest",
        ),
        _p(
            "intra.publication_delay_ms", "clock", "advanced",
            "因果发布延迟", "Publication Delay", "\\delta_{pub}",
            "K 线闭合后至决策可见的因果发布延迟（毫秒），严格小于 15m (900,000 ms)。",
            "integer", 0, unit="ms", min_val=0, max_val=600000, step=1000,
            data_source="1m_ohlcv",
            consumer="cs_mapt_intra_runner:select_intraday_parameterized",
        ),
        _p(
            "intra.min_quote_24h", "clock", "advanced",
            "24h 最小成交额过滤", "Min 24h Quote Volume", "Q_{24h}^{min}",
            "低于该 24h 计价成交额的标的在当期被排除，避免流动性陷阱。",
            "number", 10000000.0, unit="USDT", min_val=1000000.0, max_val=500000000.0, step=5000000.0,
            data_source="1m_ohlcv",
            consumer="cs_mapt_intra_runner:select_intraday_parameterized",
        ),
        _p(
            "intra.trend_4h_bars", "clock", "basic",
            "4h 趋势回看根数", "4h Trend Lookback Bars", "L_{4h}",
            "4h 主趋势归一化动量计算的连续闭合柱数（默认 6 根 = 24h）。",
            "integer", 6, unit="bars", min_val=3, max_val=24, step=1,
            data_source="4h_ohlcv", warmup_hint="L_4h * 4h",
            consumer="cs_mapt_intra_runner:select_intraday_parameterized",
            sensitivity_eligible=True,
        ),
        _p(
            "intra.holding_horizon_hours", "holding", "basic",
            "最大持仓期限", "Max Holding Horizon", "T_{hold}",
            "日内仓位最长持有时间（小时），超期触发时间离场。",
            "integer", 24, unit="h", min_val=4, max_val=72, step=4,
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_intra_backtest",
            sensitivity_eligible=True,
        ),
        _p(
            "intra.baseline_exit_rule", "holding", "advanced",
            "基线离场规则", "Baseline Exit Rule", "R_{exit}",
            "TSMOM / CSMOM 基线臂的退出策略。",
            "enum", "RANK_BUFFER",
            options=[
                {"value": "RANK_BUFFER", "label_zh": "滞回排位缓冲退出", "label_en": "Rank Buffer Hysteresis"},
                {"value": "TIME_ONLY", "label_zh": "仅固定时间到期退出", "label_en": "Time-Only Expiry"},
                {"value": "OPPOSITE_SIGNAL", "label_zh": "反向信号触发退出", "label_en": "Opposite Signal Exit"},
            ],
            depends_on={"intra.model": ["TSMOM", "CSMOM"]},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_intra_backtest",
        ),
        _p(
            "intra.vp.source_mode", "volume_profile", "basic",
            "Volume Profile 数据源", "Volume Profile Source", "S_{VP}",
            "明确区分 1m 典型价近似分布 (APPROX_VP) 与真实逐笔桶分布 (TRADE_VP，当前因缺少逐 15m TradeBucket 阻塞)。",
            "enum", "APPROX_VP",
            options=[
                {"value": "APPROX_VP", "label_zh": "APPROX_VP · 1m 典型价近似分布（探索基线）", "label_en": "APPROX_VP (1m Typical-Price Proxy)", "blocked": False},
                {"value": "TRADE_VP", "label_zh": "TRADE_VP · 逐笔成交桶分布（缺少 TradeBucket 阻塞）", "label_en": "TRADE_VP (Blocked: Missing TradeBucket)", "blocked": True, "blocker_code": "BLOCKED_MISSING_TRADE_BUCKETS"},
            ],
            data_source="1m_ohlcv", warmup_hint="24h 前日封存",
            consumer="cs_mapt_intra_runner:build_volume_profiles",
        ),
        _p(
            "intra.vp.measure", "volume_profile", "advanced",
            "VP 成交量计量单位", "VP Volume Measure", "m_{VP}",
            "使用计价成交额 (quote) 或基础币数量 (base) 构建价值区 VAH/VAL/POC。",
            "enum", "quote",
            options=[
                {"value": "quote", "label_zh": "计价成交额 (USDT)", "label_en": "Quote Volume (USDT)"},
                {"value": "base", "label_zh": "基础币成交量 (Base)", "label_en": "Base Volume"},
            ],
            data_source="1m_ohlcv",
            consumer="cs_mapt_intra_runner:build_volume_profiles",
        ),
        _p(
            "intra.vp.value_area_pct", "volume_profile", "advanced",
            "价值区覆盖比例 (VA%)", "Value Area Coverage", "\\alpha_{VA}",
            "从 POC 向两侧扩展覆盖总成交量的目标比例（默认 70%）。",
            "number", 0.70, unit="ratio", min_val=0.50, max_val=0.90, step=0.05,
            data_source="1m_ohlcv",
            consumer="cs_mapt_intra_runner:build_volume_profiles",
            sensitivity_eligible=True,
        ),
        _p(
            "intra.vp.rolling", "volume_profile", "advanced",
            "滚动 24h 价值区模式", "Rolling 24h Profile", "\\mathbb{I}_{roll}",
            "关闭时使用严格 UTC 前一日封存价值区；开启时使用滚动过去 24h 闭合窗口。",
            "boolean", False,
            data_source="1m_ohlcv",
            consumer="cs_mapt_intra_runner:build_volume_profiles",
        ),
        _p(
            "intra.structure.exit_mode", "structure", "basic",
            "结构止盈止损模式", "Structure Exit Mode", "E_{struct}",
            "FIXED_2R=修正 Gianluca 固定盈亏比；STRUCTURE=冻结结构极值目标；ATR_TRAIL=ATR 跟踪止损对照。",
            "enum", "FIXED_2R",
            options=[
                {"value": "FIXED_2R", "label_zh": "固定盈亏比 (FIXED_2R)", "label_en": "Fixed R-Multiple (FIXED_2R)"},
                {"value": "STRUCTURE", "label_zh": "冻结结构极值目标 (STRUCTURE)", "label_en": "Frozen Structure Target (STRUCTURE)"},
                {"value": "ATR_TRAIL", "label_zh": "ATR 因果跟踪止损 (ATR_TRAIL)", "label_en": "Causal ATR Trail (ATR_TRAIL)"},
            ],
            depends_on={"intra.model": "STRUCTURE"},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_structure_loop",
        ),
        _p(
            "intra.structure.rr_multiple", "structure", "basic",
            "固定止盈盈亏比 (R)", "Fixed Target R-Multiple", "R_{tp}",
            "FIXED_2R 模式下的目标盈亏比倍数（默认 2.0R）。",
            "number", 2.0, unit="R", min_val=1.0, max_val=4.0, step=0.25,
            depends_on={"intra.structure.exit_mode": "FIXED_2R"},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_structure_loop",
            sensitivity_eligible=True,
        ),
        _p(
            "intra.structure.stop_atr_floor", "structure", "advanced",
            "止损最小 ATR 缓冲", "Min Stop ATR Buffer", "k_{stop}",
            "止损距入场价至少保留 k_stop * ATR14，防止窄幅噪点扫损。",
            "number", 0.50, unit="ATR", min_val=0.25, max_val=2.0, step=0.25,
            depends_on={"intra.model": "STRUCTURE"},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_structure_loop",
            sensitivity_eligible=True,
        ),
        _p(
            "intra.structure.trail_multiple", "structure", "advanced",
            "ATR 跟踪止损倍数", "ATR Trail Multiple", "k_{trail}",
            "仅 ATR_TRAIL 模式下生效的因果跟踪止损倍数。",
            "number", 2.0, unit="ATR", min_val=1.0, max_val=4.0, step=0.25,
            depends_on={"intra.structure.exit_mode": "ATR_TRAIL"},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_structure_loop",
            sensitivity_eligible=True,
        ),
        _p(
            "intra.structure.breakout_atr_buffer", "structure", "advanced",
            "结构突破 ATR 确认缓冲", "Breakout ATR Buffer", "b_{brk}",
            "价格突破 VAH/VAL 所需的额外 ATR 比例缓冲（默认 0.0）。",
            "number", 0.0, unit="ATR", min_val=0.0, max_val=1.0, step=0.05,
            depends_on={"intra.model": "STRUCTURE"},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_structure_loop",
            sensitivity_eligible=True,
        ),
        _p(
            "intra.structure.pullback_retracement_max", "structure", "advanced",
            "最大允许回撤深度", "Max Pullback Retracement", "\\rho_{pb}",
            "突破后回调允许回撤推动段幅度的最大比例，超过即作废结构。",
            "number", 0.80, unit="ratio", min_val=0.30, max_val=0.95, step=0.05,
            depends_on={"intra.model": "STRUCTURE"},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_structure_loop",
            sensitivity_eligible=True,
        ),
        _p(
            "intra.structure.require_contraction", "structure", "advanced",
            "要求回调缩量确认", "Require Volume Contraction", "\\mathbb{I}_{vol}",
            "勾选后仅在回调段成交量显著低于推动段时放行入场。",
            "boolean", False,
            depends_on={"intra.model": "STRUCTURE"},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_structure_loop",
        ),
        _p(
            "intra.structure.allow_reentry", "structure", "advanced",
            "允许首单止盈后再入场", "Allow Post-Win Re-entry", "\\mathbb{I}_{re}",
            "同一推动结构在首单实际盈利平仓且未触及冻结极值时允许一次再入场。",
            "boolean", False,
            depends_on={"intra.model": "STRUCTURE"},
            data_source="15m_ohlcv",
            consumer="cs_mapt_intra_runner:run_structure_loop",
        ),
        _p(
            "intra.virtual.enable_serial_loss_filter", "virtual", "advanced",
            "启用虚拟单连败过滤（默认关闭）", "Enable Serial-Loss Filter", "\\mathbb{I}_{slf}",
            "通过 VirtualTracker 因果追踪同标的已结算虚拟单，连续 k 笔亏损后跳过后续入场。",
            "boolean", False,
            data_source="virtual_tracker",
            consumer="cs_mapt_intra_runner:run_structure_loop",
        ),
        _p(
            "intra.virtual.serial_loss_k", "virtual", "advanced",
            "连败过滤触发阈值 (k)", "Serial Loss Streak k", "k_{loss}",
            "连续净亏笔数达到 k 时触发跳过。",
            "integer", 1, unit="trades", min_val=1, max_val=5, step=1,
            depends_on={"intra.virtual.enable_serial_loss_filter": True},
            data_source="virtual_tracker",
            consumer="cs_mapt_intra_runner:run_structure_loop",
        ),
        _p(
            "intra.virtual.cooldown_hours", "virtual", "advanced",
            "连败冷却时长", "Serial-Loss Cooldown", "T_{cool}",
            "触发连败跳过后同标的冷却时长（小时）。",
            "integer", 4, unit="h", min_val=0, max_val=48, step=2,
            depends_on={"intra.virtual.enable_serial_loss_filter": True},
            data_source="virtual_tracker",
            consumer="cs_mapt_intra_runner:run_structure_loop",
        ),
        _p(
            "risk.max_intra", "risk", "basic",
            "日内最大并发持仓数", "Max Concurrent Intraday Positions", "K_{intra}",
            "研究合同硬约束 1..3，防止日内暴露失控。",
            "integer", 3, unit="positions", min_val=1, max_val=3, step=1,
            data_source="risk",
            consumer="cs_mapt_intra_runner:run_intra_backtest",
        ),
        _p(
            "risk.per_trade_risk_pct", "risk", "basic",
            "单笔风险预算", "Per-Trade Risk Budget", "r_{trade}",
            "每笔入场按止损距离折算的最大账户净值风险比例。",
            "number", 0.005, unit="ratio", min_val=0.001, max_val=0.02, step=0.001,
            data_source="risk",
            consumer="cs_mapt_intra_runner:run_intra_backtest",
            sensitivity_eligible=True,
        ),
        _p(
            "risk.daily_loss_limit_pct", "risk", "advanced",
            "日内单日亏损停机线", "Daily Loss Stop", "DD_{day}",
            "当日已实现+浮动亏损达到此比例停止当日新开仓。",
            "number", 0.03, unit="ratio", min_val=0.01, max_val=0.10, step=0.005,
            data_source="risk",
            consumer="cs_mapt_intra_runner:run_intra_backtest",
        ),
        _p(
            "risk.intraday_drawdown_pct", "risk", "advanced",
            "日内总回撤熔断线", "Intraday Total DD Stop", "DD_{intra}",
            "日内策略账户峰值回撤触及该比例时强制减仓清仓。",
            "number", 0.06, unit="ratio", min_val=0.02, max_val=0.15, step=0.01,
            data_source="risk",
            consumer="cs_mapt_intra_runner:run_intra_backtest",
        ),
        *_shared_backtest_params("cs_mapt_intra_runner"),
    ]


def _evt_params() -> list[dict[str, Any]]:
    return [
        _p(
            "evt.tail.alpha", "tail_risk", "basic",
            "尾部置信水平 (α)", "Tail Confidence Level", "\\alpha",
            "VaR_α 与 ES_α 分位数水平（支持 0.975 与 0.99）。",
            "enum", 0.99,
            options=[
                {"value": 0.975, "label_zh": "97.5% (α = 0.975)", "label_en": "97.5% (α = 0.975)"},
                {"value": 0.99, "label_zh": "99.0% (α = 0.99)", "label_en": "99.0% (α = 0.99)"},
            ],
            data_source="1h_ohlcv", warmup_hint=">= 3000h",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
        ),
        _p(
            "evt.tail.q_u", "tail_risk", "basic",
            "POT 超阈值分位 (q_u)", "POT Threshold Quantile", "q_u",
            "广义帕累托分布（GPD）左/右尾超额拟合阈值分位数。",
            "number", 0.92, unit="ratio", min_val=0.85, max_val=0.96, step=0.01,
            data_source="1h_ohlcv", warmup_hint=">= 3000h",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
            sensitivity_eligible=True,
        ),
        _p(
            "evt.tail.decay", "tail_risk", "basic",
            "EWMA 波动率衰减系数 (λ)", "EWMA Volatility Decay", "\\lambda_{EWMA}",
            "因果 EWMA 方差滤波器衰减因子（RiskMetrics 风格默认 0.94）。",
            "number", 0.94, unit="ratio", min_val=0.85, max_val=0.99, step=0.01,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
            sensitivity_eligible=True,
        ),
        _p(
            "evt.tail.window", "tail_risk", "basic",
            "1h GPD 拟合滚动窗口", "1h GPD Rolling Window", "W_{GPD}",
            "最小 3000 根 1h 柱以保证 >=80 超额样本；日线 500d 样本不足永久阻断。",
            "integer", 3000, unit="h", min_val=3000, max_val=8760, step=240,
            data_source="1h_ohlcv", warmup_hint=">= 3000h (125d)",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
            sensitivity_eligible=True,
        ),
        _p(
            "evt.tail.init_window", "tail_risk", "advanced",
            "EWMA 初始方差窗口", "EWMA Init Window", "W_{init}",
            "前 W_init 根样本初始化条件波动率。",
            "integer", 20, unit="h", min_val=10, max_val=60, step=5,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
        ),
        _p(
            "evt.tail.min_exceedances", "tail_risk", "advanced",
            "GPD 最小超额点数", "Min GPD Exceedances", "N_{exc}",
            "低于该超额样本数时拒绝拟合返回 INSUFFICIENT_TAIL_SAMPLES。",
            "integer", 80, unit="obs", min_val=80, max_val=300, step=10,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
        ),
        _p(
            "evt.tail.refit_interval", "tail_risk", "advanced",
            "GPD 重拟合间隔", "GPD Refit Interval", "\\Delta t_{fit}",
            "每隔若干小时重估 GPD 形状与尺度参数 (ξ, β)。",
            "integer", 24, unit="h", min_val=12, max_val=168, step=12,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
        ),
        _p(
            "evt.tail.shock_z", "tail_risk", "advanced",
            "波动冲击拒单阈值 (|z|)", "Volatility Shock Z-Cap", "z_{shock}",
            "标准化残差超过此阈值触发 HIGH_RISK_REJECT:VOLATILITY_SHOCK。",
            "number", 12.0, unit="σ", min_val=6.0, max_val=20.0, step=1.0,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
        ),
        _p(
            "evt.tail.screen_xi", "tail_risk", "advanced",
            "启用 ξ 极值厚尾硬筛", "Enable Shape ξ Screen", "\\mathbb{I}_{\\xi}",
            "开启后当拟合 ξ >= 0.45（二阶矩发散风险）触发高风险拒绝。",
            "boolean", False,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:TailRiskConfig",
        ),
        _p(
            "evt.tail.enable_evt_sizing", "tail_risk", "basic",
            "启用 EVT 单币名义限仓", "Enable EVT Notional Cap", "\\mathbb{I}_{EVT}",
            "L2 融合模式下按单币 ES 预算与杠杆上限动态裁切仓位（消融实验默认关闭）。",
            "boolean", False,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:run_dual_alpha_fusion",
        ),
        _p(
            "evt.tail.single_symbol_es_budget", "tail_risk", "basic",
            "单币 ES 风险预算上限", "Single-Symbol ES Budget", "b_{ES}",
            "硬约束 <= 1.0% (0.01)，严格对齐 tail_risk.evt_notional_cap。",
            "number", 0.01, unit="ratio", min_val=0.002, max_val=0.01, step=0.001,
            data_source="risk",
            consumer="cs_mapt_evt_runner:evt_notional_cap",
            sensitivity_eligible=True,
        ),
        _p(
            "evt.tail.max_leverage_cap", "tail_risk", "basic",
            "EVT 单币最大杠杆封顶", "EVT Max Leverage Cap", "L_{EVT}",
            "硬约束 <= 1.0x，严格对齐 tail_risk.evt_notional_cap。",
            "number", 1.0, unit="x", min_val=0.2, max_val=1.0, step=0.1,
            data_source="risk",
            consumer="cs_mapt_evt_runner:evt_notional_cap",
        ),
        _p(
            "evt.scenarios.horizons_h", "scenarios", "basic",
            "联合情景评估期限 (h)", "Scenario Horizons (h)", "H_{scen}",
            "默认仅启用实证正向的 4h 与 12h；>=24h 空头递归 FHS 存在尾部退化需显式解锁受控消融。",
            "multi_enum", [4, 12],
            options=[
                {"value": 4, "label_zh": "4h (R03_FHS 实证正向)", "label_en": "4h (Empirical Positive)"},
                {"value": 12, "label_zh": "12h (R03_FHS 实证正向)", "label_en": "12h (Empirical Positive)"},
                {"value": 24, "label_zh": "24h (空头递归退化 · 需解锁消融)", "label_en": "24h (Short Recursive Degradation)"},
                {"value": 72, "label_zh": "72h (稀疏样本 · 需解锁消融)", "label_en": "72h (Sparse Sample)"},
            ],
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:run_evt_calibration",
        ),
        _p(
            "evt.scenarios.allow_long_horizon_fhs", "scenarios", "advanced",
            "受控消融：解锁 >=24h 递归 FHS", "Allow >=24h Recursive FHS (Ablation)", "\\mathbb{I}_{FHS24}",
            "遵循 EV-20261221-01 实证默认关闭；仅受控消融对照时显式开启。",
            "boolean", False,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:run_evt_calibration",
        ),
        _p(
            "evt.bocpd.hazard_lambda", "bocpd", "advanced",
            "BOCPD 平均段长先验 (λ_H)", "BOCPD Hazard Lambda", "\\lambda_H",
            "常数失效率 h = 1 / λ_H，统一对齐 market_context 与 CausalBOCPD（默认 100）。",
            "integer", 100, unit="bars", min_val=20, max_val=300, step=10,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:CausalBOCPD",
            sensitivity_eligible=True,
        ),
        _p(
            "evt.bocpd.alpha0", "bocpd", "advanced",
            "BOCPD NIG 先验 α_0", "BOCPD Prior Alpha0", "\\alpha_0",
            "Normal-Inverse-Gamma 形状先验（默认 2.0，对齐 market_context）。",
            "number", 2.0, unit="", min_val=1.0, max_val=5.0, step=0.5,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:CausalBOCPD",
        ),
        _p(
            "evt.bocpd.max_run_length", "bocpd", "advanced",
            "BOCPD 最大截断段长", "BOCPD Max Run Length", "r_{max}",
            "在线滤波后验最大保留运行长度（默认 240）。",
            "integer", 240, unit="bars", min_val=60, max_val=480, step=20,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:CausalBOCPD",
        ),
        _p(
            "evt.bocpd.changepoint_k", "bocpd", "advanced",
            "变点聚集检验窗口 k", "Changepoint Window k", "k_{cp}",
            "计算 P(r_t <= k) 的近端变点概率窗口（默认 3）。",
            "integer", 3, unit="bars", min_val=1, max_val=10, step=1,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:CausalBOCPD",
        ),
        _p(
            "evt.prob.enable_probability_gate", "probability", "advanced",
            "启用概率净期望门禁（默认禁用）", "Enable Probability Gate", "\\mathbb{I}_{prob}",
            "无独立 OOS 校准证据时严格阻塞（绝不将 FITTED/UNCALIBRATED 伪装为已校准）。",
            "boolean", False,
            data_source="oos_calibration",
            consumer="cs_mapt_evt_runner:evaluate_probability_overlay",
        ),
        _p(
            "evt.prob.model", "probability", "advanced",
            "概率预测器基线", "Probability Model Family", "M_{prob}",
            "与 net_expectancy.fit_forecaster 一致：empirical / ridge / logistic。",
            "enum", "ridge",
            options=[
                {"value": "empirical", "label_zh": "经验条件基线 (empirical)", "label_en": "Empirical Conditional"},
                {"value": "ridge", "label_zh": "岭回归期望 (ridge)", "label_en": "Ridge Expectancy"},
                {"value": "logistic", "label_zh": "逻辑回归胜率混合 (logistic)", "label_en": "Logistic Win-Mix"},
            ],
            depends_on={"evt.prob.enable_probability_gate": True},
            data_source="oos_calibration",
            consumer="cs_mapt_evt_runner:evaluate_probability_overlay",
        ),
        _p(
            "evt.prob.robust_kappa", "probability", "advanced",
            "稳健期望惩罚系数 (κ)", "Robust Uncertainty Kappa", "\\kappa",
            "E_robust = E[r_net] - κ * SE(r_net) > 0 准入惩罚倍数。",
            "number", 1.0, unit="σ", min_val=0.0, max_val=3.0, step=0.25,
            depends_on={"evt.prob.enable_probability_gate": True},
            data_source="oos_calibration",
            consumer="cs_mapt_evt_runner:evaluate_probability_overlay",
        ),
        _p(
            "evt.fusion.enable_dual_alpha_fusion", "fusion", "basic",
            "启用双 Alpha 同步共享账户融合", "Enable Dual-Alpha Fusion", "\\mathbb{I}_{dual}",
            "在同步时间轴与同一共享账户下运行固定 CS + INTRA 子规格并执行 DualAlphaCoordinator 净额对账。",
            "boolean", True,
            data_source="1m_ohlcv+1h_ohlcv",
            consumer="cs_mapt_evt_runner:run_dual_alpha_fusion",
        ),
        _p(
            "evt.fusion.cs_risk_share", "fusion", "basic",
            "CS 袖套风险预算占比", "CS Sleeve Risk Share", "\\omega_{CS}",
            "共享账户中分配给 CS 袖套的资金/风险比例（INTRA 自动派生为 1 - ω_CS）。",
            "number", 0.60, unit="ratio", min_val=0.20, max_val=0.80, step=0.05,
            depends_on={"evt.fusion.enable_dual_alpha_fusion": True},
            data_source="risk",
            consumer="cs_mapt_evt_runner:run_dual_alpha_fusion",
            sensitivity_eligible=True,
        ),
        _p(
            "evt.fusion.cs_preset_id", "fusion", "basic",
            "固定 CS 子策略规格", "Fixed CS Sleeve Spec", "S_{CS}",
            "双 Alpha 融合必须绑定固定 CS 子规格，不得仅加权两条独立收益曲线。",
            "enum", "cs_f1_f6_l2_baseline",
            options=[
                {"value": "cs_f1_f6_l2_baseline", "label_zh": "F1+F6 组合探索基线 (LS · 168h)", "label_en": "F1+F6 LS 168h Baseline"},
                {"value": "cs_multiscale_ls", "label_zh": "经典多尺度动量 (LS · 168h)", "label_en": "Fixed Multi-Scale LS 168h"},
                {"value": "cs_f1_only_lo", "label_zh": "F1 单因子纯多头 (LO · 168h)", "label_en": "F1 Single-Factor LO 168h"},
            ],
            depends_on={"evt.fusion.enable_dual_alpha_fusion": True},
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:run_dual_alpha_fusion",
        ),
        _p(
            "evt.fusion.intra_preset_id", "fusion", "basic",
            "固定 INTRA 子策略规格", "Fixed INTRA Sleeve Spec", "S_{IN}",
            "双 Alpha 融合必须绑定固定 INTRA 子规格，在共享账户中实时净额撮合。",
            "enum", "intra_structure_2r",
            options=[
                {"value": "intra_structure_2r", "label_zh": "15m 修正结构择时 (FIXED_2R + APPROX_VP)", "label_en": "15m Structure FIXED_2R + APPROX_VP"},
                {"value": "intra_tsmom_baseline", "label_zh": "4h 时序趋势基线 (INTRA_TSMOM)", "label_en": "4h Trend Baseline (TSMOM)"},
                {"value": "intra_csmom_baseline", "label_zh": "1h 截面动量基线 (INTRA_CSMOM)", "label_en": "1h Cross-Sectional Baseline (CSMOM)"},
            ],
            depends_on={"evt.fusion.enable_dual_alpha_fusion": True},
            data_source="1m_ohlcv",
            consumer="cs_mapt_evt_runner:run_dual_alpha_fusion",
        ),
        _p(
            "evt.fusion.enable_regime_switch", "fusion", "advanced",
            "受控消融：市场状态自适应降仓（默认禁用）", "Regime Adaptive De-Risk (Default Off)", "\\mathbb{I}_{reg}",
            "默认关闭；开启时基于因果 BOCPD 高变点概率执行受控消融降敞口（非实盘认证）。",
            "boolean", False,
            data_source="1h_ohlcv",
            consumer="cs_mapt_evt_runner:run_dual_alpha_fusion",
        ),
        _p(
            "evt.fusion.enable_kelly", "fusion", "advanced",
            "分形 Kelly 仓位缩放（数据阻塞）", "Fractional Kelly Sizing (Blocked)", "\\mathbb{I}_{Kelly}",
            "缺少独立 OOS 校准胜率/盈亏分布曲线，当前永久阻塞。",
            "boolean", False,
            state="DATA_BLOCKED",
            blocker_code="BLOCKED_KELLY_UNCALIBRATED",
            blocker_reason_zh="缺少独立样本外概率校准曲线，Kelly 仓位放大维持硬阻塞",
            data_source="oos_calibration",
            consumer="cs_mapt_suite:evaluate_probability_overlay",
        ),
        _p(
            "risk.split_sleeves", "risk", "advanced",
            "双袖套独立风险预算隔离", "Split Sleeve Risk Budget", "\\mathbb{I}_{split}",
            "双 Alpha 融合必须启用双账本独立风险核算，治理强制锁定为 True。",
            "boolean", True,
            state="GOVERNANCE_LOCKED",
            blocker_code="GOVERNANCE_DUAL_LEDGER_REQUIRED",
            blocker_reason_zh="DualAlphaCoordinator 强制要求双袖套独立预算与步数守恒",
            data_source="risk",
            consumer="cs_mapt_suite:DualAlphaCoordinator",
        ),
        _p(
            "risk.portfolio_es_budget", "risk", "basic",
            "组合共同 ES 风险预算", "Joint Portfolio ES Budget", "B_{ES}",
            "共享账户联合预期亏损上限（默认 3%）。",
            "number", 0.03, unit="ratio", min_val=0.01, max_val=0.05, step=0.005,
            data_source="risk",
            consumer="cs_mapt_evt_runner:run_dual_alpha_fusion",
            sensitivity_eligible=True,
        ),
        _p(
            "risk.max_total_positions", "risk", "basic",
            "共享账户最大总持仓数", "Max Joint Positions", "K_{all}",
            "CS 与 INTRA 合并后的最大并发活跃持仓标的数。",
            "integer", 8, unit="positions", min_val=2, max_val=12, step=1,
            data_source="risk",
            consumer="cs_mapt_evt_runner:run_dual_alpha_fusion",
        ),
        *_shared_backtest_params("cs_mapt_evt_runner"),
    ]


# ---------------------------------------------------------------------------
# Strategy catalog metadata (formulas, empirical verdicts, presets, cross rules)
# ---------------------------------------------------------------------------

def _build_strategy_schemas() -> dict[str, dict[str, Any]]:
    return {
        "CS-MAPT-CS": {
            "strategy_id": "CS-MAPT-CS",
            "kind": "cs_mapt_cs",
            "algorithm_version": "cs_mapt_cs_runner/v1",
            "archived_l1_algorithm_version": "multiscale_hourly/4",
            "name_zh": "截面多因子动量策略",
            "name_en": "Cross-Sectional Multi-Factor Momentum",
            "subtitle_zh": "基于 1h 闭合序列与分钟级 CVD 的多尺度动量截面排序、滞回选币与风险约束研究工作台",
            "subtitle_en": "Causal 1h cross-sectional factor ranking, hysteresis selection, and L1/L2/L3 research workbench",
            "supported_modes": ["L1", "L2", "L3"],
            "default_mode": "L2",
            "empirical_verdict": {
                "experiment_id": "CS-MAPT-L1-20261221-01",
                "record_id": "L1-20261221-01",
                "status": "EXECUTED_NO_BY_FDR_SUPPORT",
                "trials_consumed": 8,
                "summary_zh": "全样本 328 决策日 168h 主期限下 0/8 因子通过 BY-FDR ≤ 0.10（F1/F7 调整 p=0.5270）；F1 具最强名义单调性（Q1–Q4 +1.000，IC=+0.0650，RankIC=+0.0453）但折间不稳；F1 与 F7 高度共线（Spearman=+0.869，VIF=11.38/13.14）；F4 缺 PIT 板块维持数据阻塞。",
                "retained_candidates": ["F1 (优先候选)", "F7 (冗余对照·勿叠加)", "F6 (低相关辅助特征)", "F8 (风险状态候选)"],
                "evidence_ref": "docs/ROADMAP.md & config/research/cs_mapt_l1_first_batch.json",
            },
            "formulas": [
                {
                    "id": "cs_f1",
                    "title_zh": "F1 波动率调整多尺度动量",
                    "latex": "F_{1,i,t} = \\frac{\\ln(P_{i,t}/P_{i,t-L_{F1}})}{\\hat{\\sigma}_{i,t}\\sqrt{L_{F1}}}",
                    "linked_params": ["cs.factors.f1_window_days", "cs.factors.winsor_z"],
                    "note_zh": "按已闭合小时收益计算，L1 实证呈现最强名义单调性（+1.000），但 OOS 折间不稳。",
                },
                {
                    "id": "cs_composite",
                    "title_zh": "截尾标准化与归一化多因子合成",
                    "latex": "S_{i,t} = \\sum_{f \\in \\mathcal{F}_{on}} \\tilde{w}_f \\cdot \\operatorname{clip}\\!\\left(\\frac{F_{f,i,t}-\\mu_{f,t}}{\\sigma_{f,t}},\\,-z_{cap},\\,z_{cap}\\right),\\quad \\tilde{w}_f = \\frac{|w_f|}{\\sum_k |w_k|}",
                    "linked_params": ["cs.factors.enabled", "cs.factors.weights", "cs.factors.winsor_z"],
                    "note_zh": "仅对勾选且无阻塞的因子归一化；F4（缺 PIT 板块）不可进入合成。",
                },
                {
                    "id": "cs_weights",
                    "title_zh": "滞回选币、倒数波动率加权与换手惩罚",
                    "latex": "w_{i,t} = (1 - \\alpha_{to})\\,w_{i,t}^{raw} + \\alpha_{to}\\,w_{i,t-1},\\quad |w_{i,t}| \\le w_{max},\\quad \\sum_i |w_{i,t}| \\le L_{max}",
                    "linked_params": ["cs.selection.entry_quantile", "cs.selection.retain_quantile", "cs.turnover_penalty", "cs.max_single_weight", "risk.max_gross_leverage"],
                    "note_zh": "入围分位 q_in 须 <= 滞回保留分位 q_keep；倒数波动率腿内归一。",
                },
            ],
            "presets": [
                {
                    "preset_id": "cs_f1_f6_l2_baseline",
                    "name_zh": "F1+F6 低相关组合基线 (L2 · LS · 168h)",
                    "name_en": "F1+F6 Low-Correlation LS Baseline (L2)",
                    "mode": "L2",
                    "values": {
                        "cs.model_family": "CUSTOM_WEIGHTED",
                        "cs.portfolio_variant": "LS",
                        "cs.weighting": "inv_vol",
                        "cs.factors.enabled": ["F1", "F6"],
                        "cs.factors.weights": {"F1": 0.65, "F2": 0.0, "F3": 0.0, "F5": 0.0, "F6": 0.35, "F7": 0.0, "F8": 0.0},
                        "cs.selection.entry_quantile": 0.30,
                        "cs.selection.retain_quantile": 0.50,
                        "cs.rebalance_hours": 168,
                        "cost.scenario": "BASE",
                    },
                },
                {
                    "preset_id": "cs_multiscale_ls",
                    "name_zh": "经典多尺度均秩动量 (L2 · LS · 168h)",
                    "name_en": "Fixed Multi-Scale LS Baseline (L2)",
                    "mode": "L2",
                    "values": {
                        "cs.model_family": "FIXED_MULTI_SCALE",
                        "cs.portfolio_variant": "LS",
                        "cs.weighting": "equal",
                        "cs.selection.entry_quantile": 0.30,
                        "cs.selection.retain_quantile": 0.50,
                        "cs.rebalance_hours": 168,
                        "cost.scenario": "BASE",
                    },
                },
                {
                    "preset_id": "cs_f1_only_lo",
                    "name_zh": "F1 单因子纯多头对照 (L2 · LO)",
                    "name_en": "F1 Single-Factor Long-Only Control",
                    "mode": "L2",
                    "values": {
                        "cs.model_family": "CUSTOM_WEIGHTED",
                        "cs.portfolio_variant": "LO",
                        "cs.weighting": "inv_vol",
                        "cs.factors.enabled": ["F1"],
                        "cs.factors.weights": {"F1": 1.0, "F2": 0.0, "F3": 0.0, "F5": 0.0, "F6": 0.0, "F7": 0.0, "F8": 0.0},
                        "cs.rebalance_hours": 168,
                    },
                },
                {
                    "preset_id": "cs_l1_factor_stats",
                    "name_zh": "L1 七因子统计检验批次 (仅统计 · 非收益)",
                    "name_en": "L1 Seven-Factor Statistics Batch",
                    "mode": "L1",
                    "values": {
                        "cs.factors.enabled": ["F1", "F2", "F3", "F5", "F6", "F7", "F8"],
                        "cs.l1_horizons_h": [24, 72, 168],
                    },
                },
            ],
            "parameters": _cs_params(),
            "cross_rules": [
                {"rule_id": "CS_R01", "severity": "ERROR", "message_zh": "入围分位 (q_in) 不得大于滞回保留分位 (q_keep)，且多空/Beta 中性模式下 2 * ceil(q_keep * N) 不得超过资产池容量 N"},
                {"rule_id": "CS_R02", "severity": "ERROR", "message_zh": "回撤软降仓阈值须严格小于硬熔断阈值"},
                {"rule_id": "CS_R03", "severity": "GOVERNANCE_BLOCK", "message_zh": "回测结束日不得触及 2026-12-01 UTC 起的确认性 Holdout 窗"},
                {"rule_id": "CS_R04", "severity": "WARNING", "message_zh": "当前参数化 F7 为分钟 CVD 代理（尚未完成 L1 独立验证）；历史 L1 中与 F1 高共线（Spearman=+0.869）的是原版 multiscale_hourly/4 路径效率比 F7，切勿混用口径"},
                {"rule_id": "CS_R05", "severity": "DATA_BLOCK", "message_zh": "F4 缺少 PIT 板块分类快照（BLOCKED_MISSING_PIT_CLASSIFICATION）"},
                {"rule_id": "CS_R06", "severity": "DATA_BLOCK", "message_zh": "TICK_CVD 缺少全历史逐笔流，请使用已恢复的 MINUTE_CVD_TAKER_PROXY"},
            ],
        },
        "CS-MAPT-INTRA": {
            "strategy_id": "CS-MAPT-INTRA",
            "kind": "cs_mapt_intra",
            "name_zh": "日内趋势与结构择时策略",
            "name_en": "Intraday Multi-Clock Trend & Structure Timing",
            "subtitle_zh": "4h 趋势 + 1h 截面动量 + 15m Volume Profile 结构状态机与虚拟信号连败对照研究工作台",
            "subtitle_en": "4h trend + 1h momentum + 15m Volume Profile structure state machine & virtual signal tracker",
            "supported_modes": ["L2", "L3"],
            "default_mode": "L2",
            "empirical_verdict": {
                "experiment_id": "CS-MAPT-NEXT-INTRA-01",
                "record_id": None,
                "status": "NOT_EXECUTED_BLOCKED_MISSING_FIXED_L2_CONTRACT",
                "trials_consumed": 0,
                "summary_zh": "前轮严格按 Fail-Closed 未执行（试次 0）。本工作台现已补齐 15m/1h/4h 因果时钟、APPROX_VP、StructureTiming、VirtualTracker 与真实研究账户执行循环；TRADE_VP 与 L3 仍因缺逐笔成交桶及外部契约诚实阻塞。",
                "retained_candidates": ["INTRA_TSMOM (4h基线)", "INTRA_CSMOM (1h基线)", "STRUCTURE FIXED_2R", "STRUCTURE 冻结结构目标"],
                "evidence_ref": "config/research/cs_mapt_next_round_specs.json",
            },
            "formulas": [
                {
                    "id": "intra_clocks",
                    "title_zh": "三同步因果时钟（4h / 1h / 15m）",
                    "latex": "\\tau_{4h} = \\lfloor \\frac{t - \\delta_{pub}}{4\\text{h}} \\rfloor 4\\text{h},\\quad \\tau_{1h} = \\lfloor \\frac{t - \\delta_{pub}}{1\\text{h}} \\rfloor 1\\text{h},\\quad \\tau_{15m} = t - \\delta_{pub}",
                    "linked_params": ["intra.publication_delay_ms", "intra.trend_4h_bars"],
                    "note_zh": "仅消费严格闭合且发布时间 <= t 的历史柱，所有信号在 t+1 下一可执行开盘成交。",
                },
                {
                    "id": "intra_vp",
                    "title_zh": "Volume Profile 价值区扩展（VAH / VAL / POC）",
                    "latex": "\\sum_{b \\in [i, j]} V_b \\ge \\alpha_{VA} \\sum_{b} V_b,\\quad \\text{POC} = \\arg\\max_b V_b",
                    "linked_params": ["intra.vp.source_mode", "intra.vp.measure", "intra.vp.value_area_pct", "intra.vp.rolling"],
                    "note_zh": "APPROX_VP 基于 1m 典型价 (H+L+C)/3 近似聚合，与逐笔 TRADE_VP 严格分开披露。",
                },
                {
                    "id": "intra_stops",
                    "title_zh": "结构止损、固定 2R 目标与因果 ATR 跟踪",
                    "latex": "S_0 = \\min(L_{struct},\\, P_{entry} - k_{stop}\\cdot \\text{ATR}_{14}),\\quad T_{2R} = P_{entry} + R_{tp}(P_{entry} - S_0)",
                    "linked_params": ["intra.structure.exit_mode", "intra.structure.rr_multiple", "intra.structure.stop_atr_floor", "intra.structure.trail_multiple"],
                    "note_zh": "STRUCTURE 模式目标取入场时冻结的推动极值；ATR_TRAIL 仅作用于后续事件绝不回溯。",
                },
            ],
            "presets": [
                {
                    "preset_id": "intra_structure_2r",
                    "name_zh": "修正结构择时基线 (STRUCTURE · FIXED_2R · APPROX_VP)",
                    "name_en": "Corrected Structure Timing (FIXED_2R + APPROX_VP)",
                    "mode": "L2",
                    "values": {
                        "intra.model": "STRUCTURE",
                        "intra.vp.source_mode": "APPROX_VP",
                        "intra.vp.measure": "quote",
                        "intra.vp.value_area_pct": 0.70,
                        "intra.vp.rolling": False,
                        "intra.structure.exit_mode": "FIXED_2R",
                        "intra.structure.rr_multiple": 2.0,
                        "intra.structure.require_contraction": False,
                        "intra.structure.allow_reentry": False,
                        "intra.virtual.enable_serial_loss_filter": False,
                    },
                },
                {
                    "preset_id": "intra_structure_frozen_target",
                    "name_zh": "冻结结构极值目标对照 (STRUCTURE)",
                    "name_en": "Frozen Structure Target Control",
                    "mode": "L2",
                    "values": {
                        "intra.model": "STRUCTURE",
                        "intra.vp.source_mode": "APPROX_VP",
                        "intra.structure.exit_mode": "STRUCTURE",
                    },
                },
                {
                    "preset_id": "intra_tsmom_baseline",
                    "name_zh": "纯日内 4h 时序趋势基线 (TSMOM)",
                    "name_en": "4h Intraday Trend Baseline (TSMOM)",
                    "mode": "L2",
                    "values": {
                        "intra.model": "TSMOM",
                        "intra.trend_4h_bars": 6,
                        "intra.holding_horizon_hours": 24,
                        "intra.baseline_exit_rule": "RANK_BUFFER",
                    },
                },
                {
                    "preset_id": "intra_csmom_baseline",
                    "name_zh": "纯日内 1h 截面动量基线 (CSMOM)",
                    "name_en": "1h Intraday Cross-Sectional Baseline (CSMOM)",
                    "mode": "L2",
                    "values": {
                        "intra.model": "CSMOM",
                        "intra.holding_horizon_hours": 24,
                        "intra.baseline_exit_rule": "RANK_BUFFER",
                    },
                },
            ],
            "parameters": _intra_params(),
            "cross_rules": [
                {"rule_id": "IN_R01", "severity": "ERROR", "message_zh": "发布延迟必须严格小于 15m (900,000 ms)"},
                {"rule_id": "IN_R02", "severity": "DATA_BLOCK", "message_zh": "TRADE_VP 缺少逐 15m 桶成交笔数证明（BLOCKED_MISSING_TRADE_BUCKETS）"},
                {"rule_id": "IN_R03", "severity": "ERROR", "message_zh": "日内并发持仓上限硬约束 1..3"},
                {"rule_id": "IN_R04", "severity": "ERROR", "message_zh": "日内单日停机线须 <= 日内总回撤熔断线"},
                {"rule_id": "IN_R05", "severity": "GOVERNANCE_BLOCK", "message_zh": "回测结束日不得触及 2026-12-01 UTC Holdout 窗"},
            ],
        },
        "CS-MAPT-EVT": {
            "strategy_id": "CS-MAPT-EVT",
            "kind": "cs_mapt_evt",
            "name_zh": "双 Alpha、概率预测与极值风险融合体系",
            "name_en": "Dual-Alpha, Probabilistic Expectancy & EVT Risk Fusion",
            "subtitle_zh": "1h 方向性 EWMA-EVT-GPD 风险校准、同步双袖套共享账户净额对账与受控消融研究工作台",
            "subtitle_en": "1h directional EWMA-EVT-GPD calibration, synchronized dual-sleeve netting & controlled ablation workbench",
            "supported_modes": ["L1_RISK_CALIBRATION", "L2", "L3"],
            "default_mode": "L1_RISK_CALIBRATION",
            "empirical_verdict": {
                "experiment_id": "CS-MAPT-NEXT-EVT-RISK-01",
                "record_id": "EV-20261221-01",
                "status": "EXECUTED_EXPLORATORY_RETAIN_1H_CANDIDATE_LONG_HORIZON_INCONCLUSIVE",
                "trials_consumed": 3,
                "summary_zh": "4,995h OOS 下 1h EWMA-EVT-GPD (R03) 在 20/20 标的 FZ0 全面优于滚动历史 ES (R02) 与固定 10% (R00)（ΔFZ0=-0.1306~-0.1673，p≤8.31e-7），GPD 拟合率 100.0%，Kupiec 17~20/20；但空头 Christoffersen 仍聚集 (7~9/20) 且 >=24h 空头递归 FHS 出现方差放大退化（默认禁用）。500d 日线 EVT 样本不足永久阻断。",
                "retained_candidates": ["1h 方向性 EWMA-EVT-GPD (R03 保留候选)", "4h/12h R03_FHS_JOINT", "R02_JOINT 历史场景保守基线"],
                "evidence_ref": "docs/ROADMAP.md & docs/governance/cs_mapt_evt_risk_owner.json",
            },
            "formulas": [
                {
                    "id": "evt_gpd",
                    "title_zh": "因果 EWMA 波动率 + POT-GPD 方向性 VaR / ES",
                    "latex": "\\widehat{\\text{VaR}}_{\\alpha} = \\hat{\\sigma}_t\\!\\left(u + \\frac{\\beta}{\\xi}\\left[\\left(\\frac{1-\\alpha}{\\bar{F}(u)}\\right)^{-\\xi}-1\\right]\\right),\\quad \\widehat{\\text{ES}}_{\\alpha} = \\frac{\\widehat{\\text{VaR}}_{\\alpha} + \\hat{\\sigma}_t(\\beta - \\xi u)}{1 - \\xi}",
                    "linked_params": ["evt.tail.alpha", "evt.tail.q_u", "evt.tail.decay", "evt.tail.window", "evt.tail.min_exceedances"],
                    "note_zh": "严格按多头损失 (-r) 与空头损失 (+r) 分方向估计；要求 >=3000 根 1h 柱与 >=80 超额点。",
                },
                {
                    "id": "evt_cap",
                    "title_zh": "单币 EVT 名义仓位上限",
                    "latex": "N_{i,t}^{cap} = E_t \\cdot \\min\\!\\left(L_{EVT},\\; \\frac{b_{ES}}{\\widehat{\\text{ES}}_{\\alpha,i,t}}\\right),\\quad b_{ES} \\le 0.01,\\; L_{EVT} \\le 1.0",
                    "linked_params": ["evt.tail.enable_evt_sizing", "evt.tail.single_symbol_es_budget", "evt.tail.max_leverage_cap"],
                    "note_zh": "对齐 tail_risk.evt_notional_cap 现行硬边界，缺失有效 EVT 估计时 Fail-Closed 拒单。",
                },
                {
                    "id": "evt_dual_ledger",
                    "title_zh": "双账本净额撮合与守恒定律",
                    "latex": "q_{CS} + q_{INTRA} = q_{ext},\\quad \\text{Fee}_{CS}+\\text{Fee}_{INTRA} = \\text{Fee}_{ext},\\quad \\text{Xfer}_{CS}+\\text{Xfer}_{INTRA} = 0",
                    "linked_params": ["evt.fusion.enable_dual_alpha_fusion", "evt.fusion.cs_risk_share", "evt.fusion.cs_preset_id", "evt.fusion.intra_preset_id"],
                    "note_zh": "同币反向需求以 mark 价零外部费用内部过账，外部净成交与资金费按精确步数守恒分摊。",
                },
            ],
            "presets": [
                {
                    "preset_id": "evt_1h_calibration_v2",
                    "name_zh": "1h EWMA-EVT-GPD 风险校准基线 (L1 校准 · 禁用≥24h FHS)",
                    "name_en": "1h EWMA-EVT-GPD Calibration Baseline (L1)",
                    "mode": "L1_RISK_CALIBRATION",
                    "values": {
                        "evt.tail.alpha": 0.99,
                        "evt.tail.q_u": 0.92,
                        "evt.tail.decay": 0.94,
                        "evt.tail.window": 3000,
                        "evt.tail.min_exceedances": 80,
                        "evt.tail.refit_interval": 24,
                        "evt.tail.shock_z": 12.0,
                        "evt.scenarios.horizons_h": [4, 12],
                        "evt.scenarios.allow_long_horizon_fhs": False,
                        "evt.fusion.enable_dual_alpha_fusion": False,
                    },
                },
                {
                    "preset_id": "evt_dual_alpha_reconciliation",
                    "name_zh": "双 Alpha 同步共享账户净额融合基线 (L2 · 默认关闭门禁)",
                    "name_en": "Dual-Alpha Synchronized Netting Baseline (L2)",
                    "mode": "L2",
                    "values": {
                        "evt.fusion.enable_dual_alpha_fusion": True,
                        "evt.fusion.cs_risk_share": 0.60,
                        "evt.fusion.cs_preset_id": "cs_f1_f6_l2_baseline",
                        "evt.fusion.intra_preset_id": "intra_structure_2r",
                        "evt.tail.enable_evt_sizing": False,
                        "evt.prob.enable_probability_gate": False,
                        "evt.fusion.enable_regime_switch": False,
                        "evt.fusion.enable_kelly": False,
                    },
                },
                {
                    "preset_id": "evt_dual_alpha_with_evt_sizing",
                    "name_zh": "受控消融：双 Alpha 融合 + EVT 限仓 (L2)",
                    "name_en": "Controlled Ablation: Dual-Alpha + EVT Sizing (L2)",
                    "mode": "L2",
                    "values": {
                        "evt.fusion.enable_dual_alpha_fusion": True,
                        "evt.fusion.cs_risk_share": 0.60,
                        "evt.tail.enable_evt_sizing": True,
                        "evt.tail.single_symbol_es_budget": 0.01,
                        "evt.tail.max_leverage_cap": 1.0,
                        "evt.prob.enable_probability_gate": False,
                        "evt.fusion.enable_regime_switch": False,
                    },
                },
            ],
            "parameters": _evt_params(),
            "cross_rules": [
                {"rule_id": "EV_R01", "severity": "ERROR", "message_zh": "单币 ES 预算硬上限 <= 0.01，最大杠杆封顶 <= 1.0x"},
                {"rule_id": "EV_R02", "severity": "ERROR", "message_zh": "1h GPD 窗口须 >= 3000 且最小超额点 >= 80（日线 500d 样本不足永久阻断）"},
                {"rule_id": "EV_R03", "severity": "DATA_BLOCK", "message_zh": "启用概率门禁需要独立 OOS 校准证据（BLOCKED_PROBABILITY_UNCALIBRATED）"},
                {"rule_id": "EV_R04", "severity": "DATA_BLOCK", "message_zh": "Kelly 仓位缩放缺少 OOS 校准曲线维持硬阻塞（BLOCKED_KELLY_UNCALIBRATED）"},
                {"rule_id": "EV_R05", "severity": "ERROR", "message_zh": ">=24h 递归 FHS 须显式勾选 allow_long_horizon_fhs 受控消融开关"},
                {"rule_id": "EV_R06", "severity": "GOVERNANCE_BLOCK", "message_zh": "回测结束日不得触及 2026-12-01 UTC Holdout 窗"},
            ],
        },
    }


STRATEGY_SCHEMAS: dict[str, dict[str, Any]] = _build_strategy_schemas()


def get_strategy_schema(strategy_id: str) -> dict[str, Any]:
    if strategy_id not in STRATEGY_SCHEMAS:
        raise KeyError(f"UNKNOWN_STRATEGY_ID:{strategy_id}")
    schema = copy.deepcopy(STRATEGY_SCHEMAS[strategy_id])
    schema["schema_version"] = SCHEMA_VERSION
    editable = [p for p in schema["parameters"] if p["state"] == "EDITABLE"]
    blocked = [p for p in schema["parameters"] if p["state"] == "DATA_BLOCKED"]
    locked = [p for p in schema["parameters"] if p["state"] == "GOVERNANCE_LOCKED"]
    schema["parameter_stats"] = {
        "total": len(schema["parameters"]),
        "editable": len(editable),
        "data_blocked": len(blocked),
        "governance_locked": len(locked),
        "consumed_editable": sum(1 for p in editable if bool(p.get("consumer"))),
    }
    return schema


def default_params_for(strategy_id: str, preset_id: str | None = None) -> dict[str, Any]:
    schema = get_strategy_schema(strategy_id)
    out = {p["id"]: copy.deepcopy(p["default"]) for p in schema["parameters"]}
    if preset_id:
        for preset in schema["presets"]:
            if preset["preset_id"] == preset_id:
                for k, v in preset["values"].items():
                    out[k] = copy.deepcopy(v)
                break
    return out


def _parse_utc_day(value: Any) -> datetime | None:
    if not isinstance(value, str) or len(value.strip()) < 10:
        return None
    try:
        dt = datetime.fromisoformat(value.strip()[:10])
        return dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def normalize_factor_weights(enabled: Sequence[str], raw_weights: Mapping[str, Any]) -> dict[str, float]:
    """Normalize weights strictly over enabled factors so sum(|w_i|) == 1.0."""
    enabled_set = [str(f) for f in enabled if str(f) != "F4"]
    if not enabled_set:
        return {}
    cleaned: dict[str, float] = {}
    for f in enabled_set:
        val = raw_weights.get(f, 0.0)
        try:
            num = float(val)
        except (TypeError, ValueError):
            num = 0.0
        cleaned[f] = max(0.0, num) if math.isfinite(num) else 0.0
    total = sum(cleaned.values())
    if total <= 0.0:
        eq = round(1.0 / len(enabled_set), 6)
        return {f: eq for f in enabled_set}
    return {f: round(cleaned[f] / total, 6) for f in enabled_set}


def expand_sensitivity_grid(
    strategy_id: str,
    grid: Mapping[str, Any] | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate and expand a bounded 1D or 2D sensitivity grid (<= MAX_SENSITIVITY_POINTS)."""
    if not grid:
        return [], []
    schema = get_strategy_schema(strategy_id)
    by_id = {p["id"]: p for p in schema["parameters"]}
    axes = grid.get("axes")
    if not isinstance(axes, list) or not (1 <= len(axes) <= 2):
        return [], [{"code": "INVALID_GRID_AXES", "message_zh": "敏感性网格仅支持 1D 或 2D 轴配置"}]
    axis_vals: list[tuple[str, list[Any]]] = []
    for ax in axes:
        if not isinstance(ax, Mapping):
            return [], [{"code": "INVALID_GRID_AXIS", "message_zh": "网格轴对象格式非法"}]
        pid = str(ax.get("param_id") or "")
        vals = ax.get("values")
        pdef = by_id.get(pid)
        if pdef is None or pdef["state"] != "EDITABLE" or not pdef.get("sensitivity_eligible"):
            return [], [{"code": "UNSUPPORTED_GRID_PARAM", "param_id": pid, "message_zh": f"参数 {pid} 不支持敏感性扫描"}]
        if not isinstance(vals, list) or len(vals) < 2:
            return [], [{"code": "INVALID_GRID_VALUES", "param_id": pid, "message_zh": f"参数 {pid} 至少需要 2 个扫描取值"}]
        cleaned_vals: list[Any] = []
        for v in vals:
            try:
                num = int(v) if pdef["type"] == "integer" else float(v)
            except (TypeError, ValueError):
                return [], [{"code": "INVALID_GRID_VALUE_TYPE", "param_id": pid, "message_zh": f"参数 {pid} 扫描值非数值"}]
            if pdef["min"] is not None and num < pdef["min"]:
                return [], [{"code": "GRID_OUT_OF_RANGE", "param_id": pid, "message_zh": f"{pid}={num} 小于下限 {pdef['min']}"}]
            if pdef["max"] is not None and num > pdef["max"]:
                return [], [{"code": "GRID_OUT_OF_RANGE", "param_id": pid, "message_zh": f"{pid}={num} 超过上限 {pdef['max']}"}]
            cleaned_vals.append(num)
        axis_vals.append((pid, cleaned_vals))
    points: list[dict[str, Any]] = []
    if len(axis_vals) == 1:
        pid, vals = axis_vals[0]
        points = [{pid: v} for v in vals]
    else:
        (p1, v1s), (p2, v2s) = axis_vals
        if p1 == p2:
            return [], [{"code": "DUPLICATE_GRID_AXIS", "message_zh": "2D 网格的两个轴不能为同一参数"}]
        for a in v1s:
            for b in v2s:
                points.append({p1: a, p2: b})
    if len(points) > MAX_SENSITIVITY_POINTS:
        return [], [{
            "code": "SENSITIVITY_GRID_EXCEEDS_MAX",
            "message_zh": f"敏感性网格点数为 {len(points)}，超过单批硬上限 {MAX_SENSITIVITY_POINTS} 点",
        }]
    return points, []


def validate_strategy_params(
    strategy_id: str,
    mode: str,
    raw_params: Mapping[str, Any] | None = None,
    *,
    sensitivity_grid: Mapping[str, Any] | None = None,
    l3_bindings_complete: bool = False,
    has_daily_seals: bool = True,
    has_probability_calibration: bool = False,
) -> dict[str, Any]:
    """Validate parameters, compute derived values, blockers, disclosures, trial cost & spec_sha256."""
    schema = get_strategy_schema(strategy_id)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    blockers: list[dict[str, Any]] = []
    disclosures: list[str] = []

    if mode not in schema["supported_modes"]:
        errors.append({
            "code": "UNSUPPORTED_MODE",
            "field": "mode",
            "message_zh": f"策略 {strategy_id} 不支持模式 {mode}（仅支持 {', '.join(schema['supported_modes'])}）",
        })

    defaults = default_params_for(strategy_id)
    merged: dict[str, Any] = {**defaults, **copy.deepcopy(dict(raw_params or {}))}

    # Force governance-locked fields back to invariant values and reject tampering
    for pdef in schema["parameters"]:
        pid = pdef["id"]
        val = merged.get(pid)
        if pdef["state"] == "GOVERNANCE_LOCKED":
            if raw_params and pid in raw_params and raw_params[pid] != pdef["default"]:
                errors.append({
                    "code": pdef.get("blocker_code") or "GOVERNANCE_LOCKED",
                    "field": pid,
                    "message_zh": pdef.get("blocker_reason_zh") or f"参数 {pid} 受治理锁定不可修改",
                })
            merged[pid] = copy.deepcopy(pdef["default"])
            continue
        if pdef["state"] == "DATA_BLOCKED":
            if raw_params and pid in raw_params and raw_params[pid] != pdef["default"]:
                blockers.append({
                    "code": pdef.get("blocker_code") or "DATA_BLOCKED",
                    "field": pid,
                    "message_zh": pdef.get("blocker_reason_zh") or f"参数 {pid} 当前数据阻塞",
                })
            merged[pid] = copy.deepcopy(pdef["default"])
            continue

        ptype = pdef["type"]
        if ptype == "boolean":
            if not isinstance(val, bool):
                errors.append({"code": "INVALID_TYPE", "field": pid, "message_zh": f"{pdef['label_zh']} 须为布尔值"})
        elif ptype in ("number", "integer"):
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
                errors.append({"code": "INVALID_NUMBER", "field": pid, "message_zh": f"{pdef['label_zh']} 须为有限数值"})
            else:
                num = int(val) if ptype == "integer" else float(val)
                if ptype == "integer" and float(val) != float(num):
                    errors.append({"code": "INVALID_INTEGER", "field": pid, "message_zh": f"{pdef['label_zh']} 须为整数"})
                if pdef["min"] is not None and num < pdef["min"]:
                    errors.append({"code": "OUT_OF_RANGE", "field": pid, "message_zh": f"{pdef['label_zh']} 不得小于 {pdef['min']}"})
                if pdef["max"] is not None and num > pdef["max"]:
                    errors.append({"code": "OUT_OF_RANGE", "field": pid, "message_zh": f"{pdef['label_zh']} 不得大于 {pdef['max']}"})
                merged[pid] = num
        elif ptype == "enum":
            opts = pdef["options"] or []
            opt_map = {o["value"]: o for o in opts}
            if val not in opt_map:
                errors.append({"code": "INVALID_ENUM", "field": pid, "message_zh": f"{pdef['label_zh']} 取值非法: {val}"})
            elif opt_map[val].get("blocked"):
                blockers.append({
                    "code": opt_map[val].get("blocker_code") or "OPTION_BLOCKED",
                    "field": pid,
                    "message_zh": f"{pdef['label_zh']} 选项 {val} 当前阻塞",
                })
        elif ptype == "multi_enum":
            if not isinstance(val, list) or not val:
                errors.append({"code": "EMPTY_SELECTION", "field": pid, "message_zh": f"{pdef['label_zh']} 至少选择一项"})
            else:
                opts = pdef["options"] or []
                opt_map = {o["value"]: o for o in opts}
                for item in val:
                    if item not in opt_map:
                        errors.append({"code": "INVALID_ENUM", "field": pid, "message_zh": f"{pdef['label_zh']} 包含非法项: {item}"})
                    elif opt_map[item].get("blocked"):
                        blockers.append({
                            "code": opt_map[item].get("blocker_code") or "OPTION_BLOCKED",
                            "field": pid,
                            "message_zh": f"{pdef['label_zh']} 中 {item} 当前数据阻塞",
                        })

    # Shared date & Holdout guards
    start_dt = _parse_utc_day(merged.get("window.start_utc"))
    end_dt = _parse_utc_day(merged.get("window.end_utc"))
    holdout_dt = _parse_utc_day(HOLDOUT_CUTOFF_UTC)
    assert holdout_dt is not None
    if start_dt is None or end_dt is None:
        errors.append({"code": "INVALID_DATE", "field": "window.start_utc", "message_zh": "起止日期须为 YYYY-MM-DD 格式"})
    else:
        if start_dt >= end_dt:
            errors.append({"code": "INVALID_WINDOW", "field": "window.end_utc", "message_zh": "结束日期必须晚于起始日期"})
        if end_dt > holdout_dt:
            blockers.append({
                "code": "BLOCKED_HOLDOUT_SEALED",
                "field": "window.end_utc",
                "message_zh": f"回测截止日 {merged.get('window.end_utc')} 越过确认性 Holdout 隔离线 ({HOLDOUT_CUTOFF_UTC} UTC)",
            })

    # Apply preset cost rates when scenario != CUSTOM
    cost_scenario = str(merged.get("cost.scenario") or "BASE")
    if cost_scenario in COST_SCENARIOS:
        merged["cost.taker_bps"] = COST_SCENARIOS[cost_scenario]["taker_bps"]
        merged["cost.slippage_bps"] = COST_SCENARIOS[cost_scenario]["slippage_bps"]

    # L3 hard gate
    if mode == "L3" and not l3_bindings_complete:
        blockers.append({
            "code": "BLOCKED_L3_EVIDENCE_INCOMPLETE",
            "field": "mode",
            "message_zh": "L3 正式经济回测需 17/17 外部历史绑定全部完备（当前缺失 11 项：PIT 名册、历史规则/费率/保证金档、L2 盘口与独立结算时钟），禁止降级冒充",
        })

    # Standard honest disclosures
    if merged.get("universe.pool") in ("fixed_20", "top12_liquid"):
        disclosures.append("DISCLOSURE_SURVIVORSHIP_FIXED20")
    if mode == "L2":
        disclosures.append("DISCLOSURE_L2_HYPOTHETICAL_COST_NON_PROMOTABLE")
        disclosures.append("DISCLOSURE_BAR_CLOSE_PROXY")
    if merged.get("cost.funding_mode") == "L2_CONTRACT_PROXY":
        disclosures.append("DISCLOSURE_APPROVED_L2_FUNDING_PROXY")

    derived: dict[str, Any] = {
        "effective_taker_bps": float(merged.get("cost.taker_bps", 5.0)),
        "effective_slippage_bps": float(merged.get("cost.slippage_bps", 3.5)),
        "roundtrip_cost_bps": round(2.0 * (float(merged.get("cost.taker_bps", 5.0)) + float(merged.get("cost.slippage_bps", 3.5))), 2),
        "holdout_cutoff_utc": HOLDOUT_CUTOFF_UTC,
        "live_eligible": False,
    }

    # Strategy-specific cross-rules & derived values
    if strategy_id == "CS-MAPT-CS":
        q_in = float(merged.get("cs.selection.entry_quantile", 0.30))
        q_keep = float(merged.get("cs.selection.retain_quantile", 0.50))
        variant = str(merged.get("cs.portfolio_variant") or "LS")
        pool_n = 12 if merged.get("universe.pool") == "top12_liquid" else 20
        if q_in > q_keep:
            errors.append({"code": "CS_R01", "field": "cs.selection.entry_quantile", "message_zh": "入围分位不得大于滞回保留分位"})
        if variant in ("LS", "BN") and (2 * math.ceil(q_keep * pool_n) > pool_n):
            errors.append({
                "code": "CS_R01_HYSTERESIS_OVERLAP",
                "field": "cs.selection.retain_quantile",
                "message_zh": f"{variant} 多空模式下保留分位 q_keep={q_keep:.2f} 导致多空滞回保留区重叠（2×ceil(q_keep×{pool_n}) > {pool_n}），请下调至 <= 0.50",
            })
        dd_soft = float(merged.get("risk.drawdown_soft_pct", 0.08))
        dd_hard = float(merged.get("risk.drawdown_hard_pct", 0.15))
        if dd_soft >= dd_hard:
            errors.append({"code": "CS_R02", "field": "risk.drawdown_soft_pct", "message_zh": "回撤软降仓阈值须严格小于硬熔断阈值"})
        enabled = list(merged.get("cs.factors.enabled") or [])
        usable_enabled = [f for f in enabled if f != "F4"]
        if not usable_enabled:
            errors.append({
                "code": "EMPTY_USABLE_FACTORS",
                "field": "cs.factors.enabled",
                "message_zh": "至少需要启用 1 个非阻塞因子（排除数据阻塞的 F4）",
            })
        if "F1" in enabled and "F7" in enabled:
            warnings.append({
                "code": "CS_R04",
                "field": "cs.factors.enabled",
                "message_zh": "当前参数化版 F7 为分钟 CVD 代理量价动量（L1 口径未验证），与历史 L1-20261221-01（multiscale_hourly/4，F7 为有符号效率比且与 F1 Spearman=+0.869）定义不同，请勿混用历史共线结论",
            })
        if merged.get("cs.portfolio_variant") == "BN" and not has_daily_seals:
            blockers.append({
                "code": "BLOCKED_MISSING_DAILY_SEALS",
                "field": "cs.portfolio_variant",
                "message_zh": "Beta 中性变体需完整逐日封存历史",
            })
        raw_w = merged.get("cs.factors.weights") if isinstance(merged.get("cs.factors.weights"), Mapping) else {}
        if merged.get("cs.model_family") == "CUSTOM_WEIGHTED":
            invalid_weight_factors: list[str] = []
            positive_sum = 0.0
            for f in usable_enabled:
                w_val = raw_w.get(f, 0.0)
                if isinstance(w_val, bool) or not isinstance(w_val, (int, float)) or not math.isfinite(float(w_val)) or float(w_val) < 0.0:
                    invalid_weight_factors.append(f)
                else:
                    positive_sum += float(w_val)
            if invalid_weight_factors:
                errors.append({
                    "code": "INVALID_FACTOR_WEIGHT",
                    "field": "cs.factors.weights",
                    "message_zh": f"因子 {', '.join(invalid_weight_factors)} 的权重必须为有限非负数值",
                })
            elif positive_sum <= 0.0:
                errors.append({"code": "ZERO_FACTOR_WEIGHTS", "field": "cs.factors.weights", "message_zh": "自定义多因子模式下已启用因子权重总和必须大于 0"})
        norm_w = normalize_factor_weights(enabled, raw_w)
        derived["normalized_weights"] = norm_w
        derived["selection_n_pool"] = pool_n
        derived["selection_n_enter"] = max(1, math.ceil(q_in * pool_n))
        derived["selection_n_retain"] = max(1, math.ceil(q_keep * pool_n))
        derived["hysteresis_overlap"] = bool(variant in ("LS", "BN") and (2 * math.ceil(q_keep * pool_n) > pool_n))
        derived["warmup_hours"] = int(max(
            int(merged.get("cs.factors.f1_window_days", 60)) * 24,
            int(merged.get("cs.factors.f5_beta_window_days", 30)) * 24,
            int(merged.get("cs.factors.f6_rvol_window_days", 20)) * 24,
        ))
        derived["annualization_periods"] = round(8760.0 / max(1, int(merged.get("cs.rebalance_hours", 168))), 2)
        if "F7" in enabled:
            disclosures.append("DISCLOSURE_MINUTE_CVD_NO_INTRAMINUTE_ORDER")

    elif strategy_id == "CS-MAPT-INTRA":
        if int(merged.get("intra.publication_delay_ms", 0)) >= 900_000:
            errors.append({"code": "IN_R01", "field": "intra.publication_delay_ms", "message_zh": "发布延迟必须严格小于单个 15m 柱 (900,000 ms)"})
        if float(merged.get("risk.daily_loss_limit_pct", 0.03)) > float(merged.get("risk.intraday_drawdown_pct", 0.06)):
            errors.append({"code": "IN_R04", "field": "risk.daily_loss_limit_pct", "message_zh": "日内单日停机线不得高于总回撤熔断线"})
        if merged.get("intra.vp.source_mode") == "APPROX_VP":
            disclosures.append("DISCLOSURE_APPROX_VP_OHLCV_PROXIED")
        derived["clock_minutes"] = 15 if merged.get("intra.model") == "STRUCTURE" else (240 if merged.get("intra.model") == "TSMOM" else 60)
        derived["warmup_hours"] = max(30, int(merged.get("intra.trend_4h_bars", 6)) * 4 + 4)
        derived["max_intra_positions"] = int(merged.get("risk.max_intra", 3))

    elif strategy_id == "CS-MAPT-EVT":
        if int(merged.get("evt.tail.min_exceedances", 80)) > int(merged.get("evt.tail.window", 3000)):
            errors.append({"code": "EV_R02", "field": "evt.tail.min_exceedances", "message_zh": "最小超额点数不得超过 GPD 窗口长度"})
        horizons = list(merged.get("evt.scenarios.horizons_h") or [])
        if any(int(h) >= 24 for h in horizons) and not bool(merged.get("evt.scenarios.allow_long_horizon_fhs")):
            errors.append({
                "code": "EV_R05",
                "field": "evt.scenarios.horizons_h",
                "message_zh": "EV-20261221-01 实证显示 >=24h 空头递归 FHS 存在尾部退化，请勾选 allow_long_horizon_fhs 受控消融开关或仅选 4h/12h",
            })
        if bool(merged.get("evt.prob.enable_probability_gate")) and not has_probability_calibration:
            blockers.append({
                "code": "BLOCKED_PROBABILITY_UNCALIBRATED",
                "field": "evt.prob.enable_probability_gate",
                "message_zh": "当前缺少独立 OOS 概率校准证据，概率净期望门禁维持硬阻塞（不将 FITTED/UNCALIBRATED 视作已校准）",
            })
        if mode == "L2" and not bool(merged.get("evt.fusion.enable_dual_alpha_fusion")):
            warnings.append({
                "code": "EV_FUSION_OFF",
                "field": "evt.fusion.enable_dual_alpha_fusion",
                "message_zh": "L2 模式下关闭双 Alpha 融合时仅运行 EVT 风险评估对照",
            })
        cs_share = float(merged.get("evt.fusion.cs_risk_share", 0.60))
        derived["intra_risk_share"] = round(1.0 - cs_share, 4)
        derived["bocpd_hazard"] = round(1.0 / max(1, int(merged.get("evt.bocpd.hazard_lambda", 100))), 6)
        derived["warmup_hours"] = int(merged.get("evt.tail.window", 3000))
        if mode == "L1_RISK_CALIBRATION":
            disclosures.append("DISCLOSURE_L1_RISK_CALIBRATION_NO_ECONOMIC_CLAIMS")

    # Sensitivity grid accounting (strict trial cost: each point = 1 trial, max 9 points)
    grid_points, grid_errors = expand_sensitivity_grid(strategy_id, sensitivity_grid)
    errors.extend(grid_errors)
    if grid_points:
        estimated_trials = len(grid_points)
    elif strategy_id == "CS-MAPT-CS" and mode == "L1":
        estimated_trials = max(1, len([f for f in (merged.get("cs.factors.enabled") or []) if f != "F4"]))
    elif strategy_id == "CS-MAPT-EVT" and mode == "L1_RISK_CALIBRATION":
        estimated_trials = max(1, len(merged.get("evt.scenarios.horizons_h") or [4, 12]))
    else:
        estimated_trials = 1

    canonical_spec = {
        "schema_version": SCHEMA_VERSION,
        "strategy_id": strategy_id,
        "mode": mode,
        "params": merged,
        "sensitivity_grid": list(grid_points),
        "disclosures": sorted(set(disclosures)),
    }
    digest = spec_sha256(canonical_spec)
    return {
        "schema_version": SCHEMA_VERSION,
        "strategy_id": strategy_id,
        "mode": mode,
        "valid": len(errors) == 0,
        "executable": len(errors) == 0 and len(blockers) == 0,
        "errors": errors,
        "warnings": warnings,
        "blockers": blockers,
        "disclosures": sorted(set(disclosures)),
        "canonical_params": merged,
        "derived_values": derived,
        "sensitivity_points": grid_points,
        "estimated_trials": estimated_trials,
        "spec_sha256": digest,
        "spec_sha256_short": digest[:8],
        "canonical_spec": canonical_spec,
        "authorizes_orders": False,
        "live_eligible": False,
    }


def diff_param_maps(
    strategy_id: str,
    base_params: Mapping[str, Any],
    target_params: Mapping[str, Any],
) -> list[dict[str, Any]]:
    schema = get_strategy_schema(strategy_id)
    by_id = {p["id"]: p for p in schema["parameters"]}
    keys = sorted(set(base_params) | set(target_params))
    diffs: list[dict[str, Any]] = []
    for k in keys:
        before = base_params.get(k)
        after = target_params.get(k)
        if before != after:
            meta = by_id.get(k, {})
            diffs.append({
                "param_id": k,
                "label_zh": meta.get("label_zh", k),
                "label_en": meta.get("label_en", k),
                "group": meta.get("group", "other"),
                "before": before,
                "after": after,
                "unit": meta.get("unit", ""),
            })
    return diffs
