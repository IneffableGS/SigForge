import crypto from 'node:crypto';
import {
  fetchBinanceKlinesPaginated,
  fetchFundingHistoryRange,
  loadUniverseCatalog,
  type FundingHistoryPoint,
  type RawBinanceKline,
} from './binanceMarketData';
import {
  barsPerYearForInterval,
  computeDeflatedSharpeRatio,
  computeNeweyWestHac,
  computeStationaryBlockBootstrap,
  type ExecutionFidelityTier,
  type PitUniverseStatus,
  type QualificationBreakdown,
  type WalkForwardEvaluationMode,
} from './researchContracts';
import {
  computeSpecHash,
  estimateWarmupBars,
  TIMEFRAME_MINUTES,
  validateStrategySpec,
  type ConditionNode,
  type IndicatorDef,
  type OperandRef,
  type StrategySpecV1,
  type SupportedTimeframe,
} from './strategySpecDsl';

export const BACKTEST_ENGINE_VERSION = 'sigforge.backtest_engine.v2.1' as const;
export const COST_MODEL_VERSION = 'binance_usdm_taker_slip_spread_funding.v2' as const;
export const LIQUIDATION_CLEARANCE_FEE_BPS = 50; // 0.50% explicit Binance-style liquidation clearance fee
export const DEFAULT_MIN_NOTIONAL_USDT = 5;

export interface BacktestTradeRecord {
  id: string;
  symbol: string;
  side: 'LONG' | 'SHORT';
  entryTime: number;
  exitTime: number;
  entryPrice: number;
  exitPrice: number;
  triggerPrice?: number | null;
  rawFillPrice?: number;
  qty: number;
  notionalUsdt: number;
  grossPnlUsdt: number;
  feeUsdt: number;
  slippageUsdt: number;
  fundingUsdt: number;
  liquidationFeeUsdt?: number;
  netPnlUsdt: number;
  returnPct: number;
  holdingBars: number;
  exitReason:
    | 'SIGNAL'
    | 'STOP_LOSS'
    | 'TAKE_PROFIT'
    | 'TRAILING_STOP'
    | 'MAX_HOLDING'
    | 'LIQUIDATION'
    | 'REBALANCE'
    | 'END_OF_SAMPLE';
}

export interface RejectedOrderRecord {
  ts: number;
  symbol: string;
  side: 'LONG' | 'SHORT' | 'EXIT';
  reason: 'ZERO_VOLUME_BAR' | 'BELOW_MIN_NOTIONAL' | 'INVALID_PRICE' | 'INSUFFICIENT_EQUITY' | 'EXCEEDS_QTY_STEP';
  fillRejectionStage?: 'PRE_TRADE_CONSTRAINT' | 'EXECUTION_BAR_NO_TRADE_ACTIVITY';
  detail: string;
}

export interface EquityPoint {
  ts: number;
  equity: number;
  returnPct: number;
  benchmarkReturnPct: number;
  /** Non-positive drawdown percentage (0 at peak, e.g. -12.34 at 12.34% below peak). */
  drawdownPct: number;
  leverage: number;
  cost15xReturnPct?: number;
  cost2xReturnPct?: number;
}

export interface CoreBacktestMetrics {
  initialEquityUsdt: number;
  finalEquityUsdt: number;
  totalReturnPct: number;
  annualizedReturnPct: number;
  cagrPct: number | null;
  benchmarkReturnPct: number;
  excessReturnPct: number;
  /** Positive drawdown magnitude (e.g. 12.34 means -12.34% peak-to-trough). */
  maxDrawdownPct: number;
  maxDrawdownDurationBars: number;
  annualizedVolPct: number;
  downsideVolPct: number;
  sharpe: number;
  sortino: number;
  calmar: number;
  tradeCount: number;
  winRatePct: number;
  payoffRatio: number | null;
  profitFactor: number | null;
  expectancyUsdt: number;
  avgHoldingBars: number;
  turnoverRatio: number;
  avgLeverage: number;
  maxLeverageUsed: number;
  capitalUtilizationPct: number;
  totalGrossPnlUsdt: number;
  totalFeeUsdt: number;
  totalSlippageUsdt: number;
  liquidationFeeUsdt: number;
  netFundingUsdt: number;
  totalNetPnlUsdt: number;
  costDragPctOfGross: number | null;
  liquidationCount: number;
  circuitBreakerTriggered: boolean;
  rejectedOrderCount: number;
  returnBasis: 'BAR_TO_BAR_MTM_EQUITY';
  annualizationFactor: number;
  metricReliability: 'SUFFICIENT' | 'LOW_SAMPLE' | 'NO_TRADES';
}

export interface PeriodSplitMetrics {
  label: string;
  startTs: number;
  endTs: number;
  bars: number;
  tradeCount: number;
  returnPct: number;
  benchmarkReturnPct: number;
  excessReturnPct: number;
  sharpe: number;
  maxDrawdownPct: number;
  purgedGapBars: number;
  evaluationMode?: WalkForwardEvaluationMode;
}

export interface OosStatisticalSummary {
  sampleBars: number;
  meanBarReturnBps: number;
  tStat: number;
  pValueOneSided: number;
  significantAt5Pct: boolean;
  /** Newey-West HAC robust t-stat & p-value accounting for autocorrelation and heteroskedasticity. */
  hacTStat: number;
  hacPValueOneSided: number;
  hacLags: number;
  lag1Autocorr: number;
  /** Deterministic Stationary Block Bootstrap p-value & 95% Sharpe CI for fat-tailed/autocorrelated series. */
  blockBootstrapPValue: number;
  blockBootstrapSharpeCi95: [number, number];
  blockLength: number;
  bootstrapIterations: number;
  /** Bailey & López de Prado Deflated Sharpe Ratio under cumulative trials & non-normality. */
  dsrProbability: number;
  expectedMaxNullSharpe: number;
  effectiveTrialsCount: number;
  skewness: number;
  excessKurtosis: number;
  /** True ONLY when mean > 0 AND HAC p < 0.05 AND Block Bootstrap p < 0.05 AND DSR >= 0.95. */
  significantRobustAt5Pct: boolean;
  holdoutGovernanceNoticeZh: string;
}

export interface RegimeBreakdownRow {
  regime: 'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL';
  labelZh: string;
  bars: number;
  sharePct: number;
  returnPct: number;
  benchmarkReturnPct: number;
  sharpe: number;
}

export interface ParamSensitivityPoint {
  label: string;
  paramName: string;
  paramValue: number;
  totalReturnPct: number;
  sharpe: number;
  maxDrawdownPct: number;
  tradeCount: number;
}

export interface ParamSensitivityGridCell {
  xIndex: number;
  yIndex: number;
  xLabel: string;
  yLabel: string;
  xValue: number;
  yValue: number;
  isBase: boolean;
  totalReturnPct: number;
  sharpe: number;
  maxDrawdownPct: number;
  tradeCount: number;
}

export interface ParamSensitivityGrid {
  xParamName: string;
  yParamName: string;
  xLabels: string[];
  yLabels: string[];
  cells: ParamSensitivityGridCell[];
  positiveSharpeSharePct: number;
  sharpeSpread: number;
  stabilityVerdict: 'ROBUST' | 'MODERATE' | 'FRAGILE' | 'INSUFFICIENT';
  failureConditionsZh: string[];
}

export interface SymbolContributionRow {
  symbol: string;
  tradeCount: number;
  winRatePct: number;
  netPnlUsdt: number;
  returnContributionPct: number;
  feeUsdt: number;
  fundingUsdt: number;
}

export interface SymbolFundingAudit {
  symbol: string;
  status: 'COMPLETE' | 'PARTIAL' | 'MISSING' | 'FETCH_FAILED' | 'DISABLED';
  intervalHours: number;
  expectedSettlements: number;
  matchedSettlements: number;
  missingSettlements: number;
  coveragePct: number;
  errorMessage?: string;
}

export interface FundingAuditReport {
  enabled: boolean;
  usesFundingSignal: boolean;
  overallStatus: 'COMPLETE' | 'PARTIAL' | 'MISSING' | 'FETCH_FAILED' | 'DISABLED';
  overallCoveragePct: number;
  expectedSettlements: number;
  matchedSettlements: number;
  missingSettlements: number;
  /** Mid-bar SL/TP/LIQ exits occurring on bars that also contain strictly internal (openTime, closeTime] funding events. */
  intraBarFundingAmbiguityCount: number;
  perSymbol: SymbolFundingAudit[];
}

export interface TimeSemanticsContract {
  barOpenTimeRule: string;
  barCloseTimeRule: string;
  dataAvailableTimeRule: string;
  signalGenerationTimeRule: string;
  orderSubmissionTimeRule: string;
  executionTimeRule: string;
  executionFidelityTier: ExecutionFidelityTier;
  executionDelayBars: number;
  htfPublishDelayMs: number;
  fundingPublishDelayMs: number;
  sameBarExitRule: string;
  zeroVolumeBarRule: string;
}

export interface BenchmarkMeta {
  kind: 'EQUAL_WEIGHT_BUY_AND_HOLD';
  symbols: string[];
  rebalanced: false;
  costAdjusted: boolean;
  includesFunding: boolean;
  benchmarkFundingCarryPct: number;
  fundingAdjustedBenchmarkReturnPct: number;
  excessReturnVsFundingBenchPct: number;
  anchorTs: number;
  noteZh: string;
}

export type QualificationStatus =
  | 'QUALIFIED_RESEARCH'
  | 'DEGRADED_FUNDING_COVERAGE'
  | 'LOW_SAMPLE_WARNING'
  | 'BLOCKED_FUNDING_UNAVAILABLE';

export interface BacktestRunResult {
  runId: string;
  specId: string;
  specHash: string;
  versionNumber: number;
  executedAt: number;
  elapsedMs: number;
  executionAuthority: 'OFFLINE_RESEARCH_ONLY';
  engineVersion: typeof BACKTEST_ENGINE_VERSION;
  costModelVersion: typeof COST_MODEL_VERSION;
  executionFidelityTier: ExecutionFidelityTier;
  dataTier: 'OHLCV_KLINES_AND_SETTLED_FUNDING';
  marginModel: 'SIMPLIFIED_CROSS_MARGIN_OHLC_CONSERVATIVE';
  qualificationStatus: QualificationStatus;
  qualificationReasonsZh: string[];
  qualificationBreakdown: QualificationBreakdown;
  timeSemantics: TimeSemanticsContract;
  benchmarkMeta: BenchmarkMeta;
  fundingAudit: FundingAuditReport;
  environmentMeta: {
    nodeVersion: string;
    platform: string;
  };
  dataSnapshot: {
    source: 'binance_fapi_closed_klines';
    dataFingerprintSha256: string;
    symbols: string[];
    timeframe: SupportedTimeframe;
    barCount: number;
    warmupBars: number;
    effectiveBars: number;
    startTs: number;
    endTs: number;
    fundingCoveragePct: number;
    missingBarGaps: number;
    pitUniverseStatus: PitUniverseStatus;
    noLookaheadVerified: true;
  };
  metrics1x: CoreBacktestMetrics;
  metrics15x: CoreBacktestMetrics | null;
  metrics2x: CoreBacktestMetrics | null;
  delayStress1Bar: CoreBacktestMetrics | null;
  isOos: {
    inSample: PeriodSplitMetrics;
    outOfSample: PeriodSplitMetrics;
    embargoBars: number;
    oosStats: OosStatisticalSummary;
  } | null;
  walkForward: PeriodSplitMetrics[];
  walkForwardMeta: {
    evaluationMode: WalkForwardEvaluationMode;
    embargoBars: number;
    noteZh: string;
  };
  regimeBreakdown: RegimeBreakdownRow[];
  paramSensitivity: ParamSensitivityPoint[];
  paramSensitivityGrid: ParamSensitivityGrid | null;
  symbolBreakdown: SymbolContributionRow[];
  rejectedOrders: RejectedOrderRecord[];
  equityCurve: EquityPoint[];
  trades: BacktestTradeRecord[];
}

export interface LoadedSymbolData {
  symbol: string;
  bars: RawBinanceKline[];
  funding: FundingHistoryPoint[];
  htfBars: Partial<Record<SupportedTimeframe, RawBinanceKline[]>>;
  fundingFetchStatus?: 'OK' | 'FETCH_FAILED';
  fundingDefaultIntervalHours?: number;
  fundingError?: string;
}

export interface SimulationOptions {
  /** Extra publish latency (ms) before higher-timeframe bar close becomes available to execution signals. */
  htfPublishDelayMs?: number;
  /** Extra publish latency (ms) before settled funding rate becomes available to execution signals. */
  fundingPublishDelayMs?: number;
  /** Execution delay in bars beyond next-bar open (0 = bar t+1 open, 1 = bar t+2 open delay stress). */
  executionDelayBars?: 0 | 1;
  /** Optional extra latency slippage (bps) applied under delayed execution stress. */
  extraDelaySlippageBps?: number;
  /** Minimum order notional in USDT (default 5 USDT, Binance USDⓈ-M standard). */
  minNotionalUsdt?: number;
  /** Optional base-asset quantity step quantization (e.g. 0.001). */
  qtyStep?: number;
  /** Optional price tick quantization (e.g. 0.01). */
  priceTick?: number;
  /** Apply equivalent one-time entry cost to buy-and-hold benchmark for fair net comparison (default true). */
  costAdjustBenchmark?: boolean;
}

// ---- Deterministic Data Fingerprinting ----

export function computeDatasetsFingerprint(datasets: LoadedSymbolData[]): string {
  const canonical = [...datasets]
    .sort((a, b) => a.symbol.localeCompare(b.symbol))
    .map(d => ({
      symbol: d.symbol,
      bars: (d.bars ?? []).map(b => [b.openTime, b.open, b.high, b.low, b.close, b.volume, b.closeTime]),
      funding: (d.funding ?? []).map(f => [f.fundingTime, f.fundingRate, f.markPrice ?? null, f.inferredIntervalHours ?? null]),
      fundingFetchStatus: d.fundingFetchStatus ?? 'OK',
      htfBars: Object.keys(d.htfBars ?? {})
        .sort()
        .map(tf => [
          tf,
          (d.htfBars?.[tf as SupportedTimeframe] ?? []).map(b => [
            b.openTime,
            b.open,
            b.high,
            b.low,
            b.close,
            b.volume,
            b.closeTime,
          ]),
        ]),
    }));
  return crypto.createHash('sha256').update(JSON.stringify(canonical)).digest('hex');
}

// ---- Pure Causal Indicator Computation ----

function barsPerYearFor(tf: SupportedTimeframe): number {
  return barsPerYearForInterval(tf);
}

function quantizeDown(val: number, step?: number): number {
  if (!step || step <= 0 || !Number.isFinite(step)) return val;
  return Math.floor(val / step + 1e-12) * step;
}

function quantizePrice(val: number, tick?: number): number {
  if (!tick || tick <= 0 || !Number.isFinite(tick)) return val;
  return Math.round(val / tick) * tick;
}

function calcSma(values: number[], period: number): Array<number | null> {
  const out: Array<number | null> = new Array(values.length).fill(null);
  if (period < 1) return out;
  let sum = 0;
  for (let i = 0; i < values.length; i++) {
    sum += values[i];
    if (i >= period) sum -= values[i - period];
    if (i >= period - 1) out[i] = sum / period;
  }
  return out;
}

function calcEma(values: number[], period: number): Array<number | null> {
  const out: Array<number | null> = new Array(values.length).fill(null);
  if (period < 1 || values.length < period) return out;
  const k = 2 / (period + 1);
  let seed = 0;
  for (let i = 0; i < period; i++) seed += values[i];
  let ema = seed / period;
  out[period - 1] = ema;
  for (let i = period; i < values.length; i++) {
    ema = values[i] * k + ema * (1 - k);
    out[i] = ema;
  }
  return out;
}

function calcRsi(closes: number[], period: number): Array<number | null> {
  const out: Array<number | null> = new Array(closes.length).fill(null);
  if (period < 2 || closes.length <= period) return out;
  let gainSum = 0;
  let lossSum = 0;
  for (let i = 1; i <= period; i++) {
    const diff = closes[i] - closes[i - 1];
    if (diff >= 0) gainSum += diff;
    else lossSum += -diff;
  }
  let avgGain = gainSum / period;
  let avgLoss = lossSum / period;
  out[period] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss);
  for (let i = period + 1; i < closes.length; i++) {
    const diff = closes[i] - closes[i - 1];
    const g = diff > 0 ? diff : 0;
    const l = diff < 0 ? -diff : 0;
    avgGain = (avgGain * (period - 1) + g) / period;
    avgLoss = (avgLoss * (period - 1) + l) / period;
    out[i] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss);
  }
  return out;
}

function calcAtr(bars: RawBinanceKline[], period: number): Array<number | null> {
  const n = bars.length;
  const out: Array<number | null> = new Array(n).fill(null);
  if (period < 1 || n <= period) return out;
  const tr: number[] = new Array(n).fill(0);
  for (let i = 0; i < n; i++) {
    if (i === 0) {
      tr[i] = bars[i].high - bars[i].low;
    } else {
      const pc = bars[i - 1].close;
      tr[i] = Math.max(bars[i].high - bars[i].low, Math.abs(bars[i].high - pc), Math.abs(bars[i].low - pc));
    }
  }
  let sum = 0;
  for (let i = 1; i <= period; i++) sum += tr[i];
  let atr = sum / period;
  out[period] = atr;
  for (let i = period + 1; i < n; i++) {
    atr = (atr * (period - 1) + tr[i]) / period;
    out[i] = atr;
  }
  return out;
}

