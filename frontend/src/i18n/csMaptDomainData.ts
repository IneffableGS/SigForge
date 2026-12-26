/**
 * Authoritative bilingual domain metadata for CS-MAPT Strategy Research Terminal.
 * Lives under `src/i18n/` so every domain label supports both zh-CN and en cleanly.
 */

export interface CsFactorDualVersionMeta {
  id: 'F1' | 'F2' | 'F3' | 'F4' | 'F5' | 'F6' | 'F7' | 'F8';
  currentNameZh: string;
  currentNameEn: string;
  currentRoleZh: string;
  currentRoleEn: string;
  currentRoleTone: 'tide' | 'up' | 'warn' | 'down' | 'neutral';
  currentFormula: string;
  currentWindowParamId: string | null;
  currentDataDepZh: string;
  currentDataDepEn: string;
  blocked: boolean;
  blockerCode?: string;
  blockerReasonZh?: string;
  blockerReasonEn?: string;
  color: string;
  driftStatus: 'IDENTICAL_BLOCKED' | 'WINDOW_DRIFT' | 'DEFINITION_DRIFT' | 'REASSIGNED_NUMBERING';
  driftSummaryZh: string;
  driftSummaryEn: string;
  archivedNameZh: string;
  archivedNameEn: string;
  archivedFormula: string;
  archivedParamsZh: string;
  archivedParamsEn: string;
}

