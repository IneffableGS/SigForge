import crypto from 'node:crypto';

export const STRATEGY_SPEC_SCHEMA_VERSION = 'sigforge.strategy_spec.v1' as const;

export type StrategyArchetype = 'SINGLE_ASSET_RULES' | 'CROSS_SECTIONAL_PORTFOLIO';
export type StrategyCategory =
  | 'trend'
  | 'momentum'
  | 'mean_reversion'
  | 'stat_arb'
  | 'volatility'
  | 'multi_factor'
  | 'breakout';

export type SupportedTimeframe = '15m' | '1h' | '4h' | '1d';

export const TIMEFRAME_MINUTES: Record<SupportedTimeframe, number> = {
  '15m': 15,
  '1h': 60,
  '4h': 240,
  '1d': 1440,
};

export const SUPPORTED_TIMEFRAMES: readonly SupportedTimeframe[] = ['15m', '1h', '4h', '1d'];

export const SUPPORTED_SYMBOLS = [
  'BTCUSDT',
  'ETHUSDT',
  'SOLUSDT',
  'BNBUSDT',
  'XRPUSDT',
  'DOGEUSDT',
  'AVAXUSDT',
  'LINKUSDT',
  'ADAUSDT',
  'SUIUSDT',
  'NEARUSDT',
  'LTCUSDT',
] as const;

export type BuiltinField = 'close' | 'open' | 'high' | 'low' | 'volume' | 'funding_rate';

export type IndicatorKind =
  | 'sma'
  | 'ema'
  | 'rsi'
  | 'atr'
  | 'atr_pct'
  | 'rv_ann'
  | 'volume_ma'
  | 'volume_ratio'
  | 'donchian_high'
  | 'donchian_low'
  | 'bb_upper'
  | 'bb_mid'
  | 'bb_lower'
  | 'bb_zscore'
  | 'macd_line'
  | 'macd_signal'
  | 'macd_hist'
  | 'adx'
  | 'return_n'
  | 'zscore_close'
  | 'vwap_rolling'
  | 'funding_rate';

export type CrossSectionalFactorKind =
  | 'cs_return_zscore'
  | 'cs_momentum'
  | 'cs_trend_ema_ratio'
  | 'cs_realized_vol'
  | 'cs_funding_carry';

export type ComparatorOp = '>' | '>=' | '<' | '<=' | 'cross_above' | 'cross_below';

export interface IndicatorCatalogMeta {
  kind: IndicatorKind;
  labelZh: string;
  labelEn: string;
  category: 'trend' | 'momentum' | 'volatility' | 'volume' | 'derivatives';
  defaultParams: Record<string, number>;
  paramBounds: Record<string, { min: number; max: number; integer?: boolean; labelZh: string }>;
  warmupFn: (params: Record<string, number>) => number;
  unit: 'price' | 'pct' | 'ratio' | 'oscillator_0_100' | 'zscore' | 'volume' | 'rate';
}