function calcRvAnnPct(closes: number[], period: number, tf: SupportedTimeframe): Array<number | null> {
  const n = closes.length;
  const out: Array<number | null> = new Array(n).fill(null);
  if (period < 2 || n <= period) return out;
  const logRets: number[] = new Array(n).fill(0);
  for (let i = 1; i < n; i++) {
    logRets[i] = closes[i - 1] > 0 && closes[i] > 0 ? Math.log(closes[i] / closes[i - 1]) : 0;
  }
  const annFactor = Math.sqrt(barsPerYearFor(tf)) * 100;
  for (let i = period; i < n; i++) {
    let mean = 0;
    for (let j = i - period + 1; j <= i; j++) mean += logRets[j];
    mean /= period;
    let sumSq = 0;
    for (let j = i - period + 1; j <= i; j++) {
      const d = logRets[j] - mean;
      sumSq += d * d;
    }
    const sd = Math.sqrt(sumSq / Math.max(1, period - 1));
    out[i] = sd * annFactor;
  }
  return out;
}

function calcAdx(bars: RawBinanceKline[], period: number): Array<number | null> {
  const n = bars.length;
  const out: Array<number | null> = new Array(n).fill(null);
  if (period < 2 || n <= period * 2) return out;
  const tr = new Array<number>(n).fill(0);
  const plusDm = new Array<number>(n).fill(0);
  const minusDm = new Array<number>(n).fill(0);
  for (let i = 1; i < n; i++) {
    const up = bars[i].high - bars[i - 1].high;
    const down = bars[i - 1].low - bars[i].low;
    plusDm[i] = up > down && up > 0 ? up : 0;
    minusDm[i] = down > up && down > 0 ? down : 0;
    tr[i] = Math.max(
      bars[i].high - bars[i].low,
      Math.abs(bars[i].high - bars[i - 1].close),
      Math.abs(bars[i].low - bars[i - 1].close),
    );
  }
  let smTr = 0;
  let smPlus = 0;
  let smMinus = 0;
  for (let i = 1; i <= period; i++) {
    smTr += tr[i];
    smPlus += plusDm[i];
    smMinus += minusDm[i];
  }
  const dx = new Array<number>(n).fill(0);
  for (let i = period; i < n; i++) {
    if (i > period) {
      smTr = smTr - smTr / period + tr[i];
      smPlus = smPlus - smPlus / period + plusDm[i];
      smMinus = smMinus - smMinus / period + minusDm[i];
    }
    const pdi = smTr > 0 ? (100 * smPlus) / smTr : 0;
    const mdi = smTr > 0 ? (100 * smMinus) / smTr : 0;
    dx[i] = pdi + mdi > 0 ? (100 * Math.abs(pdi - mdi)) / (pdi + mdi) : 0;
  }
  let adxSum = 0;
  for (let i = period; i < period * 2; i++) adxSum += dx[i];
  let adx = adxSum / period;
  out[period * 2 - 1] = adx;
  for (let i = period * 2; i < n; i++) {
    adx = (adx * (period - 1) + dx[i]) / period;
    out[i] = adx;
  }
  return out;
}

function calcBollinger(closes: number[], period: number, stdMult: number) {
  const n = closes.length;
  const mid = calcSma(closes, period);
  const upper: Array<number | null> = new Array(n).fill(null);
  const lower: Array<number | null> = new Array(n).fill(null);
  const zscore: Array<number | null> = new Array(n).fill(null);
  for (let i = period - 1; i < n; i++) {
    const m = mid[i];
    if (m === null) continue;
    let sumSq = 0;
    for (let j = i - period + 1; j <= i; j++) {
      const d = closes[j] - m;
      sumSq += d * d;
    }
    const sd = Math.sqrt(sumSq / period);
    upper[i] = m + stdMult * sd;
    lower[i] = m - stdMult * sd;
    zscore[i] = sd > 1e-12 ? (closes[i] - m) / sd : 0;
  }
  return { mid, upper, lower, zscore };
}

function calcMacd(closes: number[], fast: number, slow: number, signal: number) {
  const n = closes.length;
  const emaFast = calcEma(closes, fast);
  const emaSlow = calcEma(closes, slow);
  const line: Array<number | null> = new Array(n).fill(null);
  const validLine: number[] = [];
  const validIdx: number[] = [];
  for (let i = 0; i < n; i++) {
    if (emaFast[i] !== null && emaSlow[i] !== null) {
      const v = emaFast[i]! - emaSlow[i]!;
      line[i] = v;
      validLine.push(v);
      validIdx.push(i);
    }
  }
  const sigCompact = calcEma(validLine, signal);
  const sig: Array<number | null> = new Array(n).fill(null);
  const hist: Array<number | null> = new Array(n).fill(null);
  for (let j = 0; j < validIdx.length; j++) {
    const idx = validIdx[j];
    const sv = sigCompact[j];
    if (sv !== null && line[idx] !== null) {
      sig[idx] = sv;
      hist[idx] = line[idx]! - sv;
    }
  }
  return { line, sig, hist };
}

function alignFundingToBars(
  bars: RawBinanceKline[],
  funding: FundingHistoryPoint[],
  fundingPublishDelayMs = 0,
): Array<number | null> {
  // Strictly causal: at bar i closeTime, only settled funding with (fundingTime + publishDelayMs) <= closeTime is available.
  const out: Array<number | null> = new Array(bars.length).fill(null);
  if (funding.length === 0) return out;
  const sorted = [...funding].sort((a, b) => a.fundingTime - b.fundingTime);
  let ptr = -1;
  for (let i = 0; i < bars.length; i++) {
    const ct = bars[i].closeTime;
    while (ptr + 1 < sorted.length && sorted[ptr + 1].fundingTime + fundingPublishDelayMs <= ct) {
      ptr++;
    }
    // Stored as percentage (e.g. 0.01% = 0.01) so NL threshold "0.01" matches intuitive % unit
    out[i] = ptr >= 0 ? sorted[ptr].fundingRate * 100 : null;
  }
  return out;
}

function computeSingleIndicatorOnBars(
  ind: IndicatorDef,
  bars: RawBinanceKline[],
  funding: FundingHistoryPoint[],
  tf: SupportedTimeframe,
  fundingPublishDelayMs = 0,
): Array<number | null> {
  const closes = bars.map(b => b.close);
  const vols = bars.map(b => b.volume);
  const n = bars.length;
  const p = Math.max(1, Math.floor(ind.params?.period ?? 20));

  switch (ind.kind) {
    case 'sma':
      return calcSma(closes, p);
    case 'ema':
      return calcEma(closes, p);
    case 'rsi':
      return calcRsi(closes, p);
    case 'atr':
      return calcAtr(bars, p);
    case 'atr_pct': {
      const atr = calcAtr(bars, p);
      return atr.map((v, i) => (v !== null && closes[i] > 0 ? (v / closes[i]) * 100 : null));
    }
    case 'rv_ann':
      return calcRvAnnPct(closes, p, tf);
    case 'volume_ma':
      return calcSma(vols, p);
    case 'volume_ratio': {
      const vma = calcSma(vols, p);
      return vma.map((v, i) => (v !== null && v > 0 ? vols[i] / v : null));
    }
    case 'donchian_high': {
      // Strictly prior N bars [i-p, i-1] so close[i] > donchian_high[i] detects clean breakout without self-inclusion
      const out: Array<number | null> = new Array(n).fill(null);
      for (let i = p; i < n; i++) {
        let hi = -Infinity;
        for (let j = i - p; j < i; j++) if (bars[j].high > hi) hi = bars[j].high;
        out[i] = hi;
      }
      return out;
    }
    case 'donchian_low': {
      const out: Array<number | null> = new Array(n).fill(null);
      for (let i = p; i < n; i++) {
        let lo = Infinity;
        for (let j = i - p; j < i; j++) if (bars[j].low < lo) lo = bars[j].low;
        out[i] = lo;
      }
      return out;
    }
    case 'bb_upper':
      return calcBollinger(closes, p, ind.params?.stdMult ?? 2).upper;
    case 'bb_mid':
      return calcBollinger(closes, p, ind.params?.stdMult ?? 2).mid;
    case 'bb_lower':
      return calcBollinger(closes, p, ind.params?.stdMult ?? 2).lower;
    case 'bb_zscore':
    case 'zscore_close':
      return calcBollinger(closes, p, 2).zscore;
    case 'macd_line':
      return calcMacd(closes, Math.floor(ind.params?.fast ?? 12), Math.floor(ind.params?.slow ?? 26), Math.floor(ind.params?.signal ?? 9)).line;
    case 'macd_signal':
      return calcMacd(closes, Math.floor(ind.params?.fast ?? 12), Math.floor(ind.params?.slow ?? 26), Math.floor(ind.params?.signal ?? 9)).sig;
    case 'macd_hist':
      return calcMacd(closes, Math.floor(ind.params?.fast ?? 12), Math.floor(ind.params?.slow ?? 26), Math.floor(ind.params?.signal ?? 9)).hist;
    case 'adx':
      return calcAdx(bars, p);
    case 'return_n': {
      const out: Array<number | null> = new Array(n).fill(null);
      for (let i = p; i < n; i++) {
        out[i] = closes[i - p] > 0 ? ((closes[i] - closes[i - p]) / closes[i - p]) * 100 : null;
      }
      return out;
    }
    case 'vwap_rolling': {
      const out: Array<number | null> = new Array(n).fill(null);
      for (let i = p - 1; i < n; i++) {
        let pv = 0;
        let v = 0;
        for (let j = i - p + 1; j <= i; j++) {
          const tp = (bars[j].high + bars[j].low + bars[j].close) / 3;
          pv += tp * bars[j].volume;
          v += bars[j].volume;
        }
        out[i] = v > 0 ? pv / v : null;
      }
      return out;
    }
    case 'funding_rate':
      return alignFundingToBars(bars, funding, fundingPublishDelayMs);
  }
}

export function computeIndicatorMap(
  spec: StrategySpecV1,
  symData: LoadedSymbolData,
  simOpts?: SimulationOptions,
): Record<string, Array<number | null>> {
  const htfDelay = Math.max(0, simOpts?.htfPublishDelayMs ?? 0);
  const fundingDelay = Math.max(0, simOpts?.fundingPublishDelayMs ?? 0);
  const map: Record<string, Array<number | null>> = {};
  for (const ind of spec.indicators) {
    const tf = ind.timeframe ?? spec.timeframe;
    if (tf === spec.timeframe) {
      map[ind.id] = computeSingleIndicatorOnBars(ind, symData.bars, symData.funding, tf, fundingDelay);
    } else {
      // Strictly causal higher-timeframe alignment:
      // T_available(htfBar) = htfBar.closeTime + htfPublishDelayMs <= T_signal(execBar) = execBar.closeTime
      const htfBars = [...(symData.htfBars[tf] ?? [])].sort((a, b) => a.openTime - b.openTime);
      const htfSeries = computeSingleIndicatorOnBars(ind, htfBars, symData.funding, tf, fundingDelay);
      const aligned: Array<number | null> = new Array(symData.bars.length).fill(null);
      let hPtr = -1;
      for (let i = 0; i < symData.bars.length; i++) {
        const signalTime = symData.bars[i].closeTime;
        while (hPtr + 1 < htfBars.length && htfBars[hPtr + 1].closeTime + htfDelay <= signalTime) {
          hPtr++;
        }
        aligned[i] = hPtr >= 0 ? htfSeries[hPtr] : null;
      }
      map[ind.id] = aligned;
    }
  }
  return map;
}

function readOperand(
  ref: OperandRef,
  barIdx: number,
  bars: RawBinanceKline[],
  indMap: Record<string, Array<number | null>>,
  fundingSeries: Array<number | null>,
): number | null {
  if (barIdx < 0 || barIdx >= bars.length) return null;
  if (ref.type === 'constant') return Number.isFinite(ref.value) ? ref.value : null;
  if (ref.type === 'indicator') return indMap[ref.id]?.[barIdx] ?? null;
  const b = bars[barIdx];
  switch (ref.field) {
    case 'close':
      return b.close;
    case 'open':
      return b.open;
    case 'high':
      return b.high;
    case 'low':
      return b.low;
    case 'volume':
      return b.volume;
    case 'funding_rate':
      return fundingSeries[barIdx] ?? null;
  }
}

export function evaluateConditionNode(
  node: ConditionNode | null,
  barIdx: number,
  bars: RawBinanceKline[],
  indMap: Record<string, Array<number | null>>,
  fundingSeries: Array<number | null>,
): boolean {
  if (!node) return false;
  if (node.kind === 'group') {
    if (node.children.length === 0) return false;
    if (node.op === 'AND') {
      return node.children.every(c => evaluateConditionNode(c, barIdx, bars, indMap, fundingSeries));
    }
    return node.children.some(c => evaluateConditionNode(c, barIdx, bars, indMap, fundingSeries));
  }
  const lv = readOperand(node.left, barIdx, bars, indMap, fundingSeries);
  const rv = readOperand(node.right, barIdx, bars, indMap, fundingSeries);
  if (lv === null || rv === null || !Number.isFinite(lv) || !Number.isFinite(rv)) return false;

  switch (node.op) {
    case '>':
      return lv > rv;
    case '>=':
      return lv >= rv;
    case '<':
      return lv < rv;
    case '<=':
      return lv <= rv;
    case 'cross_above': {
      const lp = readOperand(node.left, barIdx - 1, bars, indMap, fundingSeries);
      const rp = readOperand(node.right, barIdx - 1, bars, indMap, fundingSeries);
      if (lp === null || rp === null) return false;
      return lp <= rp && lv > rv;
    }
    case 'cross_below': {
      const lp = readOperand(node.left, barIdx - 1, bars, indMap, fundingSeries);
      const rp = readOperand(node.right, barIdx - 1, bars, indMap, fundingSeries);
      if (lp === null || rp === null) return false;
      return lp >= rp && lv < rv;
    }
  }
}

// ---- Exact Funding Coverage Audit (Supports 1h/4h/8h Dynamic Settlement Intervals) ----

function auditFundingCoverage(
  datasets: Array<{
    symbol: string;
    fundingEvents: FundingHistoryPoint[];
    fundingFetchStatus?: 'OK' | 'FETCH_FAILED';
    fundingDefaultIntervalHours?: number;
    fundingError?: string;
  }>,
  simStartTs: number,
  simEndTs: number,
  includeFunding: boolean,
  usesFundingSignal: boolean,
): FundingAuditReport {
  const enabled = includeFunding || usesFundingSignal;
  if (!enabled) {
    return {
      enabled: false,
      usesFundingSignal: false,
      overallStatus: 'DISABLED',
      overallCoveragePct: 100,
      expectedSettlements: 0,
      matchedSettlements: 0,
      missingSettlements: 0,
      intraBarFundingAmbiguityCount: 0,
      perSymbol: datasets.map(d => ({
        symbol: d.symbol,
        status: 'DISABLED',
        intervalHours: d.fundingDefaultIntervalHours ?? 8,
        expectedSettlements: 0,
        matchedSettlements: 0,
        missingSettlements: 0,
        coveragePct: 100,
      })),
    };
  }

  const spanMs = Math.max(0, simEndTs - simStartTs);
  const perSymbol: SymbolFundingAudit[] = [];
  let totalExpected = 0;
  let totalMatched = 0;
  let anyFetchFailed = false;
  let anyMissing = false;
  let anyPartial = false;

  for (const d of datasets) {
    const inWindow = d.fundingEvents.filter(e => e.fundingTime >= simStartTs && e.fundingTime <= simEndTs);

    // Infer dynamic interval hours from actual gaps (fallback to default 8h)
    let inferredIntervalHours = d.fundingDefaultIntervalHours ?? 8;
    if (inWindow.length >= 2) {
      const diffsHours: number[] = [];
      for (let i = 1; i < inWindow.length; i++) {
        const dh = (inWindow[i].fundingTime - inWindow[i - 1].fundingTime) / 3_600_000;
        if (dh >= 0.9 && dh <= 9.5) diffsHours.push(Math.round(dh));
      }
      if (diffsHours.length > 0) {
        diffsHours.sort((a, b) => a - b);
        inferredIntervalHours = Math.max(1, diffsHours[Math.floor(diffsHours.length / 2)]);
      }
    } else if (inWindow.length === 1 && inWindow[0].inferredIntervalHours) {
      inferredIntervalHours = inWindow[0].inferredIntervalHours;
    }

    const matched = inWindow.length;
    let leadingMissing = 0;
    let internalGapMissing = 0;
    let trailingMissing = 0;
    let effectiveExpected = 0;

    if (matched === 0) {
      effectiveExpected = spanMs > 0 ? Math.max(1, Math.floor(spanMs / (inferredIntervalHours * 3_600_000))) : 0;
    } else {
      const firstIntervalMs = Math.max(1, inWindow[0].inferredIntervalHours || inferredIntervalHours) * 3_600_000;
      const lastIntervalMs = Math.max(1, inWindow[matched - 1].inferredIntervalHours || inferredIntervalHours) * 3_600_000;
      leadingMissing = Math.max(0, Math.floor((inWindow[0].fundingTime - simStartTs) / firstIntervalMs));
      trailingMissing = Math.max(0, Math.floor((simEndTs - inWindow[matched - 1].fundingTime) / lastIntervalMs));

      for (let i = 1; i < matched; i++) {
        const localH = Math.max(1, inWindow[i].inferredIntervalHours || inferredIntervalHours);
        const gapRatio = (inWindow[i].fundingTime - inWindow[i - 1].fundingTime) / (localH * 3_600_000);
        if (gapRatio > 1.55) {
          internalGapMissing += Math.round(gapRatio) - 1;
        }
      }
      effectiveExpected = matched + leadingMissing + internalGapMissing + trailingMissing;
    }
    const missing = Math.max(0, effectiveExpected - matched);
    const coveragePct = effectiveExpected > 0 ? Number(((matched / effectiveExpected) * 100).toFixed(1)) : 100;

    let status: SymbolFundingAudit['status'];
    if (d.fundingFetchStatus === 'FETCH_FAILED') {
      status = 'FETCH_FAILED';
      anyFetchFailed = true;
    } else if (matched === 0 && effectiveExpected > 0) {
      status = 'MISSING';
      anyMissing = true;
    } else if (missing > 0 && coveragePct < 95) {
      status = 'PARTIAL';
      anyPartial = true;
    } else {
      status = 'COMPLETE';
    }

    totalExpected += effectiveExpected;
    totalMatched += matched;
    perSymbol.push({
      symbol: d.symbol,
      status,
      intervalHours: inferredIntervalHours,
      expectedSettlements: effectiveExpected,
      matchedSettlements: matched,
      missingSettlements: missing,
      coveragePct,
      ...(d.fundingError ? { errorMessage: d.fundingError } : {}),
    });
  }

  const overallCoveragePct = totalExpected > 0 ? Number(((totalMatched / totalExpected) * 100).toFixed(1)) : 100;
  let overallStatus: FundingAuditReport['overallStatus'] = 'COMPLETE';
  if (anyFetchFailed) overallStatus = 'FETCH_FAILED';
  else if (anyMissing && totalMatched === 0) overallStatus = 'MISSING';
  else if (anyMissing || anyPartial || overallCoveragePct < 95) overallStatus = 'PARTIAL';

  return {
    enabled: true,
    usesFundingSignal,
    overallStatus,
    overallCoveragePct,
    expectedSettlements: totalExpected,
    matchedSettlements: totalMatched,
    missingSettlements: Math.max(0, totalExpected - totalMatched),
    intraBarFundingAmbiguityCount: 0,
    perSymbol,
  };
}