export const CS_FACTOR_DUAL_META: readonly CsFactorDualVersionMeta[] = [
  {
    id: 'F1',
    currentNameZh: '波动率调整动量',
    currentNameEn: 'Vol-Adjusted Momentum',
    currentRoleZh: '核心 Alpha',
    currentRoleEn: 'Core Alpha',
    currentRoleTone: 'tide',
    currentFormula: 'ln(P_t / P_{t-L1}) / (σ_{14d+} · √L1)',
    currentWindowParamId: 'cs.factors.f1_window_days',
    currentDataDepZh: '1h OHLCV（预热 L1 天，默认 60d）',
    currentDataDepEn: '1h OHLCV (warmup L1 days, default 60d)',
    blocked: false,
    color: '#0462d3',
    driftStatus: 'WINDOW_DRIFT',
    driftSummaryZh: '原版 L1 测算的是 24h/72h/120h 三尺度均秩（最长 5d）；当前参数化版为单窗口（默认 60d），半衰期差异显著，当前口径尚未完成 L1 检验。',
    driftSummaryEn: 'Archived L1 tested 24h/72h/120h 3-scale rank mean (max 5d); current runner uses single window (default 60d) and is unverified in L1.',
    archivedNameZh: '多尺度标准化动量 (24h/72h/120h)',
    archivedNameEn: 'Multi-Scale Standardized Momentum (24h/72h/120h)',
    archivedFormula: 'mean(Z(M_24h), Z(M_72h), Z(M_120h))',
    archivedParamsZh: '固定窗口 24h / 72h / 120h，截面秩均分',
    archivedParamsEn: 'Fixed 24h / 72h / 120h cross-sectional rank mean',
  },
  {
    id: 'F2',
    currentNameZh: '跳期动量（剔除短期反转）',
    currentNameEn: 'Skip-Period Momentum',
    currentRoleZh: '中期动量',
    currentRoleEn: 'Medium Momentum',
    currentRoleTone: 'neutral',
    currentFormula: 'ln(P_{t-L_skip} / P_{t-L1})',
    currentWindowParamId: 'cs.factors.f2_skip_days',
    currentDataDepZh: '1h OHLCV（预热 max(L1, L_skip+1)）',
    currentDataDepEn: '1h OHLCV (warmup max(L1, L_skip+1))',
    blocked: false,
    color: '#4e41bb',
    driftStatus: 'DEFINITION_DRIFT',
    driftSummaryZh: '定义完全不同：原版 L1 的 F2 为 24h 动量加速度，当前参数化版改为剔除最近 L_skip 天的中期跳期动量。',
    driftSummaryEn: 'Definition drift: archived L1 F2 was 24h momentum acceleration; current runner uses medium-horizon skip-period momentum.',
    archivedNameZh: '24h 动量加速度',
    archivedNameEn: '24h Momentum Acceleration',
    archivedFormula: 'Z(M_24h(T) − M_24h(T−24h))',
    archivedParamsZh: '非重叠相邻 24h 窗差值',
    archivedParamsEn: 'Adjacent non-overlapping 24h window difference',
  },
  {
    id: 'F3',
    currentNameZh: '短期价格动量',
    currentNameEn: 'Short-Horizon Momentum',
    currentRoleZh: '短期动量',
    currentRoleEn: 'Short Momentum',
    currentRoleTone: 'neutral',
    currentFormula: 'ln(P_t / P_{t-L3})',
    currentWindowParamId: 'cs.factors.f3_window_days',
    currentDataDepZh: '1h OHLCV（默认 14d）',
    currentDataDepEn: '1h OHLCV (default 14d)',
    blocked: false,
    color: '#0d7a50',
    driftStatus: 'REASSIGNED_NUMBERING',
    driftSummaryZh: '编号错位：原版 L1 的 F3 为 60d 滞后 OLS 因果残差动量（现已移至参数化版 F5）；当前 F3 为简单短期对数涨幅。',
    driftSummaryEn: 'Reassigned ID: archived L1 F3 was 60d lagged OLS causal residual momentum (now F5); current F3 is simple short-horizon log return.',
    archivedNameZh: '60D 滞后 OLS 因果残差动量',
    archivedNameEn: '60D Lagged OLS Causal Residual Momentum',
    archivedFormula: 'mean(Z(Σ_{7d} ε), Z(Σ_{30d} ε))',
    archivedParamsZh: '60d/40d 滞后日封存 OLS，7d/30d 残差聚合',
    archivedParamsEn: '60d/40d lagged daily OLS, 7d/30d residual aggregation',
  },
  {
    id: 'F4',
    currentNameZh: '板块中性动量',
    currentNameEn: 'Sector-Neutral Momentum',
    currentRoleZh: '数据阻塞',
    currentRoleEn: 'Data Blocked',
    currentRoleTone: 'down',
    currentFormula: 'Leave-one-out sector relative mean (>=3 peers)',
    currentWindowParamId: null,
    currentDataDepZh: '缺失 PIT 历史板块分类表',
    currentDataDepEn: 'Missing PIT historical sector classification snapshot',
    blocked: true,
    blockerCode: 'BLOCKED_MISSING_PIT_CLASSIFICATION',
    blockerReasonZh: '缺少带生效与可见时间戳的 PIT 历史板块分类快照，永久阻塞',
    blockerReasonEn: 'Permanently blocked: missing PIT sector classification with effective/visible timestamps',
    color: '#c22c44',
    driftStatus: 'IDENTICAL_BLOCKED',
    driftSummaryZh: '两套版本定义一致，均因缺少 PIT 历史板块分类数据而永久阻塞。',
    driftSummaryEn: 'Identical definition in both versions; permanently blocked due to missing PIT sector classification.',
    archivedNameZh: '板块相对动量 (24h/168h)',
    archivedNameEn: 'Sector Relative Momentum (24h/168h)',
    archivedFormula: 'Leave-one-out peer Z-mean (>=3 peers)',
    archivedParamsZh: '24h / 168h，缺 PIT 板块分类表',
    archivedParamsEn: '24h / 168h, missing PIT sector table',
  },
  {
    id: 'F5',
    currentNameZh: 'BTC 因果残差动量',
    currentNameEn: 'Causal BTC Residual Momentum',
    currentRoleZh: '剥离 Beta',
    currentRoleEn: 'Beta-Neutral',
    currentRoleTone: 'neutral',
    currentFormula: 'Σ_{L_β}(r_{i,τ} − β̂_{i,t} · r_{BTC,τ})',
    currentWindowParamId: 'cs.factors.f5_beta_window_days',
    currentDataDepZh: '1h OHLCV + BTCUSDT 基准（默认 30d）',
    currentDataDepEn: '1h OHLCV + BTCUSDT benchmark (default 30d)',
    blocked: false,
    color: '#2a64a1',
    driftStatus: 'REASSIGNED_NUMBERING',
    driftSummaryZh: '编号错位：原版 L1 的 F5 为 30d/90d 慢速趋势背景；当前参数化版 F5 改为小时级 BTC 残差动量（近似原版 F3 变体）。',
    driftSummaryEn: 'Reassigned ID: archived L1 F5 was 30d/90d slow trend backdrop; current F5 is hourly causal BTC residual momentum.',
    archivedNameZh: '慢速趋势背景 (30d/90d)',
    archivedNameEn: 'Slow Trend Backdrop (30d/90d)',
    archivedFormula: 'mean(Z(M_720h), Z(M_2160h))',
    archivedParamsZh: '固定窗口 720h (30d) / 2160h (90d)',
    archivedParamsEn: 'Fixed 720h (30d) / 2160h (90d)',
  },
  {
    id: 'F6',
    currentNameZh: '相对成交量加权动量 (RVOL)',
    currentNameEn: 'RVOL-Weighted Momentum',
    currentRoleZh: '量价辅助',
    currentRoleEn: 'Volume Aux',
    currentRoleTone: 'up',
    currentFormula: 'ln(P_t / P_{t-L3}) · ln(1 + RVOL_{24h / L_rvol})',
    currentWindowParamId: 'cs.factors.f6_rvol_window_days',
    currentDataDepZh: '1h OHLCV（默认 20d 成交量基线）',
    currentDataDepEn: '1h OHLCV (default 20d volume baseline)',
    blocked: false,
    color: '#0f7f55',
    driftStatus: 'DEFINITION_DRIFT',
    driftSummaryZh: '定义不同：原版 L1 的 F6 为纯流量确认特征（Taker 买卖失衡 × RVOL 中位数比），当前参数化版改为价格收益乘以 RVOL 缩放。',
    driftSummaryEn: 'Definition drift: archived L1 F6 was pure taker-flow participation; current F6 scales price return by log(1+RVOL).',
    archivedNameZh: '成交参与度 (4h/24h Taker Flow)',
    archivedNameEn: 'Volume Participation (4h/24h Taker Flow)',
    archivedFormula: 'mean_{4h,24h}[((2·V_buy/V) − 1) · (V / median_20(V))]',
    archivedParamsZh: '4h / 24h，20 桶中位数基线，依赖 taker_buy_volume',
    archivedParamsEn: '4h / 24h, 20-bar median baseline, uses taker_buy_volume',
  },
  {
    id: 'F7',
    currentNameZh: '分钟 CVD 代理量价动量',
    currentNameEn: 'Minute-CVD Proxy Momentum',
    currentRoleZh: '量价确认',
    currentRoleEn: 'Flow Confirm',
    currentRoleTone: 'warn',
    currentFormula: '((2·V_buy − V) / V) · ln(P_t / P_{t-h})',
    currentWindowParamId: 'cs.factors.f7_cvd_source',
    currentDataDepZh: '已恢复 1m taker_buy 聚合（无分钟内顺序）；Tick CVD 阻塞',
    currentDataDepEn: 'Recovered 1m taker_buy aggregation (no intra-minute order); Tick CVD blocked',
    blocked: false,
    color: '#9a5c0a',
    driftStatus: 'DEFINITION_DRIFT',
    driftSummaryZh: '重大语义漂移：原版 L1 中与 F1 高共线（Spearman=+0.869, VIF=13.14）的 F7 是「有符号路径效率比」，不是分钟 CVD 代理！绝不可将原版共线结论直接套用到当前分钟 CVD 因子。',
    driftSummaryEn: 'Major drift: archived L1 F7 (collinear with F1 at Spearman=+0.869, VIF=13.14) was Signed Path Efficiency, NOT minute-CVD proxy.',
    archivedNameZh: '有符号路径效率比 (24h/72h)',
    archivedNameEn: 'Signed Path Efficiency (24h/72h)',
    archivedFormula: 'mean_{24h,72h}[sign(M_h) · |P_t − P_{t-h}| / Σ|ΔP_j|]',
    archivedParamsZh: '24h / 72h 价格路径效率（与原版 F1 Spearman=+0.869）',
    archivedParamsEn: '24h / 72h path efficiency (Spearman=+0.869 with archived F1)',
  },
  {
    id: 'F8',
    currentNameZh: '波动率迁移 / 资金费状态',
    currentNameEn: 'Volatility Shift & Funding State',
    currentRoleZh: '风险状态',
    currentRoleEn: 'Risk State',
    currentRoleTone: 'neutral',
    currentFormula: '−(σ_{L8} / σ_{14d}) − 10 · Σ_{L8} funding',
    currentWindowParamId: 'cs.factors.f8_funding_window_hours',
    currentDataDepZh: '1h OHLCV + 已观测资金费事件（默认 72h）',
    currentDataDepEn: '1h OHLCV + observed funding events (default 72h)',
    blocked: false,
    color: '#6b6b6b',
    driftStatus: 'DEFINITION_DRIFT',
    driftSummaryZh: '定义不同：原版 L1 的 F8 为纯无符号波动率状态漂移 |ln(σ_24h/σ_168h)|；当前参数化版转为负波动比叠加资金费率的方向打分。',
    driftSummaryEn: 'Definition drift: archived L1 F8 was unsigned volatility regime shift; current F8 combines negative vol ratio and funding.',
    archivedNameZh: '无符号波动率状态漂移 (24h/168h)',
    archivedNameEn: 'Unsigned Volatility Regime Shift (24h/168h)',
    archivedFormula: '|ln((σ_24h + ε) / (σ_168h + ε))|',
    archivedParamsZh: '24h / 168h 无符号标准差对数比（非方向因子）',
    archivedParamsEn: '24h / 168h unsigned log std ratio (non-directional)',
  },
];