export const INDICATOR_CATALOG: Record<IndicatorKind, IndicatorCatalogMeta> = {
  sma: {
    kind: 'sma',
    labelZh: '简单移动平均 (SMA)',
    labelEn: 'Simple Moving Average (SMA)',
    category: 'trend',
    defaultParams: { period: 20 },
    paramBounds: { period: { min: 2, max: 250, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(2, Number(p.period ?? 20)),
    unit: 'price',
  },
  ema: {
    kind: 'ema',
    labelZh: '指数移动平均 (EMA)',
    labelEn: 'Exponential Moving Average (EMA)',
    category: 'trend',
    defaultParams: { period: 20 },
    paramBounds: { period: { min: 2, max: 250, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(3, Number(p.period ?? 20) + 2),
    unit: 'price',
  },
  rsi: {
    kind: 'rsi',
    labelZh: '相对强弱指数 (RSI)',
    labelEn: 'Relative Strength Index (RSI)',
    category: 'momentum',
    defaultParams: { period: 14 },
    paramBounds: { period: { min: 2, max: 100, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(4, Number(p.period ?? 14) + 2),
    unit: 'oscillator_0_100',
  },
  atr: {
    kind: 'atr',
    labelZh: '平均真实波幅 (ATR)',
    labelEn: 'Average True Range (ATR)',
    category: 'volatility',
    defaultParams: { period: 14 },
    paramBounds: { period: { min: 2, max: 100, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(3, Number(p.period ?? 14) + 1),
    unit: 'price',
  },
  atr_pct: {
    kind: 'atr_pct',
    labelZh: 'ATR 百分比 (ATR/Close %)',
    labelEn: 'ATR Percent (ATR/Close %)',
    category: 'volatility',
    defaultParams: { period: 14 },
    paramBounds: { period: { min: 2, max: 100, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(3, Number(p.period ?? 14) + 1),
    unit: 'pct',
  },
  rv_ann: {
    kind: 'rv_ann',
    labelZh: '年化已实现波动率 (%)',
    labelEn: 'Annualized Realized Volatility (%)',
    category: 'volatility',
    defaultParams: { period: 24 },
    paramBounds: { period: { min: 5, max: 200, integer: true, labelZh: '窗口' } },
    warmupFn: p => Math.max(6, Number(p.period ?? 24) + 1),
    unit: 'pct',
  },
  volume_ma: {
    kind: 'volume_ma',
    labelZh: '成交量均线',
    labelEn: 'Volume Moving Average',
    category: 'volume',
    defaultParams: { period: 20 },
    paramBounds: { period: { min: 2, max: 200, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(2, Number(p.period ?? 20)),
    unit: 'volume',
  },
  volume_ratio: {
    kind: 'volume_ratio',
    labelZh: '量比 (Volume / Volume MA)',
    labelEn: 'Volume Ratio',
    category: 'volume',
    defaultParams: { period: 20 },
    paramBounds: { period: { min: 2, max: 200, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(2, Number(p.period ?? 20)),
    unit: 'ratio',
  },
  donchian_high: {
    kind: 'donchian_high',
    labelZh: '唐奇安通道上轨 (不含当根)',
    labelEn: 'Donchian Channel High (prior N bars)',
    category: 'trend',
    defaultParams: { period: 20 },
    paramBounds: { period: { min: 2, max: 200, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(3, Number(p.period ?? 20) + 1),
    unit: 'price',
  },
  donchian_low: {
    kind: 'donchian_low',
    labelZh: '唐奇安通道下轨 (不含当根)',
    labelEn: 'Donchian Channel Low (prior N bars)',
    category: 'trend',
    defaultParams: { period: 20 },
    paramBounds: { period: { min: 2, max: 200, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(3, Number(p.period ?? 20) + 1),
    unit: 'price',
  },
  bb_upper: {
    kind: 'bb_upper',
    labelZh: '布林带上轨',
    labelEn: 'Bollinger Upper Band',
    category: 'volatility',
    defaultParams: { period: 20, stdMult: 2 },
    paramBounds: {
      period: { min: 5, max: 200, integer: true, labelZh: '周期' },
      stdMult: { min: 0.5, max: 5, labelZh: '标准差倍数' },
    },
    warmupFn: p => Math.max(5, Number(p.period ?? 20)),
    unit: 'price',
  },
  bb_mid: {
    kind: 'bb_mid',
    labelZh: '布林带中轨',
    labelEn: 'Bollinger Middle Band',
    category: 'volatility',
    defaultParams: { period: 20 },
    paramBounds: { period: { min: 5, max: 200, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(5, Number(p.period ?? 20)),
    unit: 'price',
  },
  bb_lower: {
    kind: 'bb_lower',
    labelZh: '布林带下轨',
    labelEn: 'Bollinger Lower Band',
    category: 'volatility',
    defaultParams: { period: 20, stdMult: 2 },
    paramBounds: {
      period: { min: 5, max: 200, integer: true, labelZh: '周期' },
      stdMult: { min: 0.5, max: 5, labelZh: '标准差倍数' },
    },
    warmupFn: p => Math.max(5, Number(p.period ?? 20)),
    unit: 'price',
  },
  bb_zscore: {
    kind: 'bb_zscore',
    labelZh: '价格布林 Z-Score',
    labelEn: 'Price Bollinger Z-Score',
    category: 'momentum',
    defaultParams: { period: 20 },
    paramBounds: { period: { min: 5, max: 200, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(5, Number(p.period ?? 20)),
    unit: 'zscore',
  },
  macd_line: {
    kind: 'macd_line',
    labelZh: 'MACD 主线 (DIF)',
    labelEn: 'MACD Line (DIF)',
    category: 'momentum',
    defaultParams: { fast: 12, slow: 26, signal: 9 },
    paramBounds: {
      fast: { min: 2, max: 100, integer: true, labelZh: '快线' },
      slow: { min: 4, max: 200, integer: true, labelZh: '慢线' },
      signal: { min: 2, max: 60, integer: true, labelZh: '信号线' },
    },
    warmupFn: p => Math.max(26, Number(p.slow ?? 26) + Number(p.signal ?? 9)),
    unit: 'price',
  },
  macd_signal: {
    kind: 'macd_signal',
    labelZh: 'MACD 信号线 (DEA)',
    labelEn: 'MACD Signal Line (DEA)',
    category: 'momentum',
    defaultParams: { fast: 12, slow: 26, signal: 9 },
    paramBounds: {
      fast: { min: 2, max: 100, integer: true, labelZh: '快线' },
      slow: { min: 4, max: 200, integer: true, labelZh: '慢线' },
      signal: { min: 2, max: 60, integer: true, labelZh: '信号线' },
    },
    warmupFn: p => Math.max(26, Number(p.slow ?? 26) + Number(p.signal ?? 9)),
    unit: 'price',
  },
  macd_hist: {
    kind: 'macd_hist',
    labelZh: 'MACD 柱状差 (Histogram)',
    labelEn: 'MACD Histogram',
    category: 'momentum',
    defaultParams: { fast: 12, slow: 26, signal: 9 },
    paramBounds: {
      fast: { min: 2, max: 100, integer: true, labelZh: '快线' },
      slow: { min: 4, max: 200, integer: true, labelZh: '慢线' },
      signal: { min: 2, max: 60, integer: true, labelZh: '信号线' },
    },
    warmupFn: p => Math.max(26, Number(p.slow ?? 26) + Number(p.signal ?? 9)),
    unit: 'price',
  },
  adx: {
    kind: 'adx',
    labelZh: '平均趋向指标 (ADX)',
    labelEn: 'Average Directional Index (ADX)',
    category: 'trend',
    defaultParams: { period: 14 },
    paramBounds: { period: { min: 3, max: 80, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(14, Number(p.period ?? 14) * 2),
    unit: 'oscillator_0_100',
  },
  return_n: {
    kind: 'return_n',
    labelZh: 'N 周期收益率 (%)',
    labelEn: 'N-Bar Return (%)',
    category: 'momentum',
    defaultParams: { period: 24 },
    paramBounds: { period: { min: 1, max: 240, integer: true, labelZh: '回看期' } },
    warmupFn: p => Math.max(2, Number(p.period ?? 24) + 1),
    unit: 'pct',
  },
  zscore_close: {
    kind: 'zscore_close',
    labelZh: '收盘价滚动 Z-Score',
    labelEn: 'Close Rolling Z-Score',
    category: 'momentum',
    defaultParams: { period: 24 },
    paramBounds: { period: { min: 5, max: 200, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(5, Number(p.period ?? 24)),
    unit: 'zscore',
  },
  vwap_rolling: {
    kind: 'vwap_rolling',
    labelZh: '滚动成交量加权均价 (VWAP)',
    labelEn: 'Rolling VWAP',
    category: 'volume',
    defaultParams: { period: 24 },
    paramBounds: { period: { min: 2, max: 200, integer: true, labelZh: '周期' } },
    warmupFn: p => Math.max(2, Number(p.period ?? 24)),
    unit: 'price',
  },
  funding_rate: {
    kind: 'funding_rate',
    labelZh: '最近已结算资金费率 (%)',
    labelEn: 'Latest Settled Funding Rate (%)',
    category: 'derivatives',
    defaultParams: {},
    paramBounds: {},
    warmupFn: () => 1,
    unit: 'rate',
  },
};

export interface IndicatorDef {
  id: string;
  kind: IndicatorKind;
  params: Record<string, number>;
  timeframe?: SupportedTimeframe;
  sourceQuote?: string;
}

export type OperandRef =
  | { type: 'indicator'; id: string }
  | { type: 'field'; field: BuiltinField }
  | { type: 'constant'; value: number };

export interface ConditionClause {
  kind: 'clause';
  id: string;
  left: OperandRef;
  op: ComparatorOp;
  right: OperandRef;
  sourceQuote?: string;
  description?: string;
}

export interface ConditionGroup {
  kind: 'group';
  id: string;
  op: 'AND' | 'OR';
  children: ConditionNode[];
  sourceQuote?: string;
}

export type ConditionNode = ConditionClause | ConditionGroup;

export interface CrossSectionalFactorDef {
  id: string;
  kind: CrossSectionalFactorKind;
  weight: number; // positive = higher factor goes long; negative = mean-reversion / lower goes long
  lookbackBars: number;
  fastBars?: number;
  slowBars?: number;
  sourceQuote?: string;
}

export interface CrossSectionalConfig {
  mode: 'ZSCORE_MEAN_REVERSION' | 'MULTI_FACTOR_RANK';
  factors: CrossSectionalFactorDef[];
  zscoreEntryThreshold: number; // e.g. 2.0 for 2-sigma deviation
  zscoreExitThreshold: number; // e.g. 0.5
  topBottomFraction: number; // e.g. 0.25 (top 25% long, bottom 25% short)
  longShortMode: 'LONG_SHORT' | 'LONG_ONLY';
  rebalanceEveryBars: number;
  weighting: 'EQUAL' | 'INVERSE_VOL';
}

export interface PositionSizingConfig {
  mode: 'FIXED_FRACTION' | 'VOLATILITY_TARGET' | 'ATR_RISK_BUDGET';
  fixedFraction: number; // e.g. 0.5 (50% of equity per position)
  targetVolAnnPct: number; // e.g. 25% annual vol target
  volLookbackBars: number; // e.g. 24
  riskPerTradePct: number; // e.g. 1.5% equity risk per ATR stop
  atrPeriod: number; // e.g. 14
  maxPositionFraction: number; // e.g. 1.0 (100% notional / equity cap per symbol)
  sourceQuote?: string;
}

export interface RiskControlConfig {
  stopLossPct: number | null;
  stopLossAtrMult: number | null;
  takeProfitPct: number | null;
  takeProfitAtrMult: number | null;
  trailingStopPct: number | null;
  maxHoldingBars: number | null;
  cooldownBars: number;
  maxLeverage: number;
  maintenanceMarginRate: number; // default 0.005 (0.5%)
  maxDrawdownCircuitBreakerPct: number | null; // e.g. 20 (%)
  sourceQuote?: string;
}

export interface ExecutionConfig {
  signalTiming: 'ON_BAR_CLOSE';
  fillTiming: 'NEXT_BAR_OPEN';
  lookbackBars: number; // 200..720 closed bars fetched from Binance Futures
  commissionBpsPerSide: number; // e.g. 4 bps (Binance VIP0 taker)
  slippageBps: number; // e.g. 2 bps
  spreadBps: number; // e.g. 1 bp
  includeFunding: boolean;
  initialEquityUsdt: number;
}

export interface ExplicitAssumption {
  field: string;
  value: string;
  reasonZh: string;
  reasonEn: string;
}

export interface ClarificationQuestion {
  id: string;
  field: string;
  questionZh: string;
  questionEn: string;
  suggestions: string[];
}

export interface UnsupportedRequest {
  clause: string;
  reasonZh: string;
  reasonEn: string;
  blocking: boolean;
}

export interface StrategyProvenance {
  originalPrompt: string;
  intentSummaryZh: string;
  intentSummaryEn: string;
  hypothesisZh: string;
  hypothesisEn: string;
  explicitAssumptions: ExplicitAssumption[];
  clarificationQuestions: ClarificationQuestion[];
  unsupportedRequests: UnsupportedRequest[];
}

export interface StrategySpecV1 {
  schemaVersion: typeof STRATEGY_SPEC_SCHEMA_VERSION;
  id: string;
  name: string;
  category: StrategyCategory;
  archetype: StrategyArchetype;
  market: 'BINANCE_USDT_PERP';
  symbols: string[];
  timeframe: SupportedTimeframe;
  direction: 'LONG_ONLY' | 'SHORT_ONLY' | 'LONG_SHORT';
  indicators: IndicatorDef[];
  entryLong: ConditionNode | null;
  exitLong: ConditionNode | null;
  entryShort: ConditionNode | null;
  exitShort: ConditionNode | null;
  crossSectional: CrossSectionalConfig | null;
  sizing: PositionSizingConfig;
  risk: RiskControlConfig;
  execution: ExecutionConfig;
  provenance: StrategyProvenance;
}

export type ValidationSeverity = 'ERROR' | 'WARNING' | 'INFO';

export interface ValidationIssue {
  severity: ValidationSeverity;
  code: string;
  field: string;
  messageZh: string;
  messageEn: string;
  impactZh: string;
  suggestionZh: string;
}

export interface ValidationReport {
  valid: boolean;
  canBacktest: boolean;
  specHash: string;
  warmupBars: number;
  effectiveSampleBars: number;
  astDepth: number;
  clauseCount: number;
  lookaheadSafe: boolean;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
  infos: ValidationIssue[];
  summaryZh: string;
}

export interface SpecDiffEntry {
  path: string;
  labelZh: string;
  before: string;
  after: string;
}

// Complexity & safety ceilings
export const MAX_INDICATORS = 24;
export const MAX_AST_DEPTH = 5;
export const MAX_CLAUSES = 40;
export const MAX_SYMBOLS = 12;
export const MIN_LOOKBACK_BARS = 160;
export const MAX_LOOKBACK_BARS = 2400;

const VALID_OPS = new Set<ComparatorOp>(['>', '>=', '<', '<=', 'cross_above', 'cross_below']);
const VALID_FIELDS = new Set<BuiltinField>(['close', 'open', 'high', 'low', 'volume', 'funding_rate']);
const VALID_CS_FACTORS = new Set<CrossSectionalFactorKind>([
  'cs_return_zscore',
  'cs_momentum',
  'cs_trend_ema_ratio',
  'cs_realized_vol',
  'cs_funding_carry',
]);

export function computeSpecHash(spec: StrategySpecV1): string {
  // Hash only canonical executable semantics (excluding volatile id/name timestamps)
  const canonical = {
    schemaVersion: spec.schemaVersion,
    archetype: spec.archetype,
    market: spec.market,
    symbols: [...spec.symbols].sort(),
    timeframe: spec.timeframe,
    direction: spec.direction,
    indicators: spec.indicators,
    entryLong: spec.entryLong,
    exitLong: spec.exitLong,
    entryShort: spec.entryShort,
    exitShort: spec.exitShort,
    crossSectional: spec.crossSectional,
    sizing: spec.sizing,
    risk: spec.risk,
    execution: spec.execution,
  };
  return crypto.createHash('sha256').update(JSON.stringify(canonical)).digest('hex').slice(0, 16);
}

function measureAst(node: ConditionNode | null, depth = 1): { maxDepth: number; clauses: ConditionClause[] } {
  if (!node) return { maxDepth: 0, clauses: [] };
  if (node.kind === 'clause') return { maxDepth: depth, clauses: [node] };
  let maxDepth = depth;
  const clauses: ConditionClause[] = [];
  for (const child of node.children ?? []) {
    const sub = measureAst(child, depth + 1);
    if (sub.maxDepth > maxDepth) maxDepth = sub.maxDepth;
    clauses.push(...sub.clauses);
  }
  return { maxDepth, clauses };
}

function operandKey(op: OperandRef): string {
  if (op.type === 'indicator') return `ind:${op.id}`;
  if (op.type === 'field') return `fld:${op.field}`;
  return `const:${op.value}`;
}

function detectAndContradictions(node: ConditionNode | null): string[] {
  if (!node || node.kind !== 'group' || node.op !== 'AND') return [];
  const directClauses = node.children.filter((c): c is ConditionClause => c.kind === 'clause');
  const contradictions: string[] = [];

  for (let i = 0; i < directClauses.length; i++) {
    for (let j = i + 1; j < directClauses.length; j++) {
      const a = directClauses[i];
      const b = directClauses[j];
      const aL = operandKey(a.left);
      const aR = operandKey(a.right);
      const bL = operandKey(b.left);
      const bR = operandKey(b.right);

      // Direct opposite on same pair: X > Y AND X < Y
      if (aL === bL && aR === bR) {
        if ((a.op === '>' || a.op === '>=') && (b.op === '<' || b.op === '<=') && (a.op === '>' || b.op === '<')) {
          contradictions.push(`${aL} ${a.op} ${aR} 与 ${bL} ${b.op} ${bR} 互斥`);
        }
        if ((a.op === '<' || a.op === '<=') && (b.op === '>' || b.op === '>=') && (a.op === '<' || b.op === '>')) {
          contradictions.push(`${aL} ${a.op} ${aR} 与 ${bL} ${b.op} ${bR} 互斥`);
        }
        if (
          (a.op === 'cross_above' && b.op === 'cross_below') ||
          (a.op === 'cross_below' && b.op === 'cross_above')
        ) {
          contradictions.push(`${aL} 同时要求上穿与下穿 ${aR}`);
        }
      }

      // Constant range contradiction: X > 70 AND X < 30
      if (aL === bL && a.right.type === 'constant' && b.right.type === 'constant') {
        const av = a.right.value;
        const bv = b.right.value;
        if ((a.op === '>' || a.op === '>=') && (b.op === '<' || b.op === '<=') && av >= bv) {
          contradictions.push(`${aL} 同时要求 ${a.op} ${av} 且 ${b.op} ${bv}（无解区间）`);
        }
        if ((a.op === '<' || a.op === '<=') && (b.op === '>' || b.op === '>=') && bv >= av) {
          contradictions.push(`${aL} 同时要求 ${a.op} ${av} 且 ${b.op} ${bv}（无解区间）`);
        }
      }
    }
  }
  return contradictions;
}

export function estimateWarmupBars(spec: StrategySpecV1): number {
  const execMins = TIMEFRAME_MINUTES[spec.timeframe] ?? 60;
  let warmup = 10;

  for (const ind of spec.indicators) {
    const meta = INDICATOR_CATALOG[ind.kind];
    if (!meta) continue;
    const baseWarmup = meta.warmupFn(ind.params ?? {});
    const indTf = ind.timeframe ?? spec.timeframe;
    const tfRatio = Math.max(1, Math.ceil((TIMEFRAME_MINUTES[indTf] ?? execMins) / execMins));
    // Higher-timeframe series are independently fetched with their own pre-history on Binance,
    // so they only require alignment margin on the execution series rather than full baseWarmup * tfRatio.
    const effectiveIndWarmup = tfRatio > 1 ? Math.max(12, tfRatio * 4) : baseWarmup;
    warmup = Math.max(warmup, effectiveIndWarmup);
  }

  if (spec.sizing.mode === 'VOLATILITY_TARGET') {
    warmup = Math.max(warmup, (spec.sizing.volLookbackBars || 24) + 2);
  }
  if (spec.sizing.mode === 'ATR_RISK_BUDGET' || spec.risk.stopLossAtrMult || spec.risk.takeProfitAtrMult) {
    warmup = Math.max(warmup, (spec.sizing.atrPeriod || 14) + 2);
  }
  if (spec.archetype === 'CROSS_SECTIONAL_PORTFOLIO' && spec.crossSectional) {
    for (const f of spec.crossSectional.factors) {
      warmup = Math.max(warmup, (f.slowBars ?? f.lookbackBars ?? 24) + 2);
    }
  }
  return warmup;
}

export function validateStrategySpec(spec: StrategySpecV1): ValidationReport {
  const errors: ValidationIssue[] = [];
  const warnings: ValidationIssue[] = [];
  const infos: ValidationIssue[] = [];

  const addError = (code: string, field: string, messageZh: string, impactZh: string, suggestionZh: string, messageEn?: string) =>
    errors.push({ severity: 'ERROR', code, field, messageZh, messageEn: messageEn ?? messageZh, impactZh, suggestionZh });
  const addWarn = (code: string, field: string, messageZh: string, impactZh: string, suggestionZh: string, messageEn?: string) =>
    warnings.push({ severity: 'WARNING', code, field, messageZh, messageEn: messageEn ?? messageZh, impactZh, suggestionZh });
  const addInfo = (code: string, field: string, messageZh: string, impactZh: string, suggestionZh: string, messageEn?: string) =>
    infos.push({ severity: 'INFO', code, field, messageZh, messageEn: messageEn ?? messageZh, impactZh, suggestionZh });

  // 1. Schema version & basic fields
  if (spec.schemaVersion !== STRATEGY_SPEC_SCHEMA_VERSION) {
    addError('SCHEMA_VERSION_INVALID', 'schemaVersion', `策略规范版本不受支持：${String(spec.schemaVersion)}`, '引擎无法解析不兼容的规范版本。', `请使用 ${STRATEGY_SPEC_SCHEMA_VERSION}。`);
  }
  if (!SUPPORTED_TIMEFRAMES.includes(spec.timeframe)) {
    addError('TIMEFRAME_UNSUPPORTED', 'timeframe', `执行周期 ${String(spec.timeframe)} 不在支持白名单 (${SUPPORTED_TIMEFRAMES.join('/')}) 内。`, '无法拉取并对齐对应周期 K 线。', '请将周期改为 15m、1h、4h 或 1d。');
  }
  if (!Array.isArray(spec.symbols) || spec.symbols.length === 0) {
    addError('SYMBOLS_EMPTY', 'symbols', '未指定任何交易标的。', '回测无法加载行情数据。', '请至少选择一个 Binance USDⓈ-M 永续合约（如 BTCUSDT）。');
  } else {
    if (spec.symbols.length > MAX_SYMBOLS) {
      addError('SYMBOLS_CAP_EXCEEDED', 'symbols', `标的数 (${spec.symbols.length}) 超过单次回测上限 ${MAX_SYMBOLS}。`, '超过计算资源与 API 速率预算。', `请将标的数精简至 ${MAX_SYMBOLS} 个以内。`);
    }
    const invalidSyms = spec.symbols.filter(s => !/^[A-Z0-9]{4,20}$/.test(s) || !s.endsWith('USDT'));
    if (invalidSyms.length > 0) {
      addError('SYMBOL_INVALID', 'symbols', `非法或非 USDT 永续合约代码：${invalidSyms.join(', ')}`, '数据源仅支持 Binance USDⓈ-M 永续合约。', '请使用标准合约代码，如 BTCUSDT、ETHUSDT。');
    }
  }

  // 2. Blocking unsupported requests from NL parsing
  const blockingUnsupported = (spec.provenance?.unsupportedRequests ?? []).filter(u => u.blocking);
  for (const u of blockingUnsupported) {
    addError(
      'UNSUPPORTED_CAPABILITY_BLOCKING',
      'provenance.unsupportedRequests',
      `包含当前引擎不支持的核心需求：「${u.clause}」— ${u.reasonZh}`,
      '系统拒绝通过虚构指标或静默降级制造虚假回测结果。',
      '请移除不支持的数据源/逻辑，或改用白名单内的行情/资金费指标重新表述。',
    );
  }
  const nonBlockingUnsupported = (spec.provenance?.unsupportedRequests ?? []).filter(u => !u.blocking);
  for (const u of nonBlockingUnsupported) {
    addWarn(
      'UNSUPPORTED_CAPABILITY_OMITTED',
      'provenance.unsupportedRequests',
      `已忽略不支持的附加要求：「${u.clause}」— ${u.reasonZh}`,
      '当前生成规则未包含该附加项，回测结果仅反映已实现部分。',
      '确认是否接受按当前支持子集进行研究验证。',
    );
  }

  // 3. Lookahead / execution timing audit
  let lookaheadSafe = true;
  if (spec.execution.signalTiming !== 'ON_BAR_CLOSE' || spec.execution.fillTiming !== 'NEXT_BAR_OPEN') {
    lookaheadSafe = false;
    addError(
      'LOOKAHEAD_EXECUTION_TIMING',
      'execution',
      '信号确认或成交时点存在前视偏差风险（必须严格满足 ON_BAR_CLOSE → NEXT_BAR_OPEN）。',
      '同根 K 线收盘价判定并以同根收盘价成交会引入严重未来函数偏差。',
      '请锁定 signalTiming=ON_BAR_CLOSE 与 fillTiming=NEXT_BAR_OPEN。',
    );
  }

  // 4. Indicators & multi-timeframe causal alignment
  const indicatorIds = new Set<string>();
  const execMinutes = TIMEFRAME_MINUTES[spec.timeframe] ?? 60;
  if (spec.indicators.length > MAX_INDICATORS) {
    addError('INDICATOR_CAP_EXCEEDED', 'indicators', `指标数 (${spec.indicators.length}) 超过上限 ${MAX_INDICATORS}。`, '可能导致过拟合与计算超时。', `请将指标数量控制在 ${MAX_INDICATORS} 个以内。`);
  }

  for (const ind of spec.indicators) {
    if (!ind.id || !/^[a-zA-Z_][a-zA-Z0-9_]{0,31}$/.test(ind.id)) {
      addError('INDICATOR_ID_INVALID', `indicators.${ind.id}`, `指标标识符不合法：${ind.id}`, '表达式无法安全引用该指标。', '请使用字母开头的下划线命名，如 ema_fast。');
    } else if (indicatorIds.has(ind.id)) {
      addError('INDICATOR_ID_DUPLICATE', `indicators.${ind.id}`, `指标标识符重复：${ind.id}`, '规则引用将产生歧义。', '请确保每个指标 id 唯一。');
    }
    indicatorIds.add(ind.id);

    const meta = INDICATOR_CATALOG[ind.kind];
    if (!meta) {
      addError('INDICATOR_UNKNOWN', `indicators.${ind.id}`, `未知指标类型：${String(ind.kind)}（不在白名单中）`, '系统禁止执行未注册的指标算子。', '请从白名单指标库中选择合法指标。');
      continue;
    }

    if (ind.timeframe && !SUPPORTED_TIMEFRAMES.includes(ind.timeframe)) {
      addError('INDICATOR_TIMEFRAME_INVALID', `indicators.${ind.id}.timeframe`, `指标 ${ind.id} 的周期 ${String(ind.timeframe)} 不受支持。`, '无法拉取多周期数据。', '请使用 15m/1h/4h/1d。');
    } else if (ind.timeframe && TIMEFRAME_MINUTES[ind.timeframe] < execMinutes) {
      lookaheadSafe = false;
      addError(
        'SUB_TIMEFRAME_LOOKAHEAD_RISK',
        `indicators.${ind.id}.timeframe`,
        `指标 ${ind.id} 的周期 (${ind.timeframe}) 短于策略执行周期 (${spec.timeframe})。`,
        '在粗周期回测中引用细周期会产生 K 线内部路径不可知与前视风险。',
        `请将策略执行周期降为 ${ind.timeframe}，或将指标周期设为 >= ${spec.timeframe}。`,
      );
    }

    // Parameter bounds check
    for (const [pKey, bound] of Object.entries(meta.paramBounds)) {
      const val = ind.params?.[pKey];
      if (typeof val !== 'number' || !Number.isFinite(val)) {
        addError('PARAM_MISSING', `indicators.${ind.id}.params.${pKey}`, `指标 ${ind.id} 缺少有效数值参数 ${pKey}。`, '无法计算指标序列。', `请为 ${pKey} 设置 [${bound.min}, ${bound.max}] 范围内的数值。`);
      } else if (val < bound.min || val > bound.max) {
        addError('PARAM_OUT_OF_RANGE', `indicators.${ind.id}.params.${pKey}`, `指标 ${ind.id} 参数 ${pKey}=${val} 超出合法区间 [${bound.min}, ${bound.max}]。`, '参数越界会导致数值失真或样本耗尽。', `请将 ${pKey} 调整至 [${bound.min}, ${bound.max}]。`);
      } else if (bound.integer && !Number.isInteger(val)) {
        addWarn('PARAM_NON_INTEGER', `indicators.${ind.id}.params.${pKey}`, `指标 ${ind.id} 参数 ${pKey}=${val} 非整数，计算时将向下取整。`, '实际计算周期可能与预期略有偏差。', '建议填写整数周期。');
      }
    }
    if ((ind.kind === 'macd_line' || ind.kind === 'macd_signal' || ind.kind === 'macd_hist') && (ind.params.fast ?? 12) >= (ind.params.slow ?? 26)) {
      addError('MACD_FAST_GE_SLOW', `indicators.${ind.id}`, `MACD 快线周期 (${ind.params.fast}) 必须严格小于慢线周期 (${ind.params.slow})。`, '快慢线倒挂会导致 MACD 方向反转。', '请确保 fast < slow（如 12 < 26）。');
    }
  }

  // 5. Archetype-specific rule checks
  let maxDepth = 0;
  let totalClauses = 0;

  const inspectTree = (node: ConditionNode | null, field: string) => {
    if (!node) return;
    const { maxDepth: d, clauses } = measureAst(node);
    if (d > maxDepth) maxDepth = d;
    totalClauses += clauses.length;

    if (d > MAX_AST_DEPTH) {
      addError('AST_DEPTH_EXCEEDED', field, `条件嵌套深度 (${d}) 超过安全上限 ${MAX_AST_DEPTH}。`, '过深逻辑树难以解释且极易过拟合。', `请将嵌套深度简化至 ${MAX_AST_DEPTH} 层以内。`);
    }
    const contradictions = detectAndContradictions(node);
    for (const c of contradictions) {
      addError('LOGIC_CONTRADICTION', field, `检测到逻辑冲突：${c}。`, '该条件组合永远无法同时满足，策略将零成交。', '请检查并修正冲突的比较条件或将 AND 改为 OR。');
    }
    for (const clause of clauses) {
      if (!VALID_OPS.has(clause.op)) {
        addError('OP_UNSUPPORTED', `${field}.${clause.id}`, `非法比较运算符：${String(clause.op)}`, '不在白名单算子内。', '请使用 >、>=、<、<=、cross_above 或 cross_below。');
      }
      for (const side of [clause.left, clause.right]) {
        if (side.type === 'indicator' && !indicatorIds.has(side.id)) {
          addError('INDICATOR_REF_UNDEFINED', `${field}.${clause.id}`, `条件引用了未定义的指标「${side.id}」。`, '回测执行器无法解析该引用。', `请在指标列表中添加 ${side.id} 或更正引用名。`);
        }
        if (side.type === 'field' && !VALID_FIELDS.has(side.field)) {
          addError('FIELD_REF_UNDEFINED', `${field}.${clause.id}`, `条件引用了不支持的行情字段「${String(side.field)}」。`, '引擎仅支持已收盘 OHLCV 与已结算资金费。', '请改用 close/open/high/low/volume/funding_rate。');
        }
        if (side.type === 'constant' && !Number.isFinite(side.value)) {
          addError('CONSTANT_INVALID', `${field}.${clause.id}`, '条件包含非有限常数 (NaN/Infinity)。', '无法完成比较运算。', '请输入有效有限数值。');
        }
      }
      if (clause.left.type === 'constant' && clause.right.type === 'constant') {
        addWarn('CONSTANT_VS_CONSTANT', `${field}.${clause.id}`, '条件两侧均为常量，结果恒定不变。', '该子句不随市场变化，可能是误配置。', '请将至少一侧改为指标或行情字段。');
      }
      // RSI unit sanity check
      if (clause.left.type === 'indicator' && clause.right.type === 'constant') {
        const leftId = clause.left.id;
        if (
          spec.indicators.find(i => i.id === leftId)?.kind === 'rsi' &&
          (clause.right.value < 0 || clause.right.value > 100)
        ) {
          addError('RSI_THRESHOLD_OUT_OF_RANGE', `${field}.${clause.id}`, `RSI 取值范围恒为 [0, 100]，阈值 ${clause.right.value} 永远不可达。`, '该条件将永真或永假。', '请将 RSI 阈值设在 0 至 100 之间（常见 30 / 70）。');
        }
      }
    }
  };

  if (spec.archetype === 'SINGLE_ASSET_RULES') {
    inspectTree(spec.entryLong, 'entryLong');
    inspectTree(spec.exitLong, 'exitLong');
    inspectTree(spec.entryShort, 'entryShort');
    inspectTree(spec.exitShort, 'exitShort');

    if (totalClauses > MAX_CLAUSES) {
      addError('CLAUSE_CAP_EXCEEDED', 'rules', `条件子句总数 (${totalClauses}) 超过上限 ${MAX_CLAUSES}。`, '规则过度复杂，高概率过拟合。', `请精简至 ${MAX_CLAUSES} 条子句以内。`);
    }

    const hasRiskExit =
      spec.risk.stopLossPct !== null ||
      spec.risk.stopLossAtrMult !== null ||
      spec.risk.takeProfitPct !== null ||
      spec.risk.takeProfitAtrMult !== null ||
      spec.risk.trailingStopPct !== null ||
      spec.risk.maxHoldingBars !== null;

    if (spec.direction !== 'SHORT_ONLY' && !spec.entryLong) {
      addError('MISSING_LONG_ENTRY', 'entryLong', '策略包含做多方向，但未定义做多入场条件。', '做多方向无法开仓。', '请补充做多入场规则，或将方向切换为仅做空。');
    }
    if (spec.direction !== 'LONG_ONLY' && !spec.entryShort) {
      addError('MISSING_SHORT_ENTRY', 'entryShort', '策略包含做空方向，但未定义做空入场条件。', '做空方向无法开仓。', '请补充做空入场规则，或将方向切换为仅做多。');
    }
    if (spec.entryLong && !spec.exitLong && !hasRiskExit && !spec.entryShort) {
      addError(
        'UNEXITABLE_LONG_POSITION',
        'exitLong',
        '做多规则既无信号退出条件，也未设置止损/止盈/移动止盈/最大持仓周期。',
        '开仓后将永远无法平仓（退化为死拿），回测失去风控意义。',
        '请补充 exitLong 条件，或配置止损/止盈/最大持仓 K 线数。',
      );
    }
    if (spec.entryShort && !spec.exitShort && !hasRiskExit && !spec.entryLong) {
      addError(
        'UNEXITABLE_SHORT_POSITION',
        'exitShort',
        '做空规则既无信号退出条件，也未设置止损/止盈/移动止盈/最大持仓周期。',
        '空单开仓后永远无法平仓。',
        '请补充 exitShort 条件或配置风控退出规则。',
      );
    }
    // Check identical entry & exit
    if (spec.entryLong && spec.exitLong && JSON.stringify(spec.entryLong) === JSON.stringify(spec.exitLong)) {
      addError('IDENTICAL_ENTRY_EXIT', 'exitLong', '做多入场条件与做多退出条件完全一致。', '同根 K 线同时触发开仓与平仓逻辑冲突。', '请修改退出条件使其与入场条件区分。');
    }
  } else {
    // CROSS_SECTIONAL_PORTFOLIO checks
    if (!spec.crossSectional) {
      addError('MISSING_CS_CONFIG', 'crossSectional', '横截面组合策略缺少 crossSectional 因子配置。', '组合构建引擎无法排序选币。', '请至少定义一个横截面因子。');
    } else {
      if (spec.symbols.length < 4) {
        addError('CS_UNIVERSE_TOO_SMALL', 'symbols', `横截面组合至少需要 4 个合约标的（当前 ${spec.symbols.length} 个）。`, '横截面均值与标准差在标的过少时极不稳定。', '请扩展至 6–10 个主流永续合约（如 BTC/ETH/SOL/BNB/XRP/DOGE/AVAX/LINK）。');
      }
      if (!spec.crossSectional.factors || spec.crossSectional.factors.length === 0) {
        addError('CS_FACTORS_EMPTY', 'crossSectional.factors', '横截面因子列表为空。', '无法计算资产横截面综合得分。', '请添加至少一个白名单横截面因子。');
      } else {
        let totalAbsW = 0;
        for (const f of spec.crossSectional.factors) {
          if (!VALID_CS_FACTORS.has(f.kind)) {
            addError('CS_FACTOR_UNKNOWN', `crossSectional.factors.${f.id}`, `未知横截面因子：${String(f.kind)}`, '不在白名单内。', '请使用 cs_return_zscore / cs_momentum / cs_trend_ema_ratio / cs_realized_vol / cs_funding_carry。');
          }
          if (f.lookbackBars < 2 || f.lookbackBars > 240) {
            addError('CS_LOOKBACK_INVALID', `crossSectional.factors.${f.id}`, `因子 ${f.id} 回看周期 ${f.lookbackBars} 超出 [2, 240]。`, '无法对齐历史窗口。', '请将回看周期设为 2 至 240 根 K 线。');
          }
          totalAbsW += Math.abs(f.weight || 0);
        }
        if (totalAbsW < 1e-6) {
          addError('CS_WEIGHTS_ZERO', 'crossSectional.factors', '所有横截面因子权重均为 0。', '综合得分恒为 0，组合无法生成仓位。', '请为至少一个因子配置非零权重。');
        }
      }
      if (spec.crossSectional.mode === 'ZSCORE_MEAN_REVERSION' && spec.crossSectional.zscoreEntryThreshold <= 0.3) {
        addWarn('CS_ZSCORE_LOW', 'crossSectional.zscoreEntryThreshold', `均值回归 Z-Score 阈值 (${spec.crossSectional.zscoreEntryThreshold}) 过低。`, '将导致高频噪声换手与过高手续费损耗。', '建议设为 1.2–2.5 倍标准差。');
      }
      if (spec.crossSectional.rebalanceEveryBars < 1 || spec.crossSectional.rebalanceEveryBars > 168) {
        addError('CS_REBALANCE_INVALID', 'crossSectional.rebalanceEveryBars', `调仓周期 ${spec.crossSectional.rebalanceEveryBars} 超出 [1, 168] 根 K 线范围。`, '调仓周期非法。', '请设为 1 至 168。');
      }
    }
  }

  // 6. Warmup & sample sufficiency
  const warmupBars = estimateWarmupBars(spec);
  const lookbackBars = spec.execution.lookbackBars;
  if (lookbackBars < MIN_LOOKBACK_BARS || lookbackBars > MAX_LOOKBACK_BARS) {
    addError('LOOKBACK_OUT_OF_RANGE', 'execution.lookbackBars', `回测 K 线数 (${lookbackBars}) 超出允许区间 [${MIN_LOOKBACK_BARS}, ${MAX_LOOKBACK_BARS}]。`, '样本过短无统计意义，过长会触发接口速率限制。', `请设置在 ${MIN_LOOKBACK_BARS} 至 ${MAX_LOOKBACK_BARS} 根之间。`);
  }
  const effectiveSampleBars = Math.max(0, lookbackBars - warmupBars);
  if (warmupBars >= lookbackBars * 0.55) {
    addError(
      'WARMUP_EXCEEDS_SAMPLE',
      'indicators',
      `指标预热期需要 ${warmupBars} 根 K 线，占总样本 (${lookbackBars}) 超过 55%，有效回测区间仅剩 ${effectiveSampleBars} 根。`,
      '有效样本严重不足，回测统计结论不可靠。',
      '请缩短最长指标周期、降低多周期倍数或增大回测样本窗口。',
    );
  } else if (effectiveSampleBars < 160) {
    addWarn(
      'SAMPLE_SHORT',
      'execution.lookbackBars',
      `扣除 ${warmupBars} 根预热期后，有效回测样本为 ${effectiveSampleBars} 根 K 线（建议 >= 200）。`,
      '小样本回测的 Sharpe 与胜率方差较大，极易受单段行情影响。',
      '建议将回测样本拉长至 500–720 根 K 线或结合 Walk-Forward 评估。',
    );
  }

  // 7. Risk, leverage & cost checks
  if (spec.risk.maxLeverage <= 0 || spec.risk.maxLeverage > 10) {
    addError('LEVERAGE_OUT_OF_BOUNDS', 'risk.maxLeverage', `最大杠杆上限 (${spec.risk.maxLeverage}x) 超出研究安全区间 (0, 10]。`, '过高杠杆会显著放大强平与尾部破产风险。', '请将 maxLeverage 限制在 1x 至 10x 之间（建议 1x–3x）。');
  } else if (spec.risk.maxLeverage > 5) {
    addWarn('LEVERAGE_HIGH', 'risk.maxLeverage', `当前最大杠杆为 ${spec.risk.maxLeverage}x，永续合约高杠杆下易触发维持保证金强平。`, '剧烈插针可能导致账户爆仓。', '建议先在 1x–3x 杠杆下验证策略本体 Alpha。');
  }
  if (spec.risk.stopLossPct !== null && (spec.risk.stopLossPct <= 0 || spec.risk.stopLossPct > 50)) {
    addError('STOPLOSS_INVALID', 'risk.stopLossPct', `百分比止损 (${spec.risk.stopLossPct}%) 超出 (0, 50] 范围。`, '风控参数非法。', '请设在 0.5% 至 25% 之间。');
  }
  if (spec.risk.takeProfitPct !== null && (spec.risk.takeProfitPct <= 0 || spec.risk.takeProfitPct > 200)) {
    addError('TAKEPROFIT_INVALID', 'risk.takeProfitPct', `百分比止盈 (${spec.risk.takeProfitPct}%) 超出 (0, 200] 范围。`, '风控参数非法。', '请设在 1% 至 100% 之间。');
  }
  if (spec.execution.commissionBpsPerSide < 0 || spec.execution.slippageBps < 0 || spec.execution.spreadBps < 0) {
    addError('COST_NEGATIVE', 'execution', '手续费、滑点或价差成本不能为负。', '负交易成本会伪造虚假盈利。', '请设置非负交易成本假设。');
  } else if (spec.execution.commissionBpsPerSide + spec.execution.slippageBps === 0) {
    addWarn('ZERO_COST_UNREALISTIC', 'execution', '当前手续费与滑点均为 0 bps，属于理想化无摩擦假设。', '实盘中手续费与滑点可能吞噬高频策略全部收益。', '建议至少采用 Binance 永续 Taker 4 bps + 滑点 2 bps。');
  }
  if (spec.execution.initialEquityUsdt < 100 || spec.execution.initialEquityUsdt > 100_000_000) {
    addError('EQUITY_INVALID', 'execution.initialEquityUsdt', `初始资金 (${spec.execution.initialEquityUsdt} USDT) 超出合理范围。`, '无法正常模拟保证金与仓位。', '请设为 1,000–1,000,000 USDT。');
  }

  // 8. Informational notes (explicit assumptions & offline research boundary)
  if (spec.provenance.explicitAssumptions.length > 0) {
    addInfo(
      'EXPLICIT_ASSUMPTIONS_APPLIED',
      'provenance.explicitAssumptions',
      `策略包含 ${spec.provenance.explicitAssumptions.length} 项未在自然语言中写明的默认研究假设，已在界面显式列示。`,
      '请确认这些默认假设符合你的研究意图，可随时直接编辑修改。',
      '核对默认参数并在需要时调整。',
    );
  }
  if (spec.execution.includeFunding) {
    addInfo(
      'FUNDING_REAL_SETTLED',
      'execution.includeFunding',
      '已启用 Binance 历史真实已结算资金费率（按动态结算周期严格对齐持仓时间窗口计提）。',
      '缺失的资金费率不会静默按 0 替代，而是精确统计缺口并在覆盖率不足时自动降级或阻断资格判定。',
      '可在结果面板核查资金费状态、覆盖率、缺口次数与净资金费贡献。',
    );
  }
  addInfo(
    'OFFLINE_RESEARCH_ONLY',
    'governance',
    '当前构建与回测运行于严格离线研究模式，不连接实盘 OMS，绝不向交易所发送真实订单。',
    '符合 SigForge 研究与生产隔离铁律。',
    '历史回测表现不代表未来盈利能力，验证通过后仍需走正式样本外保留检验与人工审批。',
  );

  const valid = errors.length === 0;
  const specHash = computeSpecHash(spec);
  const summaryZh = valid
    ? `通过校验（${warnings.length} 项警告，${infos.length} 项提示）· 预热 ${warmupBars} 根 · 有效样本 ${effectiveSampleBars} 根 · 零前视偏差锁定`
    : `未通过校验：存在 ${errors.length} 项阻断错误（必须修复后方可进入回测）`;

  return {
    valid,
    canBacktest: valid,
    specHash,
    warmupBars,
    effectiveSampleBars,
    astDepth: maxDepth,
    clauseCount: totalClauses,
    lookaheadSafe,
    errors,
    warnings,
    infos,
    summaryZh,
  };
}

export function computeSpecDiff(prev: StrategySpecV1 | null, next: StrategySpecV1): SpecDiffEntry[] {
  if (!prev) return [];
  const diffs: SpecDiffEntry[] = [];
  const cmp = (path: string, labelZh: string, a: unknown, b: unknown) => {
    const sa = JSON.stringify(a);
    const sb = JSON.stringify(b);
    if (sa !== sb) {
      diffs.push({ path, labelZh, before: sa, after: sb });
    }
  };
  cmp('name', '策略名称', prev.name, next.name);
  cmp('archetype', '策略架构', prev.archetype, next.archetype);
  cmp('symbols', '交易标的', prev.symbols, next.symbols);
  cmp('timeframe', '执行周期', prev.timeframe, next.timeframe);
  cmp('direction', '持仓方向', prev.direction, next.direction);
  cmp('indicators', '指标定义', prev.indicators, next.indicators);
  cmp('entryLong', '做多入场规则', prev.entryLong, next.entryLong);
  cmp('exitLong', '做多退出规则', prev.exitLong, next.exitLong);
  cmp('entryShort', '做空入场规则', prev.entryShort, next.entryShort);
  cmp('exitShort', '做空退出规则', prev.exitShort, next.exitShort);
  cmp('crossSectional', '横截面因子与组合规则', prev.crossSectional, next.crossSectional);

  // Granular sizing, risk & execution diffs for clear auditability
  const sizingLabels: Record<string, string> = {
    mode: '仓位模式',
    fixedFraction: '固定仓位比例',
    targetVolAnnPct: '目标年化波动率 (%)',
    riskPerTradePct: '单笔净值风险 (%)',
    maxPositionFraction: '单标的最大仓位倍数',
  };
  for (const [k, label] of Object.entries(sizingLabels)) {
    cmp(`sizing.${k}`, label, (prev.sizing as unknown as Record<string, unknown>)[k], (next.sizing as unknown as Record<string, unknown>)[k]);
  }

  const riskLabels: Record<string, string> = {
    stopLossPct: '固定止损 (%)',
    stopLossAtrMult: 'ATR 止损倍数',
    takeProfitPct: '固定止盈 (%)',
    takeProfitAtrMult: 'ATR 止盈倍数',
    trailingStopPct: '移动止损 (%)',
    maxHoldingBars: '最大持仓 K 线数',
    cooldownBars: '交易冷却期 (Bars)',
    maxLeverage: '最大杠杆上限 (x)',
    maxDrawdownCircuitBreakerPct: '最大回撤熔断 (%)',
  };
  for (const [k, label] of Object.entries(riskLabels)) {
    cmp(`risk.${k}`, label, (prev.risk as unknown as Record<string, unknown>)[k], (next.risk as unknown as Record<string, unknown>)[k]);
  }

  const execLabels: Record<string, string> = {
    lookbackBars: '回测历史样本 K 线数',
    commissionBpsPerSide: '单边手续费 (bps)',
    slippageBps: '单边滑点 (bps)',
    spreadBps: '价差 (bps)',
    includeFunding: '计入资金费率',
    initialEquityUsdt: '初始净值 (USDT)',
  };
  for (const [k, label] of Object.entries(execLabels)) {
    cmp(`execution.${k}`, label, (prev.execution as unknown as Record<string, unknown>)[k], (next.execution as unknown as Record<string, unknown>)[k]);
  }

  return diffs;
}

export function summarizeConditionNode(node: ConditionNode | null): string {
  if (!node) return '--';
  if (node.kind === 'clause') {
    const fmtOp = (o: OperandRef) =>
      o.type === 'indicator' ? o.id : o.type === 'field' ? o.field : String(o.value);
    return `${fmtOp(node.left)} ${node.op} ${fmtOp(node.right)}`;
  }
  const inner = node.children.map(c => summarizeConditionNode(c)).join(` ${node.op} `);
  return node.children.length > 1 ? `(${inner})` : inner;
}