/**
 * Compute cumulative funding carry (%) for an equal-weight 1x LONG perpetual Buy & Hold benchmark
 * across [simStartTs, simEndTs] so perpetual strategy returns can be compared apples-to-apples
 * against perpetual Buy & Hold (long pays positive funding, receives negative funding).
 */
function computeBenchmarkFundingCarryPct(
  perSym: Array<{ fundingEvents: FundingHistoryPoint[] }>,
  simStartTs: number,
  simEndTs: number,
): number {
  if (perSym.length === 0 || simEndTs <= simStartTs) return 0;
  let sumCarry = 0;
  for (const s of perSym) {
    let legCarry = 0;
    for (const fe of s.fundingEvents) {
      if (fe.fundingTime > simStartTs && fe.fundingTime <= simEndTs) {
        legCarry -= fe.fundingRate; // 1x LONG pays +rate, receives -rate
      }
    }
    sumCarry += legCarry;
  }
  return Number(((sumCarry / perSym.length) * 100).toFixed(2));
}

// ---- Metrics Computation from Equity Curve & Trades ----

export function computeCoreMetrics(
  initialEquity: number,
  equitySeries: EquityPoint[],
  trades: BacktestTradeRecord[],
  tf: SupportedTimeframe,
  totalTurnoverNotional: number,
  liquidationCount: number,
  circuitBreakerTriggered: boolean,
  rejectedOrderCount = 0,
): CoreBacktestMetrics {
  const n = equitySeries.length;
  const finalEquity = n > 0 ? equitySeries[n - 1].equity : initialEquity;
  const totalReturnPct = initialEquity > 0 ? ((finalEquity - initialEquity) / initialEquity) * 100 : 0;
  const benchmarkReturnPct = n > 0 ? equitySeries[n - 1].benchmarkReturnPct : 0;
  const excessReturnPct = totalReturnPct - benchmarkReturnPct;

  const bpy = barsPerYearFor(tf);
  const elapsedBars = Math.max(0, n - 1);
  const elapsedDays = (elapsedBars * TIMEFRAME_MINUTES[tf]) / (24 * 60);
  const years = elapsedBars / bpy;

  let cagrPct: number | null = null;
  let annualizedReturnPct = 0;
  if (elapsedDays >= 1 && finalEquity > 0 && initialEquity > 0 && years > 0) {
    const rawCagr = (Math.pow(finalEquity / initialEquity, 1 / years) - 1) * 100;
    if (Number.isFinite(rawCagr)) {
      cagrPct = Number(Math.max(-99.99, Math.min(99999, rawCagr)).toFixed(2));
      annualizedReturnPct = Number(Math.max(-99.9, Math.min(9999, rawCagr)).toFixed(2));
    }
  } else if (finalEquity <= 0) {
    cagrPct = -100;
    annualizedReturnPct = -100;
  }

  // Bar-to-bar MTM equity returns & drawdown magnitude (equitySeries.drawdownPct is <= 0)
  const barRets: number[] = [];
  let maxDd = 0;
  let curDdBars = 0;
  let maxDdBars = 0;
  let levSum = 0;
  let maxLev = 0;
  let activeBars = 0;
  for (let i = 0; i < n; i++) {
    const pt = equitySeries[i];
    const ddMag = Math.abs(Math.min(0, pt.drawdownPct));
    if (ddMag > maxDd) maxDd = ddMag;
    if (ddMag > 0.01) {
      curDdBars++;
      if (curDdBars > maxDdBars) maxDdBars = curDdBars;
    } else {
      curDdBars = 0;
    }
    levSum += pt.leverage;
    if (pt.leverage > maxLev) maxLev = pt.leverage;
    if (pt.leverage > 0.01) activeBars++;
    if (i > 0 && equitySeries[i - 1].equity > 0) {
      barRets.push((pt.equity - equitySeries[i - 1].equity) / equitySeries[i - 1].equity);
    }
  }

  const meanRet = barRets.length > 0 ? barRets.reduce((s, r) => s + r, 0) / barRets.length : 0;
  const variance =
    barRets.length > 1 ? barRets.reduce((s, r) => s + (r - meanRet) ** 2, 0) / (barRets.length - 1) : 0;
  const sd = Math.sqrt(Math.max(0, variance));
  const annualizedVolPct = sd * Math.sqrt(bpy) * 100;

  // Target-zero semi-deviation over all bar returns
  const downVar = barRets.length > 0 ? barRets.reduce((s, r) => s + (r < 0 ? r * r : 0), 0) / barRets.length : 0;
  const downSd = Math.sqrt(downVar);
  const downsideVolPct = downSd * Math.sqrt(bpy) * 100;

  const sharpe = sd > 1e-12 ? (meanRet / sd) * Math.sqrt(bpy) : 0;
  const sortino = downSd > 1e-12 ? (meanRet / downSd) * Math.sqrt(bpy) : 0;
  const calmar = maxDd > 0.1 && cagrPct !== null ? cagrPct / maxDd : 0;

  const wins = trades.filter(t => t.netPnlUsdt > 0);
  const losses = trades.filter(t => t.netPnlUsdt <= 0);
  const winRatePct = trades.length > 0 ? (wins.length / trades.length) * 100 : 0;
  const avgWin = wins.length > 0 ? wins.reduce((s, t) => s + t.netPnlUsdt, 0) / wins.length : 0;
  const avgLossAbs = losses.length > 0 ? Math.abs(losses.reduce((s, t) => s + t.netPnlUsdt, 0) / losses.length) : 0;
  // Never fabricate 99 when there are zero losing trades — emit explicit null!
  const payoffRatio = avgLossAbs > 1e-9 ? Number((avgWin / avgLossAbs).toFixed(2)) : null;

  const sumWins = wins.reduce((s, t) => s + t.netPnlUsdt, 0);
  const sumLossAbs = Math.abs(losses.reduce((s, t) => s + t.netPnlUsdt, 0));
  const profitFactor = sumLossAbs > 1e-9 ? Number((sumWins / sumLossAbs).toFixed(2)) : sumWins > 0 ? null : 0;

  const totalGrossPnlUsdt = trades.reduce((s, t) => s + t.grossPnlUsdt, 0);
  const totalFeeUsdt = trades.reduce((s, t) => s + t.feeUsdt, 0);
  const totalSlippageUsdt = trades.reduce((s, t) => s + t.slippageUsdt, 0);
  const liquidationFeeUsdt = trades.reduce((s, t) => s + (t.liquidationFeeUsdt ?? 0), 0);
  const netFundingUsdt = trades.reduce((s, t) => s + t.fundingUsdt, 0);
  const totalNetPnlUsdt = finalEquity - initialEquity;
  const expectancyUsdt = trades.length > 0 ? trades.reduce((s, t) => s + t.netPnlUsdt, 0) / trades.length : 0;
  const avgHoldingBars = trades.length > 0 ? trades.reduce((s, t) => s + t.holdingBars, 0) / trades.length : 0;

  const avgEq = n > 0 ? equitySeries.reduce((s, p) => s + p.equity, 0) / n : initialEquity;
  const turnoverRatio = avgEq > 0 ? totalTurnoverNotional / avgEq : 0;
  const costDragPctOfGross =
    Math.abs(totalGrossPnlUsdt) > 1e-6
      ? Number((((totalFeeUsdt + totalSlippageUsdt + liquidationFeeUsdt) / Math.abs(totalGrossPnlUsdt)) * 100).toFixed(1))
      : null;

  const metricReliability: CoreBacktestMetrics['metricReliability'] =
    trades.length === 0 ? 'NO_TRADES' : trades.length < 15 || n < 120 ? 'LOW_SAMPLE' : 'SUFFICIENT';

  return {
    initialEquityUsdt: Number(initialEquity.toFixed(2)),
    finalEquityUsdt: Number(finalEquity.toFixed(2)),
    totalReturnPct: Number(totalReturnPct.toFixed(2)),
    annualizedReturnPct: Number(annualizedReturnPct.toFixed(2)),
    cagrPct,
    benchmarkReturnPct: Number(benchmarkReturnPct.toFixed(2)),
    excessReturnPct: Number(excessReturnPct.toFixed(2)),
    maxDrawdownPct: Number(maxDd.toFixed(2)),
    maxDrawdownDurationBars: maxDdBars,
    annualizedVolPct: Number(annualizedVolPct.toFixed(2)),
    downsideVolPct: Number(downsideVolPct.toFixed(2)),
    sharpe: Number(sharpe.toFixed(2)),
    sortino: Number(sortino.toFixed(2)),
    calmar: Number(calmar.toFixed(2)),
    tradeCount: trades.length,
    winRatePct: Number(winRatePct.toFixed(1)),
    payoffRatio,
    profitFactor,
    expectancyUsdt: Number(expectancyUsdt.toFixed(2)),
    avgHoldingBars: Number(avgHoldingBars.toFixed(1)),
    turnoverRatio: Number(turnoverRatio.toFixed(2)),
    avgLeverage: Number((n > 0 ? levSum / n : 0).toFixed(2)),
    maxLeverageUsed: Number(maxLev.toFixed(2)),
    capitalUtilizationPct: Number((n > 0 ? (activeBars / n) * 100 : 0).toFixed(1)),
    totalGrossPnlUsdt: Number(totalGrossPnlUsdt.toFixed(2)),
    totalFeeUsdt: Number(totalFeeUsdt.toFixed(2)),
    totalSlippageUsdt: Number(totalSlippageUsdt.toFixed(2)),
    liquidationFeeUsdt: Number(liquidationFeeUsdt.toFixed(2)),
    netFundingUsdt: Number(netFundingUsdt.toFixed(2)),
    totalNetPnlUsdt: Number(totalNetPnlUsdt.toFixed(2)),
    costDragPctOfGross,
    liquidationCount,
    circuitBreakerTriggered,
    rejectedOrderCount,
    returnBasis: 'BAR_TO_BAR_MTM_EQUITY',
    annualizationFactor: Number(bpy.toFixed(2)),
    metricReliability,
  };
}

function computeSplitMetrics(
  label: string,
  slice: EquityPoint[],
  trades: BacktestTradeRecord[],
  tf: SupportedTimeframe,
  purgedGapBars = 0,
): PeriodSplitMetrics {
  if (slice.length < 2) {
    return {
      label,
      startTs: slice[0]?.ts ?? 0,
      endTs: slice[0]?.ts ?? 0,
      bars: slice.length,
      tradeCount: 0,
      returnPct: 0,
      benchmarkReturnPct: 0,
      excessReturnPct: 0,
      sharpe: 0,
      maxDrawdownPct: 0,
      purgedGapBars,
    };
  }
  const startTs = slice[0].ts;
  const endTs = slice[slice.length - 1].ts;
  const startEq = slice[0].equity;
  const endEq = slice[slice.length - 1].equity;
  const retPct = startEq > 0 ? ((endEq - startEq) / startEq) * 100 : 0;
  const bStart = 1 + slice[0].benchmarkReturnPct / 100;
  const bEnd = 1 + slice[slice.length - 1].benchmarkReturnPct / 100;
  const benchPct = bStart > 0 ? (bEnd / bStart - 1) * 100 : 0;
  const splitTrades = trades.filter(t => t.entryTime >= startTs && t.entryTime <= endTs).length;

  let peak = startEq;
  let maxDd = 0;
  const rets: number[] = [];
  for (let i = 1; i < slice.length; i++) {
    const eq = slice[i].equity;
    if (eq > peak) peak = eq;
    const dd = peak > 0 ? ((peak - eq) / peak) * 100 : 0;
    if (dd > maxDd) maxDd = dd;
    if (slice[i - 1].equity > 0) rets.push((eq - slice[i - 1].equity) / slice[i - 1].equity);
  }
  const mean = rets.length > 0 ? rets.reduce((s, r) => s + r, 0) / rets.length : 0;
  const sd = rets.length > 1 ? Math.sqrt(rets.reduce((s, r) => s + (r - mean) ** 2, 0) / (rets.length - 1)) : 0;
  const sharpe = sd > 1e-12 ? (mean / sd) * Math.sqrt(barsPerYearFor(tf)) : 0;

  return {
    label,
    startTs,
    endTs,
    bars: slice.length,
    tradeCount: splitTrades,
    returnPct: Number(retPct.toFixed(2)),
    benchmarkReturnPct: Number(benchPct.toFixed(2)),
    excessReturnPct: Number((retPct - benchPct).toFixed(2)),
    sharpe: Number(sharpe.toFixed(2)),
    maxDrawdownPct: Number(maxDd.toFixed(2)),
    purgedGapBars,
  };
}

function computeOosStats(
  slice: EquityPoint[],
  tf: SupportedTimeframe,
  effectiveTrialsCount = 1,
): OosStatisticalSummary {
  const rets: number[] = [];
  for (let i = 1; i < slice.length; i++) {
    if (slice[i - 1].equity > 0) {
      rets.push((slice[i].equity - slice[i - 1].equity) / slice[i - 1].equity);
    }
  }
  const bpy = barsPerYearFor(tf);
  const hac = computeNeweyWestHac(rets);
  const boot = computeStationaryBlockBootstrap(rets, bpy, 20261216, 400);
  const dsr = computeDeflatedSharpeRatio(rets, bpy, effectiveTrialsCount);
  const significantRobustAt5Pct =
    hac.mean > 0 && hac.hacPValueOneSided < 0.05 && boot.pValueOneSided < 0.05 && dsr.dsrProbability >= 0.95;

  return {
    sampleBars: hac.n,
    meanBarReturnBps: Number((hac.mean * 10_000).toFixed(2)),
    tStat: Number(hac.naiveTStat.toFixed(2)),
    pValueOneSided: hac.naivePValueOneSided,
    significantAt5Pct: hac.naivePValueOneSided < 0.05 && hac.mean > 0,
    hacTStat: Number(hac.hacTStat.toFixed(2)),
    hacPValueOneSided: hac.hacPValueOneSided,
    hacLags: hac.hacLags,
    lag1Autocorr: hac.lag1Autocorr,
    blockBootstrapPValue: boot.pValueOneSided,
    blockBootstrapSharpeCi95: boot.sharpeCi95,
    blockLength: boot.blockLength,
    bootstrapIterations: boot.iterations,
    dsrProbability: dsr.dsrProbability,
    expectedMaxNullSharpe: dsr.expectedMaxNullSharpeAnnualized,
    effectiveTrialsCount: dsr.effectiveTrialsCount,
    skewness: dsr.skewness,
    excessKurtosis: dsr.excessKurtosis,
    significantRobustAt5Pct,
    holdoutGovernanceNoticeZh:
      `本切分为探索期样本外（Exploratory OOS，已加 Purged Embargo 隔离带），已附 Newey-West HAC、平稳 Block Bootstrap 与累计 ${dsr.effectiveTrialsCount} 次试次惩罚 DSR；不等同于一次性预注册最终 Holdout，禁止反复调参消费保留样本。`,
  };
}