export interface ArchivedL1FactorRow {
  factorId: string;
  archivedNameZh: string;
  archivedNameEn: string;
  validDays168h: number;
  ic24h: number;
  ic72h: number;
  ic168h: number;
  rankIc168h: number;
  rankIcCi95: [number, number];
  byFdrP168h: number;
  q4MinusQ1: number;
  monotonicity: number;
  vif: number | null;
  corrWithF1: number | null;
}

export const ARCHIVED_L1_20261221_01 = {
  experimentId: 'CS-MAPT-L1-20261221-01',
  recordId: 'L1-20261221-01',
  algorithmVersion: 'multiscale_hourly/4',
  windowUtcZh: '2025-10-27 → 2026-09-26 (328 决策日 · 固定 20 币)',
  windowUtcEn: '2025-10-27 -> 2026-09-26 (328 decision days · Fixed 20)',
  specSha256: '54870dde9ce444934ab926f25c0a87addc274e86b0f3ad54293c90546ef487cd',
  trialsConsumed: 8,
  passedByFdr: 0,
  totalTested: 8,
  fdrAlpha: 0.1,
  medianConditionNumber: 7.72,
  rows: [
    { factorId: 'F1', archivedNameZh: '多尺度标准化动量 (24/72/120h)', archivedNameEn: 'Multi-Scale Momentum (24/72/120h)', validDays168h: 321, ic24h: 0.0369, ic72h: 0.0725, ic168h: 0.065, rankIc168h: 0.0453, rankIcCi95: [-0.0029, 0.0872], byFdrP168h: 0.527, q4MinusQ1: 0.0141, monotonicity: 1.0, vif: 11.38, corrWithF1: 1.0 },
    { factorId: 'F7', archivedNameZh: '有符号路径效率比 (24/72h)', archivedNameEn: 'Signed Path Efficiency (24/72h)', validDays168h: 321, ic24h: 0.02, ic72h: 0.0571, ic168h: 0.0581, rankIc168h: 0.0416, rankIcCi95: [0.0021, 0.0759], byFdrP168h: 0.527, q4MinusQ1: 0.0115, monotonicity: 0.8, vif: 13.14, corrWithF1: 0.869 },
    { factorId: 'F6', archivedNameZh: '成交参与度 (4/24h Taker Flow)', archivedNameEn: 'Volume Participation (4/24h)', validDays168h: 306, ic24h: 0.0303, ic72h: 0.021, ic168h: 0.0312, rankIc168h: 0.0222, rankIcCi95: [-0.0075, 0.0523], byFdrP168h: 1.0, q4MinusQ1: 0.0052, monotonicity: 0.4, vif: 2.38, corrWithF1: 0.291 },
    { factorId: 'csmom_5d', archivedNameZh: '5 日简单截面动量对照', archivedNameEn: '5d Simple CSMOM Baseline', validDays168h: 321, ic24h: 0.0288, ic72h: 0.0424, ic168h: 0.0396, rankIc168h: 0.0066, rankIcCi95: [-0.0501, 0.061], byFdrP168h: 1.0, q4MinusQ1: 0.0076, monotonicity: 0.4, vif: null, corrWithF1: 0.711 },
    { factorId: 'F2', archivedNameZh: '24h 动量加速度', archivedNameEn: '24h Momentum Acceleration', validDays168h: 321, ic24h: -0.0016, ic72h: 0.005, ic168h: 0.0126, rankIc168h: 0.0114, rankIcCi95: [-0.0079, 0.0292], byFdrP168h: 1.0, q4MinusQ1: 0.0042, monotonicity: 0.2, vif: 2.56, corrWithF1: 0.244 },
    { factorId: 'F3', archivedNameZh: '60D 滞后 OLS 因果残差', archivedNameEn: '60D Lagged OLS Residual', validDays168h: 256, ic24h: 0.02, ic72h: 0.036, ic168h: 0.0509, rankIc168h: -0.0135, rankIcCi95: [-0.0714, 0.0441], byFdrP168h: 1.0, q4MinusQ1: 0.0172, monotonicity: 0.2, vif: 2.64, corrWithF1: 0.481 },
    { factorId: 'F5', archivedNameZh: '慢速趋势背景 (30d/90d)', archivedNameEn: 'Slow Trend Backdrop (30d/90d)', validDays168h: 236, ic24h: 0.0305, ic72h: 0.0215, ic168h: 0.0342, rankIc168h: -0.0048, rankIcCi95: [-0.0761, 0.0657], byFdrP168h: 1.0, q4MinusQ1: 0.0053, monotonicity: 0.2, vif: 2.23, corrWithF1: 0.248 },
    { factorId: 'F8', archivedNameZh: '无符号波动率漂移 (24/168h)', archivedNameEn: 'Unsigned Vol Shift (24/168h)', validDays168h: 319, ic24h: -0.0143, ic72h: -0.0074, ic168h: -0.0076, rankIc168h: -0.0044, rankIcCi95: [-0.0372, 0.0248], byFdrP168h: 1.0, q4MinusQ1: -0.0074, monotonicity: -0.8, vif: 1.93, corrWithF1: -0.048 },
  ] as ArchivedL1FactorRow[],
} as const;