function computeRegimeBreakdown(equityCurve: EquityPoint[], tf: SupportedTimeframe): RegimeBreakdownRow[] {
  if (equityCurve.length < 30) return [];
  const bpy = barsPerYearFor(tf);
  const benchPrices = equityCurve.map(p => Math.max(0.01, 1 + p.benchmarkReturnPct / 100));
  const benchRets: number[] = [0];
  const stratRets: number[] = [0];
  for (let i = 1; i < equityCurve.length; i++) {
    benchRets.push((benchPrices[i] - benchPrices[i - 1]) / benchPrices[i - 1]);
    stratRets.push(
      equityCurve[i - 1].equity > 0 ? (equityCurve[i].equity - equityCurve[i - 1].equity) / equityCurve[i - 1].equity : 0,
    );
  }

  const rVols: number[] = [];
  const roll24: Array<{ ret: number; vol: number }> = [];
  for (let i = 0; i < equityCurve.length; i++) {
    const start = Math.max(1, i - 23);
    const slice = benchRets.slice(start, i + 1);
    const mean = slice.reduce((s, r) => s + r, 0) / Math.max(1, slice.length);
    const sd = Math.sqrt(slice.reduce((s, r) => s + (r - mean) ** 2, 0) / Math.max(1, slice.length));
    const ret24 = benchPrices[Math.max(0, i - 24)] > 0 ? benchPrices[i] / benchPrices[Math.max(0, i - 24)] - 1 : 0;
    const volAnn = sd * Math.sqrt(bpy) * 100;
    roll24.push({ ret: ret24, vol: volAnn });
    if (i >= 24) rVols.push(volAnn);
  }
  const sortedVol = [...rVols].sort((a, b) => a - b);
  const medianVol = sortedVol[Math.floor(sortedVol.length / 2)] ?? 50;

  const buckets: Record<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL', { labelZh: string; sRets: number[]; bRets: number[] }> = {
    UPTREND: { labelZh: '上行趋势环境', sRets: [], bRets: [] },
    DOWNTREND: { labelZh: '下行回撤环境', sRets: [], bRets: [] },
    HIGH_VOL: { labelZh: '高波动环境 (>中位数)', sRets: [], bRets: [] },
    LOW_VOL: { labelZh: '低波动环境 (≤中位数)', sRets: [], bRets: [] },
  };

  const totalEval = Math.max(1, equityCurve.length - 24);
  for (let i = 24; i < equityCurve.length; i++) {
    const sR = stratRets[i];
    const bR = benchRets[i];
    if (roll24[i].ret >= 0) {
      buckets.UPTREND.sRets.push(sR);
      buckets.UPTREND.bRets.push(bR);
    } else {
      buckets.DOWNTREND.sRets.push(sR);
      buckets.DOWNTREND.bRets.push(bR);
    }
    if (roll24[i].vol > medianVol) {
      buckets.HIGH_VOL.sRets.push(sR);
      buckets.HIGH_VOL.bRets.push(bR);
    } else {
      buckets.LOW_VOL.sRets.push(sR);
      buckets.LOW_VOL.bRets.push(bR);
    }
  }

  return (Object.entries(buckets) as Array<[RegimeBreakdownRow['regime'], { labelZh: string; sRets: number[]; bRets: number[] }]>).map(
    ([regime, b]) => {
      const sCum = (b.sRets.reduce((acc, r) => acc * (1 + r), 1) - 1) * 100;
      const bCum = (b.bRets.reduce((acc, r) => acc * (1 + r), 1) - 1) * 100;
      const mean = b.sRets.length > 0 ? b.sRets.reduce((s, r) => s + r, 0) / b.sRets.length : 0;
      const sd =
        b.sRets.length > 1 ? Math.sqrt(b.sRets.reduce((s, r) => s + (r - mean) ** 2, 0) / (b.sRets.length - 1)) : 0;
      const sharpe = sd > 1e-12 ? (mean / sd) * Math.sqrt(bpy) : 0;
      return {
        regime,
        labelZh: b.labelZh,
        bars: b.sRets.length,
        sharePct: Number(((b.sRets.length / totalEval) * 100).toFixed(1)),
        returnPct: Number(sCum.toFixed(2)),
        benchmarkReturnPct: Number(bCum.toFixed(2)),
        sharpe: Number(sharpe.toFixed(2)),
      };
    },
  );
}

// ---- Core Deterministic Simulation Engine (Pure, Accepts Pre-Loaded Data) ----

interface SimCoreOutput {
  metrics: CoreBacktestMetrics;
  equityCurve: EquityPoint[];
  trades: BacktestTradeRecord[];
  rejectedOrders: RejectedOrderRecord[];
  symbolBreakdown: SymbolContributionRow[];
  fundingAudit: FundingAuditReport;
  benchmarkMeta: BenchmarkMeta;
  effectiveBars: number;
  startTs: number;
  endTs: number;
  fundingCoveragePct: number;
  missingBarGaps: number;
}

function countBarGaps(commonTimes: number[], tf: SupportedTimeframe): number {
  if (commonTimes.length < 2) return 0;
  const expectedStep = TIMEFRAME_MINUTES[tf] * 60_000;
  let gaps = 0;
  for (let i = 1; i < commonTimes.length; i++) {
    const diff = commonTimes[i] - commonTimes[i - 1];
    if (diff > expectedStep * 1.5) {
      gaps += Math.round(diff / expectedStep) - 1;
    }
  }
  return gaps;
}

export function simulateSingleAssetPortfolio(
  spec: StrategySpecV1,
  datasets: LoadedSymbolData[],
  costMultiplier = 1,
  simOpts?: SimulationOptions,
): SimCoreOutput {
  const initialEquity = spec.execution.initialEquityUsdt;
  const nSyms = datasets.length;
  const perSymAlloc = 1 / Math.max(1, nSyms);
  const feeRate = (spec.execution.commissionBpsPerSide * costMultiplier) / 10_000;
  const extraDelaySlip = (simOpts?.extraDelaySlippageBps ?? 0) / 10_000;
  const slipSpreadRate = ((spec.execution.slippageBps + spec.execution.spreadBps * 0.5) * costMultiplier) / 10_000 + extraDelaySlip;
  const executionDelayBars = simOpts?.executionDelayBars ?? 0;
  const liqFeeRate = LIQUIDATION_CLEARANCE_FEE_BPS / 10_000;
  const minNotionalUsdt = simOpts?.minNotionalUsdt ?? DEFAULT_MIN_NOTIONAL_USDT;
  const qtyStep = simOpts?.qtyStep;
  const priceTick = simOpts?.priceTick;
  const costAdjustBenchmark = simOpts?.costAdjustBenchmark ?? true;
  const mmr = Math.max(0.001, spec.risk.maintenanceMarginRate || 0.005);
  const warmup = estimateWarmupBars(spec);

  // Align all symbols on common closed bar timestamps
  const commonTimes = findCommonBarTimes(datasets);
  const alignedDatasets = datasets.map(d => {
    const byTime = new Map(d.bars.map(b => [b.openTime, b]));
    return { ...d, bars: commonTimes.map(ts => byTime.get(ts)!).filter(Boolean) };
  });
  const totalBars = commonTimes.length;
  const startIdx = Math.min(Math.max(1, totalBars - 2), Math.max(1, warmup));
  const missingBarGaps = countBarGaps(commonTimes.slice(startIdx), spec.timeframe);

  const perSym = alignedDatasets.map(d => {
    const indMap = computeIndicatorMap(spec, d, simOpts);
    const atrSeries = calcAtr(d.bars, spec.sizing.atrPeriod || 14);
    const rvSeries = calcRvAnnPct(d.bars.map(b => b.close), spec.sizing.volLookbackBars || 24, spec.timeframe);
    const fundingPctSeries = alignFundingToBars(d.bars, d.funding, simOpts?.fundingPublishDelayMs ?? 0);
    const fundingEvents = [...d.funding].sort((a, b) => a.fundingTime - b.fundingTime);
    return { ...d, indMap, atrSeries, rvSeries, fundingPctSeries, fundingEvents };
  });

  const simStartTs = totalBars > startIdx ? commonTimes[startIdx] : 0;
  const simEndTs = totalBars > 0 ? perSym[0].bars[totalBars - 1].closeTime : 0;
  const usesFundingSignal =
    spec.indicators.some(i => i.kind === 'funding_rate') ||
    JSON.stringify([spec.entryLong, spec.exitLong, spec.entryShort, spec.exitShort]).includes('"funding_rate"');
  const fundingAudit = auditFundingCoverage(perSym, simStartTs, simEndTs, spec.execution.includeFunding, usesFundingSignal);

  interface OpenPos {
    side: 'LONG' | 'SHORT';
    qty: number;
    entryPrice: number;
    entryTime: number;
    entryBarIdx: number;
    entryFee: number;
    entrySlip: number;
    accFunding: number;
    lastSettledFundingTime: number;
    stopPrice: number | null;
    tpPrice: number | null;
    /** Prior-bar established peak/trough ONLY — updated AFTER bar t exit checks to prevent intra-bar lookahead. */
    peakPrice: number;
    troughPrice: number;
  }

  const positions: Array<OpenPos | null> = perSym.map(() => null);
  const cooldownUntil: number[] = perSym.map(() => -1);
  const pendingSignal: Array<'ENTER_LONG' | 'ENTER_SHORT' | 'EXIT' | null> = perSym.map(() => null);
  const delayedSignal: Array<'ENTER_LONG' | 'ENTER_SHORT' | 'EXIT' | null> = perSym.map(() => null);
  const rejectedOrders: RejectedOrderRecord[] = [];
  let intraBarFundingAmbiguityCount = 0;

  let cash = initialEquity;
  let peakEquity = initialEquity;
  let circuitBreakerTriggered = false;
  let liquidationCount = 0;
  let totalTurnoverNotional = 0;
  let tradeSeq = 1;
  const trades: BacktestTradeRecord[] = [];
  const equityCurve: EquityPoint[] = [];

  // Fair benchmark anchored at startIdx close (so equityCurve[0] has benchmarkReturnPct = 0.00% or entry-cost adjusted)
  const benchBasePrices = perSym.map(s => Math.max(1e-9, s.bars[startIdx]?.close || s.bars[startIdx]?.open || 1));
  const benchEntryCostFactor = costAdjustBenchmark ? Math.max(0.5, 1 - (feeRate + slipSpreadRate)) : 1;

  const settleFundingForPos = (idx: number, windowStartExclusive: number, windowEndInclusive: number, fallbackMark: number) => {
    const pos = positions[idx];
    if (!pos || !spec.execution.includeFunding) return;
    const minTs = Math.max(windowStartExclusive, pos.entryTime, pos.lastSettledFundingTime);
    for (const fe of perSym[idx].fundingEvents) {
      if (fe.fundingTime > minTs && fe.fundingTime <= windowEndInclusive) {
        const markPx = fe.markPrice && fe.markPrice > 0 ? fe.markPrice : fallbackMark;
        const markNotional = pos.qty * markPx;
        const flow = pos.side === 'LONG' ? -markNotional * fe.fundingRate : markNotional * fe.fundingRate;
        cash += flow;
        pos.accFunding += flow;
        pos.lastSettledFundingTime = fe.fundingTime;
      }
    }
  };

  const closePosition = (
    idx: number,
    rawExitPrice: number,
    exitTime: number,
    t: number,
    reason: BacktestTradeRecord['exitReason'],
    triggerPrice: number | null = null,
  ) => {
    const pos = positions[idx];
    if (!pos) return;
    const sym = perSym[idx].symbol;
    const cleanRaw = quantizePrice(Math.max(1e-9, rawExitPrice), priceTick);
    const fillExit =
      reason === 'LIQUIDATION'
        ? cleanRaw
        : quantizePrice(
            pos.side === 'LONG' ? cleanRaw * (1 - slipSpreadRate) : cleanRaw * (1 + slipSpreadRate),
            priceTick,
          );
    const exitNotional = pos.qty * fillExit;
    const exitFee = reason === 'LIQUIDATION' ? 0 : exitNotional * feeRate;
    const liquidationFee = reason === 'LIQUIDATION' ? exitNotional * liqFeeRate : 0;
    const exitSlip = pos.qty * Math.abs(cleanRaw - fillExit);
    const grossPnl =
      pos.side === 'LONG'
        ? (fillExit - pos.entryPrice) * pos.qty
        : (pos.entryPrice - fillExit) * pos.qty;
    const netPnl = grossPnl - pos.entryFee - exitFee - liquidationFee + pos.accFunding;
    cash += grossPnl - exitFee - liquidationFee;
    totalTurnoverNotional += exitNotional;

    const entryNotional = pos.qty * pos.entryPrice;
    trades.push({
      id: `T${tradeSeq++}`,
      symbol: sym,
      side: pos.side,
      entryTime: pos.entryTime,
      exitTime,
      entryPrice: Number(pos.entryPrice.toFixed(6)),
      exitPrice: Number(fillExit.toFixed(6)),
      ...(triggerPrice !== null ? { triggerPrice: Number(triggerPrice.toFixed(6)) } : {}),
      rawFillPrice: Number(cleanRaw.toFixed(6)),
      qty: Number(pos.qty.toFixed(6)),
      notionalUsdt: Number(entryNotional.toFixed(2)),
      grossPnlUsdt: Number(grossPnl.toFixed(2)),
      feeUsdt: Number((pos.entryFee + exitFee).toFixed(2)),
      slippageUsdt: Number((pos.entrySlip + exitSlip).toFixed(2)),
      fundingUsdt: Number(pos.accFunding.toFixed(2)),
      ...(liquidationFee > 0 ? { liquidationFeeUsdt: Number(liquidationFee.toFixed(2)) } : {}),
      netPnlUsdt: Number(netPnl.toFixed(2)),
      returnPct: entryNotional > 0 ? Number(((netPnl / entryNotional) * 100).toFixed(2)) : 0,
      holdingBars: Math.max(1, t - pos.entryBarIdx),
      exitReason: reason,
    });
    positions[idx] = null;
    cooldownUntil[idx] = t + (spec.risk.cooldownBars || 0);
  };

  for (let t = startIdx; t < totalBars; t++) {
    // Step 0: Settle any funding event stamped at exact boundary (prevCloseTime, bar.openTime]
    // for positions ALREADY held from t-1 (catches exact 00:00 / 08:00 / 16:00 UTC settlements!)
    for (let i = 0; i < perSym.length; i++) {
      if (positions[i]) {
        const bar = perSym[i].bars[t];
        const prevClose = t > 0 ? perSym[i].bars[t - 1].closeTime : bar.openTime - 1;
        settleFundingForPos(i, prevClose, bar.openTime, bar.open);
      }
    }

    // Step 1: Execute pending signals from bar t-1 (or bar t-2 under +1 bar delay stress) at bar t OPEN
    for (let i = 0; i < perSym.length; i++) {
      let sig: 'ENTER_LONG' | 'ENTER_SHORT' | 'EXIT' | null;
      if (executionDelayBars > 0) {
        sig = delayedSignal[i];
        delayedSignal[i] = pendingSignal[i];
        pendingSignal[i] = null;
      } else {
        sig = pendingSignal[i];
        pendingSignal[i] = null;
      }
      if (!sig) continue;
      const bar = perSym[i].bars[t];

      if (!Number.isFinite(bar.open) || bar.open <= 0) {
        rejectedOrders.push({
          ts: bar.openTime,
          symbol: perSym[i].symbol,
          side: sig === 'EXIT' ? 'EXIT' : sig === 'ENTER_LONG' ? 'LONG' : 'SHORT',
          reason: 'INVALID_PRICE',
          fillRejectionStage: 'PRE_TRADE_CONSTRAINT',
          detail: `bar.open=${bar.open}`,
        });
        continue;
      }
      if (!Number.isFinite(bar.volume) || bar.volume <= 0) {
        rejectedOrders.push({
          ts: bar.openTime,
          symbol: perSym[i].symbol,
          side: sig === 'EXIT' ? 'EXIT' : sig === 'ENTER_LONG' ? 'LONG' : 'SHORT',
          reason: 'ZERO_VOLUME_BAR',
          fillRejectionStage: 'EXECUTION_BAR_NO_TRADE_ACTIVITY',
          detail: '执行 K 线全区间 0 成交量，交易所无撮合成交（非事前过滤）',
        });
        continue;
      }

      if (sig === 'EXIT') {
        if (positions[i]) closePosition(i, bar.open, bar.openTime, t, 'SIGNAL', bar.open);
        continue;
      }

      const wantSide = sig === 'ENTER_LONG' ? 'LONG' : 'SHORT';
      if (positions[i] && positions[i]!.side !== wantSide) {
        closePosition(i, bar.open, bar.openTime, t, 'SIGNAL', bar.open);
      }
      if (!positions[i] && !circuitBreakerTriggered && t >= cooldownUntil[i]) {
        let eq = cash;
        for (let k = 0; k < perSym.length; k++) {
          const p = positions[k];
          if (!p) continue;
          const px = perSym[k].bars[t].open;
          eq += p.side === 'LONG' ? (px - p.entryPrice) * p.qty : (p.entryPrice - px) * p.qty;
        }
        if (eq <= minNotionalUsdt) {
          rejectedOrders.push({
            ts: bar.openTime,
            symbol: perSym[i].symbol,
            side: wantSide,
            reason: 'INSUFFICIENT_EQUITY',
            detail: `可用净值 ${eq.toFixed(2)} USDT 不足`,
          });
          continue;
        }

        const fillEntry = quantizePrice(
          wantSide === 'LONG' ? bar.open * (1 + slipSpreadRate) : bar.open * (1 - slipSpreadRate),
          priceTick,
        );
        const atrPrev = perSym[i].atrSeries[t - 1] ?? bar.open * 0.02;
        const rvPrev = perSym[i].rvSeries[t - 1] ?? 50;

        let targetNotional = eq * perSymAlloc * spec.sizing.fixedFraction;
        if (spec.sizing.mode === 'VOLATILITY_TARGET') {
          const scale = (spec.sizing.targetVolAnnPct || 25) / Math.max(10, rvPrev);
          targetNotional = eq * perSymAlloc * Math.min(spec.risk.maxLeverage, spec.sizing.maxPositionFraction, scale);
        } else if (spec.sizing.mode === 'ATR_RISK_BUDGET') {
          const riskDollars = eq * perSymAlloc * ((spec.sizing.riskPerTradePct || 1.5) / 100);
          const stopDist = (spec.risk.stopLossAtrMult ?? 2.0) * Math.max(1e-6, atrPrev);
          const qtyBudget = riskDollars / stopDist;
          targetNotional = qtyBudget * fillEntry;
        }
        const maxNotional =
          eq * perSymAlloc * Math.min(spec.risk.maxLeverage, spec.sizing.maxPositionFraction || spec.risk.maxLeverage);
        targetNotional = Math.max(0, Math.min(targetNotional, maxNotional));

        if (targetNotional < minNotionalUsdt) {
          rejectedOrders.push({
            ts: bar.openTime,
            symbol: perSym[i].symbol,
            side: wantSide,
            reason: 'BELOW_MIN_NOTIONAL',
            detail: `目标名义价值 ${targetNotional.toFixed(2)} < 最小下单额 ${minNotionalUsdt} USDT`,
          });
          continue;
        }

        const rawQty = targetNotional / fillEntry;
        const qty = quantizeDown(rawQty, qtyStep);
        const actualNotional = qty * fillEntry;
        if (qty <= 0 || actualNotional < minNotionalUsdt) {
          rejectedOrders.push({
            ts: bar.openTime,
            symbol: perSym[i].symbol,
            side: wantSide,
            reason: 'EXCEEDS_QTY_STEP',
            detail: `步长取整后名义价值 ${actualNotional.toFixed(2)} < ${minNotionalUsdt} USDT`,
          });
          continue;
        }

        const entryFee = actualNotional * feeRate;
        const entrySlip = qty * Math.abs(fillEntry - bar.open);
        cash -= entryFee;
        totalTurnoverNotional += actualNotional;

        let stopPrice: number | null = null;
        if (spec.risk.stopLossAtrMult !== null) {
          stopPrice =
            wantSide === 'LONG'
              ? fillEntry - spec.risk.stopLossAtrMult * atrPrev
              : fillEntry + spec.risk.stopLossAtrMult * atrPrev;
        } else if (spec.risk.stopLossPct !== null) {
          stopPrice =
            wantSide === 'LONG'
              ? fillEntry * (1 - spec.risk.stopLossPct / 100)
              : fillEntry * (1 + spec.risk.stopLossPct / 100);
        }

        let tpPrice: number | null = null;
        if (spec.risk.takeProfitAtrMult !== null) {
          tpPrice =
            wantSide === 'LONG'
              ? fillEntry + spec.risk.takeProfitAtrMult * atrPrev
              : fillEntry - spec.risk.takeProfitAtrMult * atrPrev;
        } else if (spec.risk.takeProfitPct !== null) {
          tpPrice =
            wantSide === 'LONG'
              ? fillEntry * (1 + spec.risk.takeProfitPct / 100)
              : fillEntry * (1 - spec.risk.takeProfitPct / 100);
        }

        positions[i] = {
          side: wantSide,
          qty,
          entryPrice: fillEntry,
          entryTime: bar.openTime,
          entryBarIdx: t,
          entryFee,
          entrySlip,
          accFunding: 0,
          lastSettledFundingTime: bar.openTime,
          stopPrice,
          tpPrice,
          peakPrice: fillEntry,
          troughPrice: fillEntry,
        };
      }
    }

    // Step 2: Gap-at-Open + Conservative Intra-Bar Checks (Liquidation, Causal Trailing/Fixed SL, TP, Funding, MaxHold)
    for (let i = 0; i < perSym.length; i++) {
      const pos = positions[i];
      if (!pos) continue;
      const bar = perSym[i].bars[t];

      // 2a. Compute other-positions unrealized PnL at bar open for cross-margin equity estimate
      let otherUnrealized = 0;
      for (let k = 0; k < perSym.length; k++) {
        if (k === i || !positions[k]) continue;
        const ok = positions[k]!;
        const opx = perSym[k].bars[t].open;
        otherUnrealized += ok.side === 'LONG' ? (opx - ok.entryPrice) * ok.qty : (ok.entryPrice - opx) * ok.qty;
      }
      const availableMarginBase = cash + otherUnrealized;

      // Analytical liquidation price (cross-margin equity = maintenance margin)
      const liqPrice =
        pos.side === 'LONG'
          ? Math.max(0, (pos.qty * pos.entryPrice - availableMarginBase) / (pos.qty * (1 - mmr)))
          : (pos.qty * pos.entryPrice + availableMarginBase) / (pos.qty * (1 + mmr));

      // 2b. Causal trailing stop: ONLY uses peak/trough established BEFORE bar t (plus bar.open, NEVER bar.high/bar.low!)
      const trailRefPeak = Math.max(pos.peakPrice, bar.open);
      const trailRefTrough = Math.min(pos.troughPrice, bar.open);
      let trailStop: number | null = null;
      if (spec.risk.trailingStopPct !== null) {
        trailStop =
          pos.side === 'LONG'
            ? trailRefPeak * (1 - spec.risk.trailingStopPct / 100)
            : trailRefTrough * (1 + spec.risk.trailingStopPct / 100);
      }

      // Effective stop = tighter of fixed stop and causal trailing stop
      let effStop = pos.stopPrice;
      let isTrailing = false;
      if (trailStop !== null) {
        if (effStop === null || (pos.side === 'LONG' ? trailStop > effStop : trailStop < effStop)) {
          effStop = trailStop;
          isTrailing = true;
        }
      }

      // 2c. Open Gap-Through Checks FIRST (fill at bar.open — never fabricate impossible fill inside gap!)
      const openHitLiq = pos.side === 'LONG' ? bar.open <= liqPrice : bar.open >= liqPrice;
      if (openHitLiq) {
        liquidationCount++;
        closePosition(i, bar.open, bar.openTime, t, 'LIQUIDATION', liqPrice);
        continue;
      }
      if (effStop !== null && (pos.side === 'LONG' ? bar.open <= effStop : bar.open >= effStop)) {
        closePosition(i, bar.open, bar.openTime, t, isTrailing ? 'TRAILING_STOP' : 'STOP_LOSS', effStop);
        continue;
      }
      if (pos.tpPrice !== null && (pos.side === 'LONG' ? bar.open >= pos.tpPrice : bar.open <= pos.tpPrice)) {
        closePosition(i, bar.open, bar.openTime, t, 'TAKE_PROFIT', pos.tpPrice);
        continue;
      }

      const hasIntraBarFundingEvent =
        spec.execution.includeFunding &&
        perSym[i].fundingEvents.some(fe => fe.fundingTime > Math.max(bar.openTime, pos.entryTime) && fe.fundingTime <= bar.closeTime);

      // 2d. Intra-Bar Adverse Checks (Stop-Loss vs Liquidation ordered by proximity to bar.open; SL before TP conservatively!)
      const intraHitLiq = pos.side === 'LONG' ? bar.low <= liqPrice : bar.high >= liqPrice;
      const intraHitStop = effStop !== null && (pos.side === 'LONG' ? bar.low <= effStop : bar.high >= effStop);

      if (intraHitStop && intraHitLiq && effStop !== null) {
        if (hasIntraBarFundingEvent) intraBarFundingAmbiguityCount++;
        const stopFiresFirst = pos.side === 'LONG' ? effStop > liqPrice : effStop < liqPrice;
        if (stopFiresFirst) {
          closePosition(i, effStop, bar.closeTime, t, isTrailing ? 'TRAILING_STOP' : 'STOP_LOSS', effStop);
        } else {
          liquidationCount++;
          closePosition(i, liqPrice, bar.closeTime, t, 'LIQUIDATION', liqPrice);
        }
        continue;
      }
      if (intraHitLiq) {
        if (hasIntraBarFundingEvent) intraBarFundingAmbiguityCount++;
        liquidationCount++;
        closePosition(i, liqPrice, bar.closeTime, t, 'LIQUIDATION', liqPrice);
        continue;
      }
      if (intraHitStop && effStop !== null) {
        if (hasIntraBarFundingEvent) intraBarFundingAmbiguityCount++;
        closePosition(i, effStop, bar.closeTime, t, isTrailing ? 'TRAILING_STOP' : 'STOP_LOSS', effStop);
        continue;
      }

      // 2e. Take-Profit check (only if SL and LIQ did not trigger)
      if (pos.tpPrice !== null) {
        const hitTp = pos.side === 'LONG' ? bar.high >= pos.tpPrice : bar.low <= pos.tpPrice;
        if (hitTp) {
          if (hasIntraBarFundingEvent) intraBarFundingAmbiguityCount++;
          closePosition(i, pos.tpPrice, bar.closeTime, t, 'TAKE_PROFIT', pos.tpPrice);
          continue;
        }
      }

      // 2f. Position survived intra-bar price exits -> settle any funding within (bar.openTime, bar.closeTime]
      settleFundingForPos(i, bar.openTime, bar.closeTime, bar.close);

      // Update trailing stop peak/trough strictly AFTER bar t exit checks survive (used from bar t+1 onward!)
      if (bar.high > pos.peakPrice) pos.peakPrice = bar.high;
      if (bar.low < pos.troughPrice) pos.troughPrice = bar.low;

      // 2g. Max holding bars exit at bar t close
      if (spec.risk.maxHoldingBars !== null && t - pos.entryBarIdx >= spec.risk.maxHoldingBars) {
        closePosition(i, bar.close, bar.closeTime, t, 'MAX_HOLDING', bar.close);
        continue;
      }
    }

    // Step 3: Evaluate bar t CLOSE signals -> schedule for bar t+1 OPEN
    if (t < totalBars - 1) {
      for (let i = 0; i < perSym.length; i++) {
        const s = perSym[i];
        const pos = positions[i];
        const longEntry =
          spec.direction !== 'SHORT_ONLY' && evaluateConditionNode(spec.entryLong, t, s.bars, s.indMap, s.fundingPctSeries);
        const longExit = evaluateConditionNode(spec.exitLong, t, s.bars, s.indMap, s.fundingPctSeries);
        const shortEntry =
          spec.direction !== 'LONG_ONLY' && evaluateConditionNode(spec.entryShort, t, s.bars, s.indMap, s.fundingPctSeries);
        const shortExit = evaluateConditionNode(spec.exitShort, t, s.bars, s.indMap, s.fundingPctSeries);

        if (pos?.side === 'LONG') {
          if (shortEntry) pendingSignal[i] = 'ENTER_SHORT';
          else if (longExit) pendingSignal[i] = 'EXIT';
        } else if (pos?.side === 'SHORT') {
          if (longEntry) pendingSignal[i] = 'ENTER_LONG';
          else if (shortExit) pendingSignal[i] = 'EXIT';
        } else {
          if (longEntry && !shortEntry) pendingSignal[i] = 'ENTER_LONG';
          else if (shortEntry && !longEntry) pendingSignal[i] = 'ENTER_SHORT';
        }
      }
    } else {
      for (let i = 0; i < perSym.length; i++) {
        if (positions[i]) {
          closePosition(i, perSym[i].bars[t].close, perSym[i].bars[t].closeTime, t, 'END_OF_SAMPLE');
        }
      }
    }

    // Step 4: Mark-to-market equity & aligned fair benchmark at bar t close
    let mtmEq = cash;
    let totalNotional = 0;
    let benchSum = 0;
    for (let i = 0; i < perSym.length; i++) {
      const px = perSym[i].bars[t].close;
      const pos = positions[i];
      if (pos) {
        mtmEq += pos.side === 'LONG' ? (px - pos.entryPrice) * pos.qty : (pos.entryPrice - px) * pos.qty;
        totalNotional += pos.qty * px;
      }
      benchSum += px / benchBasePrices[i];
    }
    mtmEq = Math.max(0, mtmEq);
    if (mtmEq > peakEquity) peakEquity = mtmEq;
    const ddMagPct = peakEquity > 0 ? ((peakEquity - mtmEq) / peakEquity) * 100 : 0;
    if (spec.risk.maxDrawdownCircuitBreakerPct !== null && ddMagPct >= spec.risk.maxDrawdownCircuitBreakerPct) {
      circuitBreakerTriggered = true;
    }

    // Benchmark starts at 0.00% on startIdx, then applies entry cost factor for t > startIdx
    const benchRatio = t === startIdx ? 1 : (benchSum / perSym.length) * benchEntryCostFactor;
    const benchRetPct = (benchRatio - 1) * 100;

    equityCurve.push({
      ts: commonTimes[t],
      equity: Number(mtmEq.toFixed(2)),
      returnPct: Number((((mtmEq - initialEquity) / initialEquity) * 100).toFixed(2)),
      benchmarkReturnPct: Number(benchRetPct.toFixed(2)),
      // Non-positive drawdown for underwater SVG rendering!
      drawdownPct: ddMagPct > 0 ? Number((-ddMagPct).toFixed(2)) : 0,
      leverage: mtmEq > 0 ? Number((totalNotional / mtmEq).toFixed(2)) : 0,
    });
  }

  const metrics = computeCoreMetrics(
    initialEquity,
    equityCurve,
    trades,
    spec.timeframe,
    totalTurnoverNotional,
    liquidationCount,
    circuitBreakerTriggered,
    rejectedOrders.length,
  );
  const symbolBreakdown = buildSymbolBreakdown(perSym.map(s => s.symbol), trades, initialEquity);

  fundingAudit.intraBarFundingAmbiguityCount = intraBarFundingAmbiguityCount;
  const benchmarkFundingCarryPct = spec.execution.includeFunding
    ? computeBenchmarkFundingCarryPct(perSym, simStartTs, simEndTs)
    : 0;
  const fundingAdjustedBenchmarkReturnPct = Number((metrics.benchmarkReturnPct + benchmarkFundingCarryPct).toFixed(2));
  const excessReturnVsFundingBenchPct = Number((metrics.totalReturnPct - fundingAdjustedBenchmarkReturnPct).toFixed(2));

  const benchmarkMeta: BenchmarkMeta = {
    kind: 'EQUAL_WEIGHT_BUY_AND_HOLD',
    symbols: perSym.map(s => s.symbol),
    rebalanced: false,
    costAdjusted: costAdjustBenchmark,
    includesFunding: spec.execution.includeFunding,
    benchmarkFundingCarryPct,
    fundingAdjustedBenchmarkReturnPct,
    excessReturnVsFundingBenchPct,
    anchorTs: simStartTs,
    noteZh: costAdjustBenchmark
      ? `等权买入持有基准（同起止时间、同标的池、首根收盘锚定 0%，计入同口径入场成本；纯价格基准 ${metrics.benchmarkReturnPct}%，计入 1×永续多头资金费 Carry (${benchmarkFundingCarryPct >= 0 ? '+' : ''}${benchmarkFundingCarryPct}%) 后基准为 ${fundingAdjustedBenchmarkReturnPct}%）。`
      : `等权买入持有基准（同起止时间、同标的池、首根收盘锚定 0%，未扣入场费；计入资金费 Carry 后基准为 ${fundingAdjustedBenchmarkReturnPct}%）。`,
  };

  return {
    metrics,
    equityCurve,
    trades,
    rejectedOrders,
    symbolBreakdown,
    fundingAudit,
    benchmarkMeta,
    effectiveBars: Math.max(0, totalBars - startIdx),
    startTs: simStartTs,
    endTs: simEndTs,
    fundingCoveragePct: fundingAudit.overallCoveragePct,
    missingBarGaps,
  };
}