export const ARCHIVED_EVT_20261221_01 = {
  experimentId: 'CS-MAPT-NEXT-EVT-RISK-01',
  recordId: 'EV-20261221-01',
  specSha256: '39512f1dda4c8e4f68c73f895cbf7cf7e1d61fa7059ce163acbe6df013e62d72',
  oosHours: 4995,
  symbols: 20,
  trialsConsumed: 3,
  gpdFitSuccessRate: 1.0,
  okRate: 0.9998,
  shockRejects: 21,
  cells1h: [
    { labelZh: '97.5% · 多头 (Long)', labelEn: '97.5% · Long', r00Fz0: -2.302, r02Fz0: -3.833, r03Fz0: -3.964, deltaFz0: -0.1306, beatsR02: '20 / 20', kupiec: '19 / 20', christoffersenZh: '18 / 20', christoffersenEn: '18 / 20', christoffersenWarn: false, meanXi: 0.231 },
    { labelZh: '97.5% · 空头 (Short)', labelEn: '97.5% · Short', r00Fz0: -2.302, r02Fz0: -3.728, r03Fz0: -3.877, deltaFz0: -0.1493, beatsR02: '20 / 20', kupiec: '19 / 20', christoffersenZh: '7 / 20 (聚集)', christoffersenEn: '7 / 20 (Clustered)', christoffersenWarn: true, meanXi: 0.113 },
    { labelZh: '99.0% · 多头 (Long)', labelEn: '99.0% · Long', r00Fz0: -2.302, r02Fz0: -3.55, r03Fz0: -3.685, deltaFz0: -0.135, beatsR02: '20 / 20', kupiec: '20 / 20', christoffersenZh: '20 / 20', christoffersenEn: '20 / 20', christoffersenWarn: false, meanXi: 0.231 },
    { labelZh: '99.0% · 空头 (Short)', labelEn: '99.0% · Short', r00Fz0: -2.302, r02Fz0: -3.436, r03Fz0: -3.603, deltaFz0: -0.1673, beatsR02: '20 / 20', kupiec: '17 / 20', christoffersenZh: '9 / 20 (聚集)', christoffersenEn: '9 / 20 (Clustered)', christoffersenWarn: true, meanXi: 0.113 },
  ],
  jointHorizons: [
    { horizon: '4h', windows: '1,248', long99Delta: '-0.1200', short99Delta: '-0.0282', verdictZh: '默认启用 · 实证正向', verdictEn: 'Enabled · Empirical Positive', tone: 'up' as const },
    { horizon: '12h', windows: '416', long99Delta: '-0.0510', short99Delta: '-0.0313', verdictZh: '默认启用 · 实证正向', verdictEn: 'Enabled · Empirical Positive', tone: 'up' as const },
    { horizon: '24h', windows: '208', long99Delta: '-0.0628', short99Delta: '+0.2530 (degraded)', verdictZh: '默认禁用 · 空头方差放大', verdictEn: 'Disabled · Short Variance Drift', tone: 'warn' as const },
    { horizon: '168h / 500d', windows: '29 / --', long99Delta: '--', short99Delta: '+1.7280 (sparse)', verdictZh: '样本不足 · 永久阻断', verdictEn: 'Sparse Sample · Blocked', tone: 'down' as const },
  ],
} as const;