export function simulateCrossSectionalPortfolio(
  spec: StrategySpecV1,
  datasets: LoadedSymbolData[],
  costMultiplier = 1,
  simOpts?: SimulationOptions,
): SimCoreOutput {
  const cs = spec.crossSectional!;
  const initialEquity = spec.execution.initialEquityUsdt;
  const feeRate = (spec.execution.commissionBpsPerSide * costMultiplier) / 10_000;
  const extraDelaySlip = (simOpts?.extraDelaySlippageBps ?? 0) / 10_000;
  const slipSpreadRate = ((spec.execution.slippageBps + spec.execution.spreadBps * 0.5) * costMultiplier) / 10_000 + extraDelaySlip;
  const executionDelayBars = simOpts?.executionDelayBars ?? 0;
  const liqFeeRate = LIQUIDATION_CLEARANCE_FEE_BPS / 10_000;
  const minNotionalUsdt = simOpts?.minNotionalUsdt ?? DEFAULT_MIN_NOTIONAL_USDT;
  const qtyStep = simOpts?.qtyStep;
  const priceTick = simOpts?.priceTick;
  const costAdjustBenchmark = simOpts?.costAdjustBenchmark ?? true;
  const mmr = Math.max(0.001, spec.risk.maintenanceMarginRate || 0.005);
  const warmup = estimateWarmupBars(spec);

  const commonTimes = findCommonBarTimes(datasets);
  const aligned = datasets.map(d => {
    const map = new Map(d.bars.map(b => [b.openTime, b]));
    const bars = commonTimes.map(ts => map.get(ts)!).filter(Boolean);
    const closes = bars.map(b => b.close);
    const rv24 = calcRvAnnPct(closes, 24, spec.timeframe);
    const fundingPct = alignFundingToBars(bars, d.funding, simOpts?.fundingPublishDelayMs ?? 0);
    const fundingEvents = [...d.funding].sort((a, b) => a.fundingTime - b.fundingTime);
    return { ...d, bars, closes, rv24, fundingPct, fundingEvents };
  });

  const totalBars = commonTimes.length;
  const startIdx = Math.min(Math.max(2, totalBars - 2), Math.max(2, warmup));
  const nSyms = aligned.length;
  const missingBarGaps = countBarGaps(commonTimes.slice(startIdx), spec.timeframe);

  // Precompute raw factor series per symbol (missing funding stays NaN — NEVER silently zeroed!)
  const factorValues: number[][][] = cs.factors.map(f =>
    aligned.map(sym => {
      const vals = new Array<number>(totalBars).fill(NaN);
      if (f.kind === 'cs_return_zscore' || f.kind === 'cs_momentum') {
        const lb = Math.max(1, f.lookbackBars);
        for (let t = lb; t < totalBars; t++) {
          if (sym.closes[t - lb] > 0) vals[t] = (sym.closes[t] - sym.closes[t - lb]) / sym.closes[t - lb];
        }
      } else if (f.kind === 'cs_trend_ema_ratio') {
        const fast = calcEma(sym.closes, f.fastBars ?? 12);
        const slow = calcEma(sym.closes, f.slowBars ?? Math.max(24, f.lookbackBars));
        for (let t = 0; t < totalBars; t++) {
          if (fast[t] !== null && slow[t] !== null && slow[t]! > 0) {
            vals[t] = (fast[t]! - slow[t]!) / slow[t]!;
          }
        }
      } else if (f.kind === 'cs_realized_vol') {
        const rv = calcRvAnnPct(sym.closes, Math.max(5, f.lookbackBars), spec.timeframe);
        for (let t = 0; t < totalBars; t++) if (rv[t] !== null) vals[t] = rv[t]!;
      } else if (f.kind === 'cs_funding_carry') {
        for (let t = 0; t < totalBars; t++) {
          const fr = sym.fundingPct[t];
          vals[t] = fr !== null && Number.isFinite(fr) ? -fr : NaN;
        }
      }
      return vals;
    }),
  );

  const simStartTs = totalBars > startIdx ? commonTimes[startIdx] : 0;
  const simEndTs = totalBars > 0 && aligned[0]?.bars[totalBars - 1] ? aligned[0].bars[totalBars - 1].closeTime : 0;
  const usesFundingSignal = cs.factors.some(f => f.kind === 'cs_funding_carry');
  const fundingAudit = auditFundingCoverage(aligned, simStartTs, simEndTs, spec.execution.includeFunding, usesFundingSignal);

  interface HeldLeg {
    side: 'LONG' | 'SHORT';
    qty: number;
    entryPrice: number;
    entryTime: number;
    entryBarIdx: number;
    entryFee: number;
    entrySlip: number;
    accFunding: number;
    lastSettledFundingTime: number;
  }

  const held: Array<HeldLeg | null> = aligned.map(() => null);
  let pendingWeights: number[] | null = null;
  let delayedWeights: number[] | null = null;
  const rejectedOrders: RejectedOrderRecord[] = [];
  let intraBarFundingAmbiguityCount = 0;
  let cash = initialEquity;
  let peakEquity = initialEquity;
  let circuitBreakerTriggered = false;
  let liquidationCount = 0;
  let totalTurnoverNotional = 0;
  let tradeSeq = 1;
  const trades: BacktestTradeRecord[] = [];
  const equityCurve: EquityPoint[] = [];

  const benchBase = aligned.map(s => Math.max(1e-9, s.bars[startIdx]?.close || s.bars[startIdx]?.open || 1));
  const benchEntryCostFactor = costAdjustBenchmark ? Math.max(0.5, 1 - (feeRate + slipSpreadRate)) : 1;

  const settleLegFunding = (idx: number, winStartExcl: number, winEndIncl: number, fallbackPx: number) => {
    const p = held[idx];
    if (!p || !spec.execution.includeFunding) return;
    const minTs = Math.max(winStartExcl, p.entryTime, p.lastSettledFundingTime);
    for (const fe of aligned[idx].fundingEvents) {
      if (fe.fundingTime > minTs && fe.fundingTime <= winEndIncl) {
        const markPx = fe.markPrice && fe.markPrice > 0 ? fe.markPrice : fallbackPx;
        const markNotional = p.qty * markPx;
        const flow = p.side === 'LONG' ? -markNotional * fe.fundingRate : markNotional * fe.fundingRate;
        cash += flow;
        p.accFunding += flow;
        p.lastSettledFundingTime = fe.fundingTime;
      }
    }
  };

  const closeLeg = (idx: number, rawPx: number, ts: number, t: number, reason: BacktestTradeRecord['exitReason']) => {
    const pos = held[idx];
    if (!pos) return;
    const cleanRaw = quantizePrice(Math.max(1e-9, rawPx), priceTick);
    const fillPx =
      reason === 'LIQUIDATION'
        ? cleanRaw
        : quantizePrice(
            pos.side === 'LONG' ? cleanRaw * (1 - slipSpreadRate) : cleanRaw * (1 + slipSpreadRate),
            priceTick,
          );
    const exitNotional = pos.qty * fillPx;
    const exitFee = reason === 'LIQUIDATION' ? 0 : exitNotional * feeRate;
    const liquidationFee = reason === 'LIQUIDATION' ? exitNotional * liqFeeRate : 0;
    const exitSlip = pos.qty * Math.abs(cleanRaw - fillPx);
    const gross = pos.side === 'LONG' ? (fillPx - pos.entryPrice) * pos.qty : (pos.entryPrice - fillPx) * pos.qty;
    const net = gross - pos.entryFee - exitFee - liquidationFee + pos.accFunding;
    cash += gross - exitFee - liquidationFee;
    totalTurnoverNotional += exitNotional;
    const entryNotional = pos.qty * pos.entryPrice;
    trades.push({
      id: `T${tradeSeq++}`,
      symbol: aligned[idx].symbol,
      side: pos.side,
      entryTime: pos.entryTime,
      exitTime: ts,
      entryPrice: Number(pos.entryPrice.toFixed(6)),
      exitPrice: Number(fillPx.toFixed(6)),
      rawFillPrice: Number(cleanRaw.toFixed(6)),
      qty: Number(pos.qty.toFixed(6)),
      notionalUsdt: Number(entryNotional.toFixed(2)),
      grossPnlUsdt: Number(gross.toFixed(2)),
      feeUsdt: Number((pos.entryFee + exitFee).toFixed(2)),
      slippageUsdt: Number((pos.entrySlip + exitSlip).toFixed(2)),
      fundingUsdt: Number(pos.accFunding.toFixed(2)),
      ...(liquidationFee > 0 ? { liquidationFeeUsdt: Number(liquidationFee.toFixed(2)) } : {}),
      netPnlUsdt: Number(net.toFixed(2)),
      returnPct: entryNotional > 0 ? Number(((net / entryNotional) * 100).toFixed(2)) : 0,
      holdingBars: Math.max(1, t - pos.entryBarIdx),
      exitReason: reason,
    });
    held[idx] = null;
  };

  for (let t = startIdx; t < totalBars; t++) {
    // 0. Boundary funding settlement (prevCloseTime, bar.openTime] for positions held from t-1
    for (let i = 0; i < nSyms; i++) {
      if (held[i]) {
        const bar = aligned[i].bars[t];
        const prevClose = t > 0 ? aligned[i].bars[t - 1].closeTime : bar.openTime - 1;
        settleLegFunding(i, prevClose, bar.openTime, bar.open);
      }
    }

    // 1. Rebalance at bar t OPEN based on bar t-1 (or bar t-2 under +1 bar delay) close weights
    let targetWToApply: number[] | null;
    if (executionDelayBars > 0) {
      targetWToApply = delayedWeights;
      delayedWeights = pendingWeights;
      pendingWeights = null;
    } else {
      targetWToApply = pendingWeights;
      pendingWeights = null;
    }
    if (targetWToApply) {
      const targetW = targetWToApply;

      for (let i = 0; i < nSyms; i++) {
        const cur = held[i];
        const tw = circuitBreakerTriggered ? 0 : targetW[i];
        if (cur && (tw === 0 || (cur.side === 'LONG' && tw < 0) || (cur.side === 'SHORT' && tw > 0))) {
          const bar = aligned[i].bars[t];
          if (bar.volume > 0 && bar.open > 0) {
            closeLeg(i, bar.open, bar.openTime, t, 'REBALANCE');
          } else {
            rejectedOrders.push({
              ts: bar.openTime,
              symbol: aligned[i].symbol,
              side: 'EXIT',
              reason: bar.open <= 0 ? 'INVALID_PRICE' : 'ZERO_VOLUME_BAR',
              fillRejectionStage: bar.open <= 0 ? 'PRE_TRADE_CONSTRAINT' : 'EXECUTION_BAR_NO_TRADE_ACTIVITY',
              detail: '调仓平仓受执行 K 线 0 成交量或非法开盘价阻断',
            });
          }
        }
      }

      let eqOpen = cash;
      for (let i = 0; i < nSyms; i++) {
        const p = held[i];
        if (!p) continue;
        const px = aligned[i].bars[t].open;
        eqOpen += p.side === 'LONG' ? (px - p.entryPrice) * p.qty : (p.entryPrice - px) * p.qty;
      }

      if (eqOpen > minNotionalUsdt * 2 && !circuitBreakerTriggered) {
        const grossBudget = eqOpen * Math.min(spec.risk.maxLeverage, spec.sizing.fixedFraction || 0.9);
        for (let i = 0; i < nSyms; i++) {
          const tw = targetW[i];
          if (Math.abs(tw) < 0.01) continue;
          const bar = aligned[i].bars[t];
          const side: 'LONG' | 'SHORT' = tw > 0 ? 'LONG' : 'SHORT';
          if (bar.open <= 0 || !Number.isFinite(bar.open)) {
            rejectedOrders.push({ ts: bar.openTime, symbol: aligned[i].symbol, side, reason: 'INVALID_PRICE', fillRejectionStage: 'PRE_TRADE_CONSTRAINT', detail: `bar.open=${bar.open}` });
            continue;
          }
          if (bar.volume <= 0 || !Number.isFinite(bar.volume)) {
            rejectedOrders.push({ ts: bar.openTime, symbol: aligned[i].symbol, side, reason: 'ZERO_VOLUME_BAR', fillRejectionStage: 'EXECUTION_BAR_NO_TRADE_ACTIVITY', detail: '执行 K 线全区间 0 成交量，不可成交' });
            continue;
          }
          const wantNotional = Math.abs(tw) * grossBudget;
          if (wantNotional < minNotionalUsdt) {
            rejectedOrders.push({ ts: bar.openTime, symbol: aligned[i].symbol, side, reason: 'BELOW_MIN_NOTIONAL', detail: `${wantNotional.toFixed(2)} < ${minNotionalUsdt}` });
            continue;
          }
          // Rebalance existing same-side leg if weight drifted significantly (>20% relative difference)
          if (held[i]) {
            const curNotional = held[i]!.qty * bar.open;
            if (Math.abs(curNotional - wantNotional) / Math.max(1, wantNotional) > 0.2) {
              closeLeg(i, bar.open, bar.openTime, t, 'REBALANCE');
            }
          }
          if (!held[i]) {
            const fillPx = quantizePrice(
              side === 'LONG' ? bar.open * (1 + slipSpreadRate) : bar.open * (1 - slipSpreadRate),
              priceTick,
            );
            const qty = quantizeDown(wantNotional / fillPx, qtyStep);
            const actualNotional = qty * fillPx;
            if (qty <= 0 || actualNotional < minNotionalUsdt) {
              rejectedOrders.push({ ts: bar.openTime, symbol: aligned[i].symbol, side, reason: 'EXCEEDS_QTY_STEP', detail: `步长取整后不足 ${minNotionalUsdt} USDT` });
              continue;
            }
            const fee = actualNotional * feeRate;
            const slip = qty * Math.abs(fillPx - bar.open);
            cash -= fee;
            totalTurnoverNotional += actualNotional;
            held[i] = {
              side,
              qty,
              entryPrice: fillPx,
              entryTime: bar.openTime,
              entryBarIdx: t,
              entryFee: fee,
              entrySlip: slip,
              accFunding: 0,
              lastSettledFundingTime: bar.openTime,
            };
          }
        }
      }
    }

    // 2. Conservative Intra-Bar Cross-Margin Liquidation Check (checks worst-case bar.low for LONG, bar.high for SHORT!)
    let worstPortfolioEq = cash;
    let worstPortfolioNotional = 0;
    for (let i = 0; i < nSyms; i++) {
      const p = held[i];
      if (!p) continue;
      const wpx = p.side === 'LONG' ? aligned[i].bars[t].low : aligned[i].bars[t].high;
      worstPortfolioEq += p.side === 'LONG' ? (wpx - p.entryPrice) * p.qty : (p.entryPrice - wpx) * p.qty;
      worstPortfolioNotional += p.qty * wpx;
    }
    if (worstPortfolioNotional > 0 && worstPortfolioEq <= worstPortfolioNotional * mmr) {
      liquidationCount++;
      for (let i = 0; i < nSyms; i++) {
        const p = held[i];
        if (!p) continue;
        const bar = aligned[i].bars[t];
        if (
          spec.execution.includeFunding &&
          aligned[i].fundingEvents.some(fe => fe.fundingTime > Math.max(bar.openTime, p.entryTime) && fe.fundingTime <= bar.closeTime)
        ) {
          intraBarFundingAmbiguityCount++;
        }
        const wpx = p.side === 'LONG' ? bar.low : bar.high;
        closeLeg(i, wpx, bar.closeTime, t, 'LIQUIDATION');
      }
    }

    // 3. Real funding settlement during (bar.openTime, bar.closeTime] for surviving legs
    for (let i = 0; i < nSyms; i++) {
      if (held[i]) {
        const bar = aligned[i].bars[t];
        settleLegFunding(i, bar.openTime, bar.closeTime, bar.close);
      }
    }

    // 4. Rebalance decision at bar t CLOSE -> executes at bar t+1 OPEN
    if (t < totalBars - 1 && (t - startIdx) % cs.rebalanceEveryBars === 0) {
      const composite = new Array<number>(nSyms).fill(0);
      const validWeightSum = new Array<number>(nSyms).fill(0);
      const zMatrix: number[][] = [];
      for (let fi = 0; fi < cs.factors.length; fi++) {
        const raw = aligned.map((_, si) => factorValues[fi][si][t]);
        const valid = raw.filter(v => Number.isFinite(v));
        const mean = valid.length > 0 ? valid.reduce((s, v) => s + v, 0) / valid.length : 0;
        const sd = valid.length > 1 ? Math.sqrt(valid.reduce((s, v) => s + (v - mean) ** 2, 0) / (valid.length - 1)) : 0;
        const zs = raw.map(v => (Number.isFinite(v) && sd > 1e-12 ? (v - mean) / sd : NaN));
        zMatrix.push(zs);
        for (let si = 0; si < nSyms; si++) {
          if (Number.isFinite(zs[si])) {
            composite[si] += zs[si] * cs.factors[fi].weight;
            validWeightSum[si] += Math.abs(cs.factors[fi].weight);
          }
        }
      }
      // Symbols with ZERO valid factor observations are marked NaN and excluded from ranking
      const finalScore = composite.map((c, si) => (validWeightSum[si] > 0 ? c : NaN));

      const rawW = new Array<number>(nSyms).fill(0);
      if (cs.mode === 'ZSCORE_MEAN_REVERSION') {
        const z0 = zMatrix[0] ?? finalScore;
        for (let si = 0; si < nSyms; si++) {
          if (!Number.isFinite(z0[si])) continue;
          if (z0[si] >= cs.zscoreEntryThreshold && cs.longShortMode === 'LONG_SHORT') {
            rawW[si] = -1;
          } else if (z0[si] <= -cs.zscoreEntryThreshold) {
            rawW[si] = 1;
          } else if (held[si] && Math.abs(z0[si]) > cs.zscoreExitThreshold) {
            rawW[si] = held[si]!.side === 'LONG' ? 1 : -1;
          }
        }
      } else {
        const ranked = finalScore
          .map((score, si) => ({ si, score }))
          .filter(x => Number.isFinite(x.score))
          .sort((a, b) => b.score - a.score);
        if (ranked.length >= 2) {
          const legCount = Math.max(1, Math.floor(ranked.length * (cs.topBottomFraction || 0.25)));
          for (let k = 0; k < legCount; k++) rawW[ranked[k].si] = 1;
          if (cs.longShortMode === 'LONG_SHORT') {
            for (let k = 0; k < legCount; k++) rawW[ranked[ranked.length - 1 - k].si] = -1;
          }
        }
      }

      let sumAbs = 0;
      for (let si = 0; si < nSyms; si++) {
        if (rawW[si] !== 0 && cs.weighting === 'INVERSE_VOL') {
          const rv = Math.max(15, aligned[si].rv24[t] ?? 50);
          rawW[si] = rawW[si] / rv;
        }
        sumAbs += Math.abs(rawW[si]);
      }
      if (sumAbs > 1e-9) {
        for (let si = 0; si < nSyms; si++) rawW[si] /= sumAbs;
      }
      pendingWeights = rawW;
    } else if (t === totalBars - 1) {
      for (let i = 0; i < nSyms; i++) {
        if (held[i]) closeLeg(i, aligned[i].bars[t].close, aligned[i].bars[t].closeTime, t, 'END_OF_SAMPLE');
      }
    }

    // 5. Mark-to-market equity at bar t close
    let mtmEq = cash;
    let totalNotional = 0;
    let benchSum = 0;
    for (let i = 0; i < nSyms; i++) {
      const px = aligned[i].bars[t].close;
      const p = held[i];
      if (p) {
        mtmEq += p.side === 'LONG' ? (px - p.entryPrice) * p.qty : (p.entryPrice - px) * p.qty;
        totalNotional += p.qty * px;
      }
      benchSum += px / benchBase[i];
    }
    mtmEq = Math.max(0, mtmEq);
    if (mtmEq > peakEquity) peakEquity = mtmEq;
    const ddMagPct = peakEquity > 0 ? ((peakEquity - mtmEq) / peakEquity) * 100 : 0;
    if (spec.risk.maxDrawdownCircuitBreakerPct !== null && ddMagPct >= spec.risk.maxDrawdownCircuitBreakerPct) {
      circuitBreakerTriggered = true;
    }

    const benchRatio = t === startIdx ? 1 : (benchSum / nSyms) * benchEntryCostFactor;
    const benchRetPct = (benchRatio - 1) * 100;

    equityCurve.push({
      ts: commonTimes[t],
      equity: Number(mtmEq.toFixed(2)),
      returnPct: Number((((mtmEq - initialEquity) / initialEquity) * 100).toFixed(2)),
      benchmarkReturnPct: Number(benchRetPct.toFixed(2)),
      drawdownPct: ddMagPct > 0 ? Number((-ddMagPct).toFixed(2)) : 0,
      leverage: mtmEq > 0 ? Number((totalNotional / mtmEq).toFixed(2)) : 0,
    });
  }

  const metrics = computeCoreMetrics(
    initialEquity,
    equityCurve,
    trades,
    spec.timeframe,
    totalTurnoverNotional,
    liquidationCount,
    circuitBreakerTriggered,
    rejectedOrders.length,
  );
  const symbolBreakdown = buildSymbolBreakdown(aligned.map(s => s.symbol), trades, initialEquity);

  fundingAudit.intraBarFundingAmbiguityCount = intraBarFundingAmbiguityCount;
  const benchmarkFundingCarryPct = spec.execution.includeFunding
    ? computeBenchmarkFundingCarryPct(aligned, simStartTs, simEndTs)
    : 0;
  const fundingAdjustedBenchmarkReturnPct = Number((metrics.benchmarkReturnPct + benchmarkFundingCarryPct).toFixed(2));
  const excessReturnVsFundingBenchPct = Number((metrics.totalReturnPct - fundingAdjustedBenchmarkReturnPct).toFixed(2));

  const benchmarkMeta: BenchmarkMeta = {
    kind: 'EQUAL_WEIGHT_BUY_AND_HOLD',
    symbols: aligned.map(s => s.symbol),
    rebalanced: false,
    costAdjusted: costAdjustBenchmark,
    includesFunding: spec.execution.includeFunding,
    benchmarkFundingCarryPct,
    fundingAdjustedBenchmarkReturnPct,
    excessReturnVsFundingBenchPct,
    anchorTs: simStartTs,
    noteZh: costAdjustBenchmark
      ? `等权买入持有基准（同起止时间、同标的池、首根收盘锚定 0%，计入同口径入场成本；纯价格基准 ${metrics.benchmarkReturnPct}%，计入 1×永续多头资金费 Carry (${benchmarkFundingCarryPct >= 0 ? '+' : ''}${benchmarkFundingCarryPct}%) 后基准为 ${fundingAdjustedBenchmarkReturnPct}%）。`
      : `等权买入持有基准（同起止时间、同标的池、首根收盘锚定 0%，未扣入场费；计入资金费 Carry 后基准为 ${fundingAdjustedBenchmarkReturnPct}%）。`,
  };

  return {
    metrics,
    equityCurve,
    trades,
    rejectedOrders,
    symbolBreakdown,
    fundingAudit,
    benchmarkMeta,
    effectiveBars: Math.max(0, totalBars - startIdx),
    startTs: simStartTs,
    endTs: simEndTs,
    fundingCoveragePct: fundingAudit.overallCoveragePct,
    missingBarGaps,
  };
}

function findCommonBarTimes(datasets: LoadedSymbolData[]): number[] {
  if (datasets.length === 0) return [];
  if (datasets.length === 1) return datasets[0].bars.map(b => b.openTime);
  const counts = new Map<number, number>();
  for (const d of datasets) {
    const seen = new Set<number>();
    for (const b of d.bars) {
      if (seen.has(b.openTime)) continue;
      seen.add(b.openTime);
      counts.set(b.openTime, (counts.get(b.openTime) ?? 0) + 1);
    }
  }
  const common: number[] = [];
  for (const [ts, c] of counts.entries()) {
    if (c === datasets.length) common.push(ts);
  }
  common.sort((a, b) => a - b);
  return common;
}

function buildSymbolBreakdown(symbols: string[], trades: BacktestTradeRecord[], initialEquity: number): SymbolContributionRow[] {
  return symbols.map(sym => {
    const st = trades.filter(t => t.symbol === sym);
    const wins = st.filter(t => t.netPnlUsdt > 0).length;
    const net = st.reduce((s, t) => s + t.netPnlUsdt, 0);
    const fee = st.reduce((s, t) => s + t.feeUsdt, 0);
    const fund = st.reduce((s, t) => s + t.fundingUsdt, 0);
    return {
      symbol: sym,
      tradeCount: st.length,
      winRatePct: st.length > 0 ? Number(((wins / st.length) * 100).toFixed(1)) : 0,
      netPnlUsdt: Number(net.toFixed(2)),
      returnContributionPct: initialEquity > 0 ? Number(((net / initialEquity) * 100).toFixed(2)) : 0,
      feeUsdt: Number(fee.toFixed(2)),
      fundingUsdt: Number(fund.toFixed(2)),
    };
  });
}