export const PARAM_GROUP_LABELS: Record<string, { zh: string; en: string; order: number }> = {
  factors: { zh: '多因子实验室 (F1–F8)', en: 'Factor Lab (F1-F8)', order: 1 },
  variant: { zh: '模型与组合形态', en: 'Model & Portfolio', order: 2 },
  selection: { zh: '截面选币与滞回', en: 'Selection & Hysteresis', order: 3 },
  clock: { zh: '多周期因果时钟', en: 'Causal Clocks', order: 2 },
  volume_profile: { zh: 'Volume Profile 价值区', en: 'Volume Profile', order: 3 },
  structure: { zh: '波段结构与退出', en: 'Structure & Exits', order: 4 },
  holding: { zh: '持仓与基线退出', en: 'Holding & Baseline Exit', order: 5 },
  virtual: { zh: '虚拟信号连败追踪', en: 'Virtual Signal Tracker', order: 6 },
  fusion: { zh: '双 Alpha 组合与配比', en: 'Dual-Alpha Fusion', order: 1 },
  tail_risk: { zh: 'EWMA-EVT-GPD 尾部风险', en: 'EWMA-EVT-GPD Tail Risk', order: 2 },
  scenarios: { zh: '多期限联合情景', en: 'Joint Scenarios', order: 3 },
  bocpd: { zh: '因果 NIG-BOCPD 状态', en: 'Causal NIG-BOCPD', order: 4 },
  probability: { zh: '概率净期望门禁', en: 'Probability Gate', order: 5 },
  risk: { zh: '组合风控与回撤', en: 'Portfolio Risk Controls', order: 7 },
  l1: { zh: 'L1 统计检验设置', en: 'L1 Statistics Settings', order: 8 },
  backtest: { zh: '样本窗口与资金', en: 'Window & Capital', order: 9 },
  cost: { zh: '交易成本与资金费', en: 'Costs & Funding', order: 10 },
  governance: { zh: '治理不变量守卫', en: 'Governance Invariants', order: 11 },
};

export const MODE_LABELS: Record<string, [string, string]> = {
  L1: ['L1 因子统计', 'L1 Factor Stats'],
  L1_RISK_CALIBRATION: ['L1 风险校准 (1h EVT)', 'L1 EVT Calibration'],
  L2: ['L2 假设成本探索', 'L2 Hypothetical Exploration'],
  L3: ['L3 正式回放（阻塞）', 'L3 Formal Replay (Blocked)'],
  INTRADAY_EXPLORATORY: ['日内探索基线', 'Intraday Baseline'],
};