function runCore(
  spec: StrategySpecV1,
  datasets: LoadedSymbolData[],
  costMult = 1,
  simOpts?: SimulationOptions,
): SimCoreOutput {
  return spec.archetype === 'CROSS_SECTIONAL_PORTFOLIO'
    ? simulateCrossSectionalPortfolio(spec, datasets, costMult, simOpts)
    : simulateSingleAssetPortfolio(spec, datasets, costMult, simOpts);
}

// ---- 1D & 2D Parameter Sensitivity Analysis ----

interface ParamAxis {
  name: string;
  values: Array<{ label: string; value: number; isBase: boolean }>;
  apply: (draft: StrategySpecV1, v: number) => void;
}

function resolveSensitivityAxes(spec: StrategySpecV1): { x: ParamAxis | null; y: ParamAxis | null } {
  const axes: ParamAxis[] = [];

  if (spec.archetype === 'CROSS_SECTIONAL_PORTFOLIO' && spec.crossSectional) {
    if (spec.crossSectional.mode === 'ZSCORE_MEAN_REVERSION') {
      const baseVal = spec.crossSectional.zscoreEntryThreshold;
      axes.push({
        name: 'zscoreEntryThreshold',
        values: [
          { label: '-20%', value: Number(Math.max(0.5, baseVal * 0.8).toFixed(2)), isBase: false },
          { label: '基准', value: baseVal, isBase: true },
          { label: '+20%', value: Number(Math.min(4, baseVal * 1.2).toFixed(2)), isBase: false },
        ],
        apply: (d, v) => {
          d.crossSectional!.zscoreEntryThreshold = v;
        },
      });
    }
    const baseReb = spec.crossSectional.rebalanceEveryBars;
    axes.push({
      name: 'rebalanceEveryBars',
      values: [
        { label: '-25%', value: Math.max(1, Math.round(baseReb * 0.75)), isBase: false },
        { label: '基准', value: baseReb, isBase: true },
        { label: '+50%', value: Math.min(168, Math.max(baseReb + 1, Math.round(baseReb * 1.5))), isBase: false },
      ],
      apply: (d, v) => {
        d.crossSectional!.rebalanceEveryBars = v;
      },
    });
    if (axes.length < 2 && spec.crossSectional.factors.length > 0) {
      const baseLb = spec.crossSectional.factors[0].lookbackBars;
      axes.push({
        name: `${spec.crossSectional.factors[0].id}.lookbackBars`,
        values: [
          { label: '-25%', value: Math.max(2, Math.round(baseLb * 0.75)), isBase: false },
          { label: '基准', value: baseLb, isBase: true },
          { label: '+25%', value: Math.min(240, Math.max(baseLb + 1, Math.round(baseLb * 1.25))), isBase: false },
        ],
        apply: (d, v) => {
          d.crossSectional!.factors[0].lookbackBars = v;
        },
      });
    }
  } else {
    // Axis 1: first period indicator
    const idx1 = spec.indicators.findIndex(i => typeof i.params?.period === 'number');
    if (idx1 >= 0) {
      const ind1 = spec.indicators[idx1];
      const baseVal = ind1.params.period;
      axes.push({
        name: `${ind1.id}.period`,
        values: [
          { label: '-20%', value: Math.max(2, Math.round(baseVal * 0.8)), isBase: false },
          { label: '基准', value: baseVal, isBase: true },
          { label: '+20%', value: Math.min(240, Math.max(baseVal + 1, Math.round(baseVal * 1.2))), isBase: false },
        ],
        apply: (d, v) => {
          d.indicators[idx1].params.period = v;
        },
      });
    }
    // Axis 2: second distinct period indicator OR stopLossPct OR stopLossAtrMult OR fixedFraction
    const idx2 = spec.indicators.findIndex((i, k) => k !== idx1 && typeof i.params?.period === 'number');
    if (idx2 >= 0) {
      const ind2 = spec.indicators[idx2];
      const baseVal = ind2.params.period;
      axes.push({
        name: `${ind2.id}.period`,
        values: [
          { label: '-20%', value: Math.max(2, Math.round(baseVal * 0.8)), isBase: false },
          { label: '基准', value: baseVal, isBase: true },
          { label: '+20%', value: Math.min(240, Math.max(baseVal + 1, Math.round(baseVal * 1.2))), isBase: false },
        ],
        apply: (d, v) => {
          d.indicators[idx2].params.period = v;
        },
      });
    } else if (spec.risk.stopLossPct !== null) {
      const baseSl = spec.risk.stopLossPct;
      axes.push({
        name: 'risk.stopLossPct',
        values: [
          { label: '-25%', value: Number(Math.max(0.5, baseSl * 0.75).toFixed(2)), isBase: false },
          { label: '基准', value: baseSl, isBase: true },
          { label: '+25%', value: Number(Math.min(40, baseSl * 1.25).toFixed(2)), isBase: false },
        ],
        apply: (d, v) => {
          d.risk.stopLossPct = v;
        },
      });
    } else if (spec.risk.stopLossAtrMult !== null) {
      const baseAtr = spec.risk.stopLossAtrMult;
      axes.push({
        name: 'risk.stopLossAtrMult',
        values: [
          { label: '-25%', value: Number(Math.max(0.5, baseAtr * 0.75).toFixed(2)), isBase: false },
          { label: '基准', value: baseAtr, isBase: true },
          { label: '+25%', value: Number(Math.min(10, baseAtr * 1.25).toFixed(2)), isBase: false },
        ],
        apply: (d, v) => {
          d.risk.stopLossAtrMult = v;
        },
      });
    } else {
      const baseFrac = spec.sizing.fixedFraction;
      axes.push({
        name: 'sizing.fixedFraction',
        values: [
          { label: '-25%', value: Number(Math.max(0.1, baseFrac * 0.75).toFixed(2)), isBase: false },
          { label: '基准', value: baseFrac, isBase: true },
          { label: '+25%', value: Number(Math.min(spec.risk.maxLeverage, baseFrac * 1.25).toFixed(2)), isBase: false },
        ],
        apply: (d, v) => {
          d.sizing.fixedFraction = v;
        },
      });
    }
  }

  return { x: axes[0] ?? null, y: axes[1] ?? null };
}

function runParamSensitivityAndGrid(
  spec: StrategySpecV1,
  datasets: LoadedSymbolData[],
  baseMetrics: CoreBacktestMetrics,
  simOpts?: SimulationOptions,
): { points: ParamSensitivityPoint[]; grid: ParamSensitivityGrid | null } {
  const clone = (): StrategySpecV1 => JSON.parse(JSON.stringify(spec)) as StrategySpecV1;
  const { x, y } = resolveSensitivityAxes(spec);
  if (!x) return { points: [], grid: null };

  const points: ParamSensitivityPoint[] = x.values.map(xv => {
    if (xv.isBase) {
      return {
        label: xv.label,
        paramName: x.name,
        paramValue: xv.value,
        totalReturnPct: baseMetrics.totalReturnPct,
        sharpe: baseMetrics.sharpe,
        maxDrawdownPct: baseMetrics.maxDrawdownPct,
        tradeCount: baseMetrics.tradeCount,
      };
    }
    const s = clone();
    x.apply(s, xv.value);
    const r = runCore(s, datasets, 1, simOpts).metrics;
    return {
      label: xv.label,
      paramName: x.name,
      paramValue: xv.value,
      totalReturnPct: r.totalReturnPct,
      sharpe: r.sharpe,
      maxDrawdownPct: r.maxDrawdownPct,
      tradeCount: r.tradeCount,
    };
  });

  if (!y) return { points, grid: null };

  const cells: ParamSensitivityGridCell[] = [];
  for (let yi = 0; yi < y.values.length; yi++) {
    for (let xi = 0; xi < x.values.length; xi++) {
      const xv = x.values[xi];
      const yv = y.values[yi];
      const isBase = xv.isBase && yv.isBase;
      let m: CoreBacktestMetrics;
      if (isBase) {
        m = baseMetrics;
      } else if (yv.isBase) {
        const pt = points[xi];
        m = { ...baseMetrics, totalReturnPct: pt.totalReturnPct, sharpe: pt.sharpe, maxDrawdownPct: pt.maxDrawdownPct, tradeCount: pt.tradeCount };
      } else {
        const s = clone();
        x.apply(s, xv.value);
        y.apply(s, yv.value);
        m = runCore(s, datasets, 1, simOpts).metrics;
      }
      cells.push({
        xIndex: xi,
        yIndex: yi,
        xLabel: `${xv.label} (${xv.value})`,
        yLabel: `${yv.label} (${yv.value})`,
        xValue: xv.value,
        yValue: yv.value,
        isBase,
        totalReturnPct: m.totalReturnPct,
        sharpe: m.sharpe,
        maxDrawdownPct: m.maxDrawdownPct,
        tradeCount: m.tradeCount,
      });
    }
  }

  const sharpes = cells.map(c => c.sharpe);
  const posCount = cells.filter(c => c.sharpe > 0).length;
  const positiveSharpeSharePct = Number(((posCount / cells.length) * 100).toFixed(1));
  const sharpeSpread = Number((Math.max(...sharpes) - Math.min(...sharpes)).toFixed(2));
  const maxTrades = Math.max(...cells.map(c => c.tradeCount));

  let stabilityVerdict: ParamSensitivityGrid['stabilityVerdict'] = 'MODERATE';
  const failureConditionsZh: string[] = [];

  if (maxTrades < 5) {
    stabilityVerdict = 'INSUFFICIENT';
    failureConditionsZh.push('参数网格中成交笔数普遍偏低 (<5 笔)，不足以形成统计稳健性判断。');
  } else if (positiveSharpeSharePct >= 66 && sharpeSpread <= 2.5) {
    stabilityVerdict = 'ROBUST';
  } else if (positiveSharpeSharePct < 34 || (baseMetrics.sharpe > 0.5 && posCount <= 2)) {
    stabilityVerdict = 'FRAGILE';
    failureConditionsZh.push(`仅 ${posCount}/${cells.length} 组邻域参数保持正 Sharpe，存在明显的参数孤岛（尖峰过拟合）风险。`);
  }
  if (sharpeSpread > 3.0) {
    failureConditionsZh.push(`邻域 Sharpe 极差达 ${sharpeSpread}，策略对参数扰动高度敏感。`);
  }
  const worstCell = [...cells].sort((a, b) => a.totalReturnPct - b.totalReturnPct)[0];
  if (worstCell && worstCell.totalReturnPct < -15) {
    failureConditionsZh.push(
      `最差邻域组合 (${x.name}=${worstCell.xValue}, ${y.name}=${worstCell.yValue}) 收益降至 ${worstCell.totalReturnPct}%，最大回撤 ${worstCell.maxDrawdownPct}%。`,
    );
  }

  return {
    points,
    grid: {
      xParamName: x.name,
      yParamName: y.name,
      xLabels: x.values.map(v => `${v.label} (${v.value})`),
      yLabels: y.values.map(v => `${v.label} (${v.value})`),
      cells,
      positiveSharpeSharePct,
      sharpeSpread,
      stabilityVerdict,
      failureConditionsZh,
    },
  };
}

// ---- Public Orchestrator: Fetch Real Binance History & Execute Full Backtest ----

export async function loadHistoricalDataForSpec(spec: StrategySpecV1, endTimeMs?: number): Promise<LoadedSymbolData[]> {
  const limit = Math.min(2400, Math.max(160, spec.execution.lookbackBars));
  const neededHtfs = Array.from(
    new Set(
      spec.indicators
        .map(i => i.timeframe)
        .filter((tf): tf is SupportedTimeframe => Boolean(tf && tf !== spec.timeframe)),
    ),
  );
  const needsFunding =
    spec.execution.includeFunding ||
    spec.indicators.some(i => i.kind === 'funding_rate') ||
    Boolean(spec.crossSectional?.factors.some(f => f.kind === 'cs_funding_carry'));

  const loaded = await Promise.all(
    spec.symbols.map(async symbol => {
      const downloaded = await fetchBinanceKlinesPaginated(symbol, spec.timeframe, limit, endTimeMs);
      const bars = endTimeMs === undefined ? downloaded : downloaded.filter(bar => bar.closeTime <= endTimeMs);
      if (bars.length < 60) {
        return { symbol, bars, funding: [], htfBars: {} };
      }
      const startTs = bars[0]?.openTime ?? Date.now() - 30 * 86_400_000;
      const endTs = bars[bars.length - 1]?.closeTime ?? Date.now();

      let funding: FundingHistoryPoint[] = [];
      let fundingFetchStatus: 'OK' | 'FETCH_FAILED' = 'OK';
      let fundingDefaultIntervalHours = 8;
      let fundingError: string | undefined;

      if (needsFunding) {
        const fh = await fetchFundingHistoryRange(symbol, startTs, endTs);
        funding = fh.points;
        fundingFetchStatus = fh.fetchStatus;
        fundingDefaultIntervalHours = fh.defaultIntervalHours;
        fundingError = fh.errorMessage;
      }

      const htfBars: Partial<Record<SupportedTimeframe, RawBinanceKline[]>> = {};
      for (const htf of neededHtfs) {
        // Compute required HTF bars to cover exec window + HTF indicator warmup
        const ratio = Math.max(1, TIMEFRAME_MINUTES[htf] / TIMEFRAME_MINUTES[spec.timeframe]);
        const htfTarget = Math.min(1000, Math.max(120, Math.ceil(limit / ratio) + 120));
        htfBars[htf] = (await fetchBinanceKlinesPaginated(symbol, htf, htfTarget, endTs))
          .filter(bar => bar.closeTime <= endTs);
      }

      return {
        symbol,
        bars,
        funding,
        htfBars,
        fundingFetchStatus,
        fundingDefaultIntervalHours,
        fundingError,
      };
    }),
  );

  return loaded.filter(d => d.bars.length >= 60);
}

export function executeBacktestOnDatasets(
  spec: StrategySpecV1,
  datasets: LoadedSymbolData[],
  options: {
    versionNumber: number;
    runCostStress15x?: boolean;
    runCostStress2x?: boolean;
    runDelayStress?: boolean;
    runParamSensitivity?: boolean;
    priorTrialsCount?: number;
    simOptions?: SimulationOptions;
    pitUniverseStatus?: PitUniverseStatus;
  },
): BacktestRunResult {
  const t0 = performance.now();
  const validation = validateStrategySpec(spec);
  if (!validation.canBacktest) {
    throw new Error(`STRATEGY_VALIDATION_FAILED: ${validation.errors.map(e => e.messageZh).join('; ')}`);
  }
  if (datasets.length === 0) {
    throw new Error('NO_HISTORICAL_DATA_AVAILABLE');
  }

  const simOpts = options.simOptions;
  const executionFidelityTier: ExecutionFidelityTier =
    (simOpts?.executionDelayBars ?? 0) > 0 ? 'DELAY_ADJUSTED_OHLC' : 'CONSERVATIVE_OHLC_NEXT_OPEN';

  const run1x = runCore(spec, datasets, 1, simOpts);
  const run15x = options.runCostStress15x !== false ? runCore(spec, datasets, 1.5, simOpts) : null;
  const run2x = options.runCostStress2x !== false ? runCore(spec, datasets, 2, simOpts) : null;
  const runDelay1 =
    options.runDelayStress !== false && (simOpts?.executionDelayBars ?? 0) === 0
      ? runCore(spec, datasets, 1, { ...simOpts, executionDelayBars: 1 })
      : null;

  const equityCurve: EquityPoint[] = run1x.equityCurve.map((pt, idx) => ({
    ...pt,
    cost15xReturnPct: run15x?.equityCurve[idx]?.returnPct,
    cost2xReturnPct: run2x?.equityCurve[idx]?.returnPct,
  }));

  const sensResult =
    options.runParamSensitivity !== false
      ? runParamSensitivityAndGrid(spec, datasets, run1x.metrics, simOpts)
      : { points: [], grid: null };

  // Effective cumulative trials count (prior trials in session + current base run + sensitivity grid cells)
  const gridTrialCount = sensResult.grid ? Math.max(0, sensResult.grid.cells.length - 1) : sensResult.points.length;
  const effectiveTrialsCount = Math.max(1, (options.priorTrialsCount ?? 0) + 1 + gridTrialCount);

  // Purged & Embargoed IS / OOS 70/30 Split (embargo scales with holding horizon, cooldown, and rebalance cadence)
  let isOos: BacktestRunResult['isOos'] = null;
  const horizonAnchor = Math.max(
    run1x.metrics.avgHoldingBars || 4,
    spec.risk.cooldownBars || 0,
    spec.crossSectional?.rebalanceEveryBars ?? 0,
  );
  const embargoBars = Math.max(2, Math.min(24, Math.round(horizonAnchor)));
  if (equityCurve.length >= 40 + embargoBars) {
    const split = Math.floor(equityCurve.length * 0.7);
    const oosStart = Math.min(equityCurve.length - 10, split + embargoBars);
    const isSlice = equityCurve.slice(0, split);
    const oosSlice = equityCurve.slice(oosStart);
    isOos = {
      inSample: computeSplitMetrics('样本内 (IS 70%)', isSlice, run1x.trades, spec.timeframe, 0),
      outOfSample: computeSplitMetrics('探索样本外 (Purged OOS 30%)', oosSlice, run1x.trades, spec.timeframe, embargoBars),
      embargoBars,
      oosStats: computeOosStats(oosSlice, spec.timeframe, effectiveTrialsCount),
    };
  }

  // 4-Fold Fixed-Parameter Purged Rolling Evaluation (explicitly distinguished from per-fold re-optimized WFO)
  const walkForward: PeriodSplitMetrics[] = [];
  if (equityCurve.length >= 60 + embargoBars * 3) {
    const foldSize = Math.floor(equityCurve.length / 4);
    for (let f = 0; f < 4; f++) {
      const s = f === 0 ? 0 : Math.min(equityCurve.length - 5, f * foldSize + embargoBars);
      const e = f === 3 ? equityCurve.length : Math.max(s + 2, (f + 1) * foldSize);
      const splitMetrics = computeSplitMetrics(
        `Rolling Fold ${f + 1}`,
        equityCurve.slice(s, e),
        run1x.trades,
        spec.timeframe,
        f === 0 ? 0 : embargoBars,
      );
      splitMetrics.evaluationMode = 'FIXED_PARAM_ROLLING_EVALUATION';
      walkForward.push(splitMetrics);
    }
  }
  const walkForwardMeta = {
    evaluationMode: 'FIXED_PARAM_ROLLING_EVALUATION' as const,
    embargoBars,
    noteZh:
      '本 4 折拆分为固定参数滚动分段评估（Fixed-Parameter Rolling Evaluation，折间设 Purged Embargo 净空带），非每折重寻优的 Walk-Forward Optimization (WFO)，不构成参数自适应稳健性证明。',
  };

  const regimeBreakdown = computeRegimeBreakdown(equityCurve, spec.timeframe);

  // Determine real PIT universe status via loadUniverseCatalog (strict fail-closed)
  const pitUniverseStatus: PitUniverseStatus = options.pitUniverseStatus ??
    (loadUniverseCatalog().index20ContractPresent ? 'PIT_CONTRACT_LOADED' : 'NON_PIT_PUBLIC_REST_UNIVERSE');

  // Qualification status gate (never masks missing funding or severe sample defects as clean PASS)
  const qualificationReasonsZh: string[] = [];
  let qualificationStatus: QualificationStatus = 'QUALIFIED_RESEARCH';

  if (run1x.fundingAudit.enabled) {
    if (
      run1x.fundingAudit.overallStatus === 'FETCH_FAILED' ||
      (run1x.fundingAudit.overallStatus === 'MISSING' && run1x.fundingAudit.usesFundingSignal)
    ) {
      qualificationStatus = 'BLOCKED_FUNDING_UNAVAILABLE';
      qualificationReasonsZh.push(
        `资金费数据状态为 ${run1x.fundingAudit.overallStatus}（覆盖率 ${run1x.fundingAudit.overallCoveragePct}%），拒绝按 0 费率掩盖并阻断研究资格。`,
      );
    } else if (run1x.fundingAudit.overallCoveragePct < 80 || run1x.fundingAudit.overallStatus === 'MISSING') {
      qualificationStatus = 'DEGRADED_FUNDING_COVERAGE';
      qualificationReasonsZh.push(
        `资金费历史覆盖率仅 ${run1x.fundingAudit.overallCoveragePct}%（缺失 ${run1x.fundingAudit.missingSettlements} 次结算），净收益与 Carry 归因存在不确定性。`,
      );
    }
  }
  if (run1x.fundingAudit.intraBarFundingAmbiguityCount > 0) {
    qualificationReasonsZh.push(
      `存在 ${run1x.fundingAudit.intraBarFundingAmbiguityCount} 笔盘中触发止损/止盈/强平且所在 K 线内部含资金费结算时刻，OHLCV 粒度无法精确判定先后顺序。`,
    );
  }
  if (run1x.metrics.metricReliability !== 'SUFFICIENT') {
    if (qualificationStatus === 'QUALIFIED_RESEARCH') {
      qualificationStatus = 'LOW_SAMPLE_WARNING';
    }
    qualificationReasonsZh.push(
      run1x.metrics.tradeCount === 0
        ? '有效样本期内成交笔数为 0，策略未触发任何交易。'
        : `有效成交仅 ${run1x.metrics.tradeCount} 笔（有效 K 线 ${run1x.effectiveBars} 根），统计置信度有限。`,
    );
  }
  if (run1x.missingBarGaps > 0) {
    qualificationReasonsZh.push(`检测到 ${run1x.missingBarGaps} 根 K 线时间戳断点缺口（跨标的公共时间轴已严格交集对齐，未插值造假）。`);
  }

  // Five-dimensional Qualification Breakdown (explicitly separates engineering / data / statistical / economic / production)
  const engineeringPass =
    Number.isFinite(run1x.metrics.totalReturnPct) &&
    Number.isFinite(run1x.metrics.sharpe) &&
    Number.isFinite(run1x.metrics.maxDrawdownPct) &&
    equityCurve.length > 0;

  const dataStatus: 'QUALIFIED' | 'DEGRADED' | 'BLOCKED' =
    qualificationStatus === 'BLOCKED_FUNDING_UNAVAILABLE'
      ? 'BLOCKED'
      : qualificationStatus === 'DEGRADED_FUNDING_COVERAGE' ||
          run1x.missingBarGaps > 0 ||
          pitUniverseStatus !== 'PIT_CONTRACT_LOADED'
        ? 'DEGRADED'
        : 'QUALIFIED';

  const oosHacP = isOos?.oosStats.hacPValueOneSided ?? null;
  const oosBootP = isOos?.oosStats.blockBootstrapPValue ?? null;
  const oosDsr = isOos?.oosStats.dsrProbability ?? null;
  const statStatus: 'SUFFICIENT' | 'WEAK' | 'INSUFFICIENT' =
    run1x.metrics.tradeCount < 30 || oosHacP === null || oosBootP === null || oosDsr === null
      ? 'INSUFFICIENT'
      : isOos?.oosStats.significantRobustAt5Pct
        ? 'SUFFICIENT'
        : 'WEAK';

  const r1x = run1x.metrics.totalReturnPct;
  const r15x = run15x?.metrics.totalReturnPct ?? null;
  const r2x = run2x?.metrics.totalReturnPct ?? null;
  const excessVsFunding = run1x.benchmarkMeta.excessReturnVsFundingBenchPct;
  const econStatus: 'FEASIBLE' | 'MARGINAL' | 'UNPROFITABLE' =
    r1x > 0 && (r15x === null || r15x > 0) && run1x.metrics.sharpe >= 0.5 && run1x.metrics.tradeCount >= 10
      ? 'FEASIBLE'
      : r1x > 0
        ? 'MARGINAL'
        : 'UNPROFITABLE';

  const qualificationBreakdown: QualificationBreakdown = {
    engineeringValidity: {
      status: engineeringPass ? 'PASS' : 'FAIL',
      reasonZh: engineeringPass
        ? `因果回测与全部指标数值有限、零 NaN（${executionFidelityTier}）。`
        : '存在非有限指标或空净值曲线，工程校验失败。',
    },
    dataResearchQualification: {
      status: dataStatus,
      pitUniverseStatus,
      fundingCoveragePct: run1x.fundingAudit.overallCoveragePct,
      missingBarGaps: run1x.missingBarGaps,
      reasonZh:
        dataStatus === 'BLOCKED'
          ? `资金费数据不可用（${run1x.fundingAudit.overallStatus}），数据研究资格阻断。`
          : pitUniverseStatus !== 'PIT_CONTRACT_LOADED'
            ? `资金费覆盖 ${run1x.fundingAudit.overallCoveragePct}%、缺口 ${run1x.missingBarGaps}；缺失本地 PIT Index20 合约，当前基于公共 REST 标的子集（存在潜在幸存者偏差，降级标注）。`
            : `资金费覆盖 ${run1x.fundingAudit.overallCoveragePct}%，K 线缺口 ${run1x.missingBarGaps}，PIT 合约已加载。`,
    },
    statisticalSufficiency: {
      status: statStatus,
      tradeCount: run1x.metrics.tradeCount,
      hacPValueOneSided: oosHacP,
      blockBootstrapPValue: oosBootP,
      dsrProbability: oosDsr,
      effectiveTrialsCount,
      reasonZh:
        statStatus === 'SUFFICIENT'
          ? `成交 ${run1x.metrics.tradeCount} 笔，探索 OOS 同时通过 HAC (p=${oosHacP})、Block Bootstrap (p=${oosBootP}) 与 DSR (${((oosDsr ?? 0) * 100).toFixed(1)}%, N=${effectiveTrialsCount})。`
          : statStatus === 'WEAK'
            ? `成交 ${run1x.metrics.tradeCount} 笔，但探索 OOS 未同时通过 HAC / Block Bootstrap / 多重检验 DSR（N=${effectiveTrialsCount}）稳健显著门槛。`
            : `成交 ${run1x.metrics.tradeCount} 笔（<30 笔稳健样本下限）或样本外长度不足，统计学证据不充分。`,
    },
    economicFeasibilityAfterCosts: {
      status: econStatus,
      netReturn1xPct: r1x,
      netReturn15xPct: r15x,
      netReturn2xPct: r2x,
      excessVsFundingBenchPct: excessVsFunding,
      reasonZh:
        econStatus === 'FEASIBLE'
          ? `1× 净收益 ${r1x}%、1.5× ${r15x ?? '--'}%、相对含资金费永续基准超额 ${excessVsFunding >= 0 ? '+' : ''}${excessVsFunding}%，具备进一步样本外验证价值。`
          : econStatus === 'MARGINAL'
            ? `1× 净收益微正（${r1x}%）但经 1.5× 成本放大或 Sharpe 不足 0.5，成本敏感度偏高。`
            : `扣成本后 1× 净收益 ${r1x}%（2× ${r2x ?? '--'}%），当前参数下不具备净成本经济可行性。`,
    },
    productionAuthority: {
      status: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY',
      reasonZh: '离线研究回测永不构成实盘下单或策略认证授权；须独立通过预注册一次性 Holdout、正式认证与人工审批。',
    },
  };

  const dataFingerprintSha256 = computeDatasetsFingerprint(datasets);

  const timeSemantics: TimeSemanticsContract = {
    barOpenTimeRule: 'K 线开盘 UTC 毫秒时间戳 (openTime)',
    barCloseTimeRule: 'K 线收盘 UTC 毫秒时间戳 (closeTime)，严格过滤未收盘实时 K 线',
    dataAvailableTimeRule: `T_available = closeTime + publishDelayMs (HTF=${simOpts?.htfPublishDelayMs ?? 0}ms, Funding=${simOpts?.fundingPublishDelayMs ?? 0}ms)`,
    signalGenerationTimeRule: '仅在执行周期 K 线收盘时刻 t (bar[t].closeTime) 读取满足 T_available <= T_signal 的历史数据',
    orderSubmissionTimeRule: '收盘信号确认后排入执行队列（默认 bar[t+1].open；+1 延迟压力下排入 bar[t+2].open）',
    executionTimeRule: `在 bar[t+${1 + (simOpts?.executionDelayBars ?? 0)}].openTime 按开盘价 ± (滑点 + 半价差) 成交`,
    executionFidelityTier,
    executionDelayBars: simOpts?.executionDelayBars ?? 0,
    htfPublishDelayMs: simOpts?.htfPublishDelayMs ?? 0,
    fundingPublishDelayMs: simOpts?.fundingPublishDelayMs ?? 0,
    sameBarExitRule: '开盘跳空优先按 bar.open 成交；盘内按触发距开盘远近区分 SL/强平，同 K 线 SL+TP 保守先触发 SL；移动止损仅用 t-1 及之前高/低点',
    zeroVolumeBarRule: '仅当执行 K 线全区间成交量为 0 时按交易所无撮合成交拒单（EXECUTION_BAR_NO_TRADE_ACTIVITY），绝不用未来成交量做事前信号筛选',
  };

  return {
    runId: `BT-${Date.now().toString(36).toUpperCase()}`,
    specId: spec.id,
    specHash: computeSpecHash(spec),
    versionNumber: options.versionNumber,
    executedAt: Date.now(),
    elapsedMs: Number((performance.now() - t0).toFixed(1)),
    executionAuthority: 'OFFLINE_RESEARCH_ONLY',
    engineVersion: BACKTEST_ENGINE_VERSION,
    costModelVersion: COST_MODEL_VERSION,
    executionFidelityTier,
    dataTier: 'OHLCV_KLINES_AND_SETTLED_FUNDING',
    marginModel: 'SIMPLIFIED_CROSS_MARGIN_OHLC_CONSERVATIVE',
    qualificationStatus,
    qualificationReasonsZh,
    qualificationBreakdown,
    timeSemantics,
    benchmarkMeta: run1x.benchmarkMeta,
    fundingAudit: run1x.fundingAudit,
    environmentMeta: {
      nodeVersion: process.version,
      platform: process.platform,
    },
    dataSnapshot: {
      source: 'binance_fapi_closed_klines',
      dataFingerprintSha256,
      symbols: datasets.map(d => d.symbol),
      timeframe: spec.timeframe,
      barCount: datasets[0]?.bars.length ?? 0,
      warmupBars: validation.warmupBars,
      effectiveBars: run1x.effectiveBars,
      startTs: run1x.startTs,
      endTs: run1x.endTs,
      fundingCoveragePct: run1x.fundingCoveragePct,
      missingBarGaps: run1x.missingBarGaps,
      pitUniverseStatus,
      noLookaheadVerified: true,
    },
    metrics1x: run1x.metrics,
    metrics15x: run15x?.metrics ?? null,
    metrics2x: run2x?.metrics ?? null,
    delayStress1Bar: runDelay1?.metrics ?? null,
    isOos,
    walkForward,
    walkForwardMeta,
    regimeBreakdown,
    paramSensitivity: sensResult.points,
    paramSensitivityGrid: sensResult.grid,
    symbolBreakdown: run1x.symbolBreakdown,
    rejectedOrders: run1x.rejectedOrders,
    equityCurve,
    trades: run1x.trades,
  };
}

export async function runLiveHistoricalBacktestWithSnapshot(
  spec: StrategySpecV1,
  options: {
    versionNumber: number;
    runCostStress15x?: boolean;
    runCostStress2x?: boolean;
    runDelayStress?: boolean;
    runParamSensitivity?: boolean;
    priorTrialsCount?: number;
    simOptions?: SimulationOptions;
    pitUniverseStatus?: PitUniverseStatus;
    endTimeMs?: number;
  },
): Promise<{ run: BacktestRunResult; datasets: LoadedSymbolData[] }> {
  const datasets = await loadHistoricalDataForSpec(spec, options.endTimeMs);
  if (options.endTimeMs !== undefined && datasets.length !== spec.symbols.length) {
    throw new Error('NO_HISTORICAL_DATA: insufficient closed bars for one or more requested symbols');
  }
  const run = executeBacktestOnDatasets(spec, datasets, options);
  return { run, datasets };
}

export async function runLiveHistoricalBacktest(
  spec: StrategySpecV1,
  options: {
    versionNumber: number;
    runCostStress15x?: boolean;
    runCostStress2x?: boolean;
    runDelayStress?: boolean;
    runParamSensitivity?: boolean;
    priorTrialsCount?: number;
    simOptions?: SimulationOptions;
    pitUniverseStatus?: PitUniverseStatus;
    endTimeMs?: number;
  },
): Promise<BacktestRunResult> {
  const { run } = await runLiveHistoricalBacktestWithSnapshot(spec, options);
  return run;
}