export const DISCLOSURE_LABELS: Record<string, [string, string]> = {
  DISCLOSURE_SURVIVORSHIP_FIXED20: ['固定 20 币快照（存在幸存者偏差）', 'Fixed-20 Snapshot (Survivorship Disclosed)'],
  DISCLOSURE_L2_HYPOTHETICAL_COST_NON_PROMOTABLE: ['L2 假设成本探索（严禁晋级 L3 或实盘）', 'L2 Hypothetical Cost (No L3/Live Promotion)'],
  DISCLOSURE_BAR_CLOSE_PROXY: ['闭合 K 线近似执行（非实时盘口回执）', 'Bar-Close Proxy Execution'],
  DISCLOSURE_APPROVED_L2_FUNDING_PROXY: ['资金费缺口使用获准 L2 代理利率', 'Approved L2 Funding Proxy on Gaps'],
  DISCLOSURE_MINUTE_CVD_NO_INTRAMINUTE_ORDER: ['分钟级 CVD 聚合（无分钟内成交顺序）', 'Minute-Aggregated CVD (No Intra-Minute Order)'],
  DISCLOSURE_APPROX_VP_OHLCV_PROXIED: ['APPROX_VP（1m 典型价近似价值区）', 'APPROX_VP (1m Typical-Price Proxy)'],
  DISCLOSURE_L1_RISK_CALIBRATION_NO_ECONOMIC_CLAIMS: ['仅 1h 风险校准（不构成经济收益声明）', '1h Risk Calibration Only (No Economic Claims)'],
};

export const DATA_STATUS_TEXT: Record<string, { zh: string; en: string; tone: 'neutral' | 'warn' | 'down' }> = {
  READY: { zh: '本地数据就绪', en: 'Local Data Ready', tone: 'neutral' },
  RETAINED: { zh: '本地数据就绪', en: 'Local Data Ready', tone: 'neutral' },
  L2_READY_L3_BLOCKED: { zh: 'L2 数据就绪 · L3 阻塞', en: 'L2 Ready · L3 Blocked', tone: 'neutral' },
  L1_CALIB_READY_L2_READY_L3_BLOCKED: { zh: '1h 校准与 L2 就绪 · L3 阻塞', en: '1h Calib & L2 Ready · L3 Blocked', tone: 'neutral' },
  STATUS_UNVERIFIED_OFFLINE: { zh: '待后端核验（未连接）', en: 'Unverified (Backend Offline)', tone: 'warn' },
  BUDGET_FROZEN_READONLY: { zh: '研究额度已冻结 · 历史只读', en: 'Budget Frozen · Read-Only', tone: 'down' },
};

export const BUDGET_STATUS_TEXT = {
  unavailable: { zh: '未获取授权状态', en: 'Auth Status Unavailable' },
  unsigned: { zh: '待所有者签发', en: 'Awaiting Owner Signature' },
  active: { zh: '已签署生效', en: 'Signed & Active' },
  frozen: { zh: '研究额度硬冻结', en: 'Budget Hard Frozen' },
  revoked: { zh: '已撤销', en: 'Revoked' },
  expired: { zh: '已过期或失效', en: 'Expired or Invalid' },
  codeDrift: { zh: '代码指纹不匹配', en: 'Code Fingerprint Mismatch' },
  capExceeded: { zh: '超出全计划额度上限', en: 'Campaign Cap Exceeded' },
  invalidFile: { zh: '授权清单损坏', en: 'Invalid Grant File' },
  attestFail: { zh: '密钥验签未通过', en: 'Attestation Failed' },
} as const;

export const AUTH_REASONS = {
  unavailable: {
    zh: '尚未获取后端授权状态，禁止提交真实研究运行（fail-closed）。',
    en: 'Authorization state unavailable; cannot launch (fail-closed).',
  },
  frozen: {
    zh: '累计研究试次已触发硬冻结门禁（WORKBENCH_BUDGET_FROZEN），实际可执行额度为 0；新提案、dry-run、审批、试次领取及直接执行均受后端阻断，历史结果可读且草案编辑开放。',
    en: 'Campaign trial budget is formally hard-frozen (WORKBENCH_BUDGET_FROZEN); effective executable quota is 0. Propose, dry-run, approve, reserve, and execution are blocked server-side; historical results remain readable and draft editing stays available.',
  },
  l1Frozen: {
    zh: '当前研究预算处于硬冻结态（WORKBENCH_BUDGET_FROZEN），禁止借独立 L1 授权规避累计试次冻结。',
    en: 'Campaign budget is hard-frozen (WORKBENCH_BUDGET_FROZEN); independent L1 grants cannot bypass the cumulative trial freeze.',
  },
  evtFrozen: {
    zh: '当前研究预算处于硬冻结态（WORKBENCH_BUDGET_FROZEN），禁止借独立 EVT 授权规避累计试次冻结。',
    en: 'Campaign budget is hard-frozen (WORKBENCH_BUDGET_FROZEN); independent EVT grants cannot bypass the cumulative trial freeze.',
  },
  revoked: {
    zh: '研究授权清单已被撤销（REVOKED），禁止发起新运行。',
    en: 'Research grant has been revoked (REVOKED); launches blocked.',
  },
  expired: {
    zh: '研究授权清单已过期或超出有效范围，禁止发起新运行。',
    en: 'Research grant expired or invalid; launches blocked.',
  },
  codeDrift: {
    zh: '后端受保护研究代码指纹与签署授权不匹配（WORKBENCH_CODE_FINGERPRINT_MISMATCH），fail-closed 阻断。',
    en: 'Bound research code fingerprint mismatch (WORKBENCH_CODE_FINGERPRINT_MISMATCH); blocked fail-closed.',
  },
  l3Blocked: {
    zh: 'L3 正式经济回放需 17/17 外部历史证据全部绑定（当前缺 11 项），永久阻断。',
    en: 'L3 formal replay requires 17/17 external bindings (11 missing).',
  },
  l1Active: { zh: '独立 L1 因子统计授权有效', en: 'Independent L1 grant active' },
  l1Missing: {
    zh: 'L1 因子统计不可复用统一 L2 合同，需单独签署有效 L1 授权清单（docs/governance/cs_mapt_l1_owner.json）。',
    en: 'L1 factor statistics requires an independent active L1 owner manifest.',
  },
  evtActive: { zh: '独立 1h EVT 风险校准授权有效', en: 'Independent EVT calibration grant active' },
  evtMissing: {
    zh: '1h EVT 风险校准不可复用统一 L2 合同，需单独签署有效 EVT 校准授权（docs/governance/cs_mapt_evt_risk_owner.json）。',
    en: '1h EVT risk calibration requires an independent active EVT owner manifest.',
  },
  l2Unsigned: {
    zh: '尚未检测到经所有者带外密钥签名的统一 L2 研究授权清单，实际可执行额度为 0。',
    en: 'No active HMAC-verified unified L2 owner grant; executable trials = 0.',
  },
  l2Exhausted: {
    zh: '统一 L2 授权试次预算已耗尽（实际可执行额度为 0），不可继续发起新运行。',
    en: 'Unified L2 trial budget exhausted (0 executable trials remaining).',
  },
  l2Active: {
    zh: '统一 L2 授权有效，完成双确认审批后可提交单次运行。',
    en: 'Unified L2 grant active.',
  },
} as const;

export const COMPARE_CONTRACT_TEXT = {
  crossStrategy: { zh: '跨策略对比（策略算法体系不同）', en: 'Cross-strategy comparison (different engines)' },
  crossMode: { zh: '跨研究层级（L1 / L2 / L3 证据口径不同）', en: 'Cross-tier comparison (different evidence tiers)' },
  nonRealData: {
    zh: '包含合成工程验收或来源未验证实验，不具备正式历史收益排名资格',
    en: 'Includes synthetic engineering or unverified-provenance runs; formal economic ranking disabled',
  },
  fieldPrefix: { zh: '研究合同参数不一致：', en: 'Contract parameter mismatch: ' },
  fields: {
    'window.start_utc': ['回测起始日期', 'Start Date'],
    'window.end_utc': ['回测结束日期', 'End Date'],
    'universe.pool': ['资产池口径', 'Universe Pool'],
    'cost.scenario': ['执行成本情景', 'Cost Scenario'],
    'cost.taker_bps': ['Taker 手续费', 'Taker Fee'],
    'cost.slippage_bps': ['假设滑点', 'Slippage'],
    'cost.funding_mode': ['资金费处理口径', 'Funding Mode'],
    'capital.initial_usdt': ['初始研究资金', 'Initial Capital'],
  } as Record<string, [string, string]>,
} as const;

export const DATA_ORIGIN_TEXT: Record<
  string,
  { zh: string; en: string; descZh: string; descEn: string; tone: 'up' | 'warn' | 'down' | 'sim' | 'tide' | 'neutral' }
> = {
  REAL_HISTORICAL: {
    zh: '真实历史数据',
    en: 'Real Historical Data',
    descZh: '经 SHA256 清单核验的真实本地历史行情与资金费数据',
    descEn: 'SHA256-verified local historical market and funding data',
    tone: 'tide',
  },
  SYNTHETIC_ENGINEERING: {
    zh: '合成工程验收数据',
    en: 'Synthetic Engineering Test',
    descZh: '工程验收合成面板生成，仅验证引擎与交互链路，不具有策略收益评价意义',
    descEn: 'Generated from synthetic engineering panels for QA only; carries zero market return validity',
    tone: 'warn',
  },
  ARCHIVED_EVIDENCE: {
    zh: '历史归档证据',
    en: 'Archived Empirical Evidence',
    descZh: '只读历史正式实验归档，不可篡改、不可混用到新口径算法',
    descEn: 'Read-only archived empirical study; never mix into new runner definitions',
    tone: 'sim',
  },
  TEACHING_SCHEMATIC: {
    zh: '教学示意',
    en: 'Teaching Schematic',
    descZh: '机制结构示意图，与真实行情及交易信号严格隔离',
    descEn: 'Conceptual mechanism schematic strictly isolated from real market data',
    tone: 'neutral',
  },
  UNVERIFIED_PROVENANCE: {
    zh: '来源未验证',
    en: 'Unverified Provenance',
    descZh: '缺少可信数据来源证明，不得默认认定为真实历史研究结果',
    descEn: 'Missing verifiable data provenance; must not be treated as formal historical research',
    tone: 'down',
  },
  NOT_RUN: {
    zh: '未运行',
    en: 'Not Run',
    descZh: '尚未执行真实研究运行',
    descEn: 'No research run executed yet',
    tone: 'neutral',
  },
};

export const RUN_STATUS_TEXT: Record<string, { zh: string; en: string; tone: 'up' | 'down' | 'warn' | 'sim' | 'tide' | 'neutral' }> = {
  DONE: { zh: '已完成', en: 'Done', tone: 'up' },
  RUNNING: { zh: '运行中', en: 'Running', tone: 'tide' },
  QUEUED: { zh: '排队中', en: 'Queued', tone: 'sim' },
  FAILED: { zh: '已失败', en: 'Failed', tone: 'down' },
  PROPOSED: { zh: '待审批', en: 'Proposed', tone: 'warn' },
  PENDING: { zh: '待审批', en: 'Pending', tone: 'warn' },
  UNKNOWN: { zh: '未知', en: 'Unknown', tone: 'neutral' },
};

export interface HubDisplaySpec {
  cadenceZh: string;
  cadenceEn: string;
  typeZh: string;
  typeEn: string;
  mechanismZh: string;
  mechanismEn: string;
  evidenceBadgeZh: string;
  evidenceBadgeEn: string;
  evidenceTone: 'warn' | 'down' | 'tide' | 'sim' | 'neutral';
}

export const HUB_DISPLAY_SPECS: Record<string, HubDisplaySpec> = {
  divergence_reversal: {
    cadenceZh: '15m / 1h 日内',
    cadenceEn: '15m / 1h Intraday',
    typeZh: '保留基线',
    typeEn: 'Retained Baseline',
    mechanismZh: '多指标背离反转 · Phase 2–3 合同保护',
    mechanismEn: 'Multi-indicator divergence reversal · Phase 2-3 protected',
    evidenceBadgeZh: '历史保留 · 零退化',
    evidenceBadgeEn: 'Retained · Protected',
    evidenceTone: 'tide',
  },
  'CS-MAPT-CS': {
    cadenceZh: '1h / 日频轮动',
    cadenceEn: '1h / Daily Rotation',
    typeZh: '截面多因子',
    typeEn: 'Cross-Sectional',
    mechanismZh: 'F1–F8 截面动量 · 分位滞回选币 · L1/L2 隔离',
    mechanismEn: 'F1-F8 momentum · hysteresis selection · L1/L2 isolated',
    evidenceBadgeZh: 'L1 旧版 0/8 显著 · 新口径待验',
    evidenceBadgeEn: 'Archived L1 0/8 · Current Unverified',
    evidenceTone: 'warn',
  },
  'CS-MAPT-INTRA': {
    cadenceZh: '4h → 1h → 15m',
    cadenceEn: '4h -> 1h -> 15m',
    typeZh: '日内结构择时',
    typeEn: 'Intraday Timing',
    mechanismZh: '多周期因果时钟 · APPROX_VP · 波段状态机',
    mechanismEn: 'Multi-clock causal chain · APPROX_VP · structure state machine',
    evidenceBadgeZh: 'L2 数据就绪 · 待探索',
    evidenceBadgeEn: 'L2 Data Ready · Unrun',
    evidenceTone: 'sim',
  },
  'CS-MAPT-EVT': {
    cadenceZh: '1h 尾部 + 双 Alpha',
    cadenceEn: '1h Tail + Dual-Alpha',
    typeZh: '风控与融合',
    typeEn: 'Risk & Fusion',
    mechanismZh: '1h EWMA-EVT-GPD 校准 · 共享账户双账本净额',
    mechanismEn: '1h EWMA-EVT-GPD calibration · shared-account dual-ledger netting',
    evidenceBadgeZh: '1h EVT 20/20 显著 · L2 待验',
    evidenceBadgeEn: '1h EVT 20/20 · L2 Unrun',
    evidenceTone: 'tide',
  },
};

export const INTRA_VARIANTS = [
  {
    id: 'STRUCTURE',
    nameZh: '结构择时完整版 (STRUCTURE)',
    nameEn: 'Full Structure Timing (STRUCTURE)',
    descZh: '启用完整 4h 趋势 + 1h 动量 + 15m APPROX_VP + 波段状态机 + 动态止盈止损 + 虚拟连败过滤器。',
    descEn: 'Enables 4h trend + 1h momentum + 15m APPROX_VP + structure state machine + dynamic exits + virtual streak filter.',
    activeStages: ['4h', '1h', '15m_vp', 'state_machine', 'exit'],
  },
  {
    id: 'TSMOM',
    nameZh: '时序动量基线 (TSMOM)',
    nameEn: 'Time-Series Momentum (TSMOM)',
    descZh: '仅运行 4h/1h 方向信号与固定持仓周期退出，不调用 15m APPROX_VP 与波段回踩状态机。',
    descEn: 'Runs 4h/1h directional signal and fixed holding horizon exit only; skips 15m APPROX_VP and structure pullback.',
    activeStages: ['4h', '1h', 'holding'],
  },
  {
    id: 'CSMOM',
    nameZh: '日内截面动量基线 (CSMOM)',
    nameEn: 'Intraday Cross-Sectional (CSMOM)',
    descZh: '仅运行小时级截面排序与固定持仓周期退出，不调用 15m APPROX_VP 与波段结构状态机。',
    descEn: 'Runs hourly cross-sectional ranking and fixed holding horizon exit only; skips 4h trend and 15m structure.',
    activeStages: ['1h', 'holding'],
  },
] as const;
