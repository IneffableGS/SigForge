/**
 * Layer 3 / M3: Shared-Capital Cross-Sectional Portfolio Backtest Engine (`sigforge.cs_portfolio_engine.v1`).
 *
 * Reuses `historicalArchiveStore.ts`, `factorLibrary.ts`, `multiFactorFusionEngine.ts`,
 * `researchContracts.ts`, and `experimentRegistry.ts` (zero duplicate contract/ledger engines).
 *
 * Accounting guarantees:
 * - Single shared equity pool ($100,000 initial capital) across all 96 unbalanced PIT contracts.
 * - Strictly causal next-bar-open execution (`t` close -> `t + executionDelayBars` open).
 * - Exact settled perpetual funding cashflows per held position per bar (long pays +, short receives +).
 * - Real delisting exit settlement at `bars[lastValidIdx].close` with exit fee/slippage.
 * - Explicit algebraic PnL identity: netPnl = pricePnl + fundingPnl - feeSlippagePnl - marketImpactPnl.
 * - Supports LONG_ONLY, LONG_SHORT, BETA_NEUTRAL (with explicit infeasibility handling), VOL_TARGET,
 *   weighting schemes (EQUAL_WEIGHT, INVERSE_VOL, RISK_BUDGET_F08), and turnover buffer bands.
 *
 * Strictly OFFLINE_RESEARCH_ONLY: never grants execution authority or production strategy numbering.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {
  defaultHistoricalArchiveStore,
  type ArchiveInterval,
  type HistoricalArchiveStore,
  type UnbalancedPanel,
} from '../data/historicalArchiveStore';
import { computeFactorPanel, loadFactorResearchContract, type ComputedFactorPanel } from './factorLibrary';
import {
  computeCausalMarketRegimes,
  computeTradableForwardReturnsAndFunding,
  DEFAULT_RESEARCH_ARTIFACTS_DIR,
} from './factorResearchEngine';
import {
  computeMultiFactorModelPanel,
  getMultiFactorModelSpec,
  type ComputedMultiFactorPanel,
} from './multiFactorFusionEngine';
import { computeDeflatedSharpeRatio } from '../researchContracts';
import { defaultExperimentRegistry } from '../experimentRegistry';
import { computePearson, mean, median, sampleStd } from '../math/statsPrimitives';

export const PORTFOLIO_ENGINE_VERSION = 'sigforge.cs_portfolio_engine.v1.1-m4r';

export type PortfolioConstructionMode = 'LONG_ONLY' | 'LONG_SHORT' | 'BETA_NEUTRAL' | 'VOL_TARGET';
export type PortfolioWeightingScheme = 'EQUAL_WEIGHT' | 'INVERSE_VOL' | 'RISK_BUDGET_F08';
export type CandidateFamilyId =
  | 'CAND-CS-MFMT'
  | 'CAND-CS-FLOW'
  | 'CAND-CS-CROWD'
  | 'CAND-CS-SECTOR'
  | 'CAND-CS-REV'
  | 'CAND-CS-MF-CRYPTO';

export interface PortfolioBacktestConfig {
  strategyId: string;
  familyId: CandidateFamilyId;
  label: string;
  modelId: string;
  interval: ArchiveInterval;
  rebalanceDays: number;
  construction: PortfolioConstructionMode;
  weighting: PortfolioWeightingScheme;
  initialCapitalUsd?: number;
  costBpsRoundTrip?: number;
  executionDelayBars?: number; // 1 = next bar open (default), 2 = +1 bar delay stress
  quantilePct?: number; // 0.20 = top/bottom 20%
  turnoverBufferPct?: number; // e.g. 0.08 buffer around quantile cutoff
  maxGrossLeverage?: number; // default 1.0 (1.2 for BETA_NEUTRAL/VOL_TARGET)
  maxSingleWeight?: number; // default 0.12
  targetAnnVolPct?: number; // default 20% for VOL_TARGET
  impactCoeffBps?: number; // sqrt market impact coefficient (default 25 bps @ 100% ADV)
}

export interface PortfolioAttribution {
  initialCapitalUsd: number;
  endingEquityUsd: number;
  netPnlUsd: number;
  pricePnlUsd: number;
  fundingPnlUsd: number;
  feeSlippagePnlUsd: number;
  marketImpactPnlUsd: number;
  longLegPnlUsd: number;
  shortLegPnlUsd: number;
  /** Verification residual: netPnlUsd - (pricePnlUsd + fundingPnlUsd - feeSlippagePnlUsd - marketImpactPnlUsd). Must be ~0. */
  accountingResidualUsd: number;
  /** Independent double-entry cash + realized + mark-to-market unrealized ledger check vs attributed equity (non-tautological). */
  independentLedgerResidualUsd?: number;
  endingCashUsd?: number;
  realizedPnlUsd?: number;
  unrealizedPnlUsd?: number;
  maxMarginUtilizationPct?: number;
  liquidationEventsCount?: number;
  missingFundingAudit?: {
    heldPositionBars: number;
    missingFundingPosBars: number;
    missingFundingPosBarSharePct: number;
    conservativeStress5bpsPerDayUsd: number;
  };
}

export interface PortfolioTailAndBetaAudit {
  dailySkewness: number | null;
  dailyExcessKurtosis: number | null;
  top1DayDate: string | null;
  top1DayReturnPct: number | null;
  worst1DayDate: string | null;
  worst1DayReturnPct: number | null;
  exTop1DaySharpe: number | null;
  exTop1DayCagrPct: number | null;
  realizedFullSampleBtcBeta: number | null;
  maxAbsRolling60dBtcBeta: number | null;
  rolling60dBtcBetaStd: number | null;
  dynamicWeightsUsed: boolean;
}

export interface PortfolioYearlySlice {
  year: string;
  bars: number;
  returnPct: number;
  annualizedSharpe: number | null;
  maxDrawdownPct: number;
  fundingPnlUsd: number;
  netPnlUsd: number;
}

export interface PortfolioRegimeSlice {
  regime: 'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL';
  bars: number;
  totalReturnPct: number;
  annualizedSharpe: number | null;
  netPnlUsd: number;
}

export interface PortfolioSplitMetrics {
  label: string;
  startUtc: string;
  endUtc: string;
  bars: number;
  totalReturnPct: number;
  cagrPct: number;
  annualizedSharpe: number | null;
  maxDrawdownPct: number;
  netPnlUsd: number;
}

export interface PortfolioEquityPoint {
  ts: string;
  tsMs: number;
  equity: number;
  drawdownPct: number;
  grossLeverage: number;
  netExposure: number;
  cumFundingUsd: number;
}

export interface PortfolioBacktestResult {
  strategyId: string;
  familyId: CandidateFamilyId;
  label: string;
  modelId: string;
  usesCuratedStaticSector: boolean;
  config: Required<PortfolioBacktestConfig>;
  engineVersion: string;
  runtimeMode: 'STANDALONE_NODE_EXPLORATORY';
  productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY';
  pitStatus: string;

  firstTsUtc: string | null;
  lastTsUtc: string | null;
  activeBars: number;
  rebalanceCount: number;
  delistedExitsCount: number;
  betaNeutralInfeasibleBars: number;
  fundingCoverageRatio: number;

  // Core risk-adjusted performance metrics
  totalReturnPct: number;
  cagrPct: number;
  annualizedVolPct: number;
  annualizedSharpe: number | null;
  sortinoRatio: number | null;
  calmarRatio: number | null;
  maxDrawdownPct: number;
  winRatePct: number;
  annualizedTurnover: number;
  avgGrossLeverage: number;
  avgNetExposure: number;
  avgRealizedBtcBeta: number | null;
  corrWithBtc: number | null;
  corrWithEth: number | null;

  attribution: PortfolioAttribution;
  byYear: PortfolioYearlySlice[];
  byRegime: PortfolioRegimeSlice[];
  exploratorySplit: PortfolioSplitMetrics;
  internalOosSplit: PortfolioSplitMetrics;
  equityCurve: PortfolioEquityPoint[];

  /** Daily aligned return vector (date -> return) for M4-A CSCV-PBO, DSR & strategy correlation matrix. */
  dailyReturns: Array<{ date: string; ret: number }>;

  /** M4-R tail-event sensitivity, rolling BTC beta tracking error & dynamic weighting audit. */
  tailAndBetaAudit?: PortfolioTailAndBetaAudit;

  verdict: 'CANDIDATE_PASS_EXPLORATORY' | 'MARGINAL_EXPLORATORY' | 'CANDIDATE_FAIL' | 'INSUFFICIENT_DATA';
  verdictReasons: string[];
}

export interface M3PortfolioSuiteReport {
  schemaVersion: 'sigforge.m3_portfolio_suite.v1';
  engineVersion: string;
  generatedAtUtc: string;
  elapsedMs: number;
  runtimeMode: 'STANDALONE_NODE_EXPLORATORY';
  authoritativeKernelAttached: false;
  productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY';
  archiveRootSha256: string;
  pitStatus: string;
  prospectiveHoldoutLockUtc: string;
  totalTrialsRecorded: number;
  benchmarks: {
    btc: {
      totalReturnPct: number;
      cagrPct: number;
      annualizedSharpe: number | null;
      maxDrawdownPct: number;
      dailyReturns: Array<{ date: string; ret: number }>;
    };
    eth: {
      totalReturnPct: number;
      cagrPct: number;
      annualizedSharpe: number | null;
      maxDrawdownPct: number;
      dailyReturns: Array<{ date: string; ret: number }>;
    };
  };
  results: PortfolioBacktestResult[];
  familySummary: Array<{
    familyId: CandidateFamilyId;
    variantsTested: number;
    passedCount: number;
    bestStrategyId: string;
    bestSharpe: number | null;
    bestCagrPct: number;
    bestMaxDrawdownPct: number;
  }>;
  topCandidateIds: string[];
  simpleVsComplexComparison?: {
    simpleBaselineId: string;
    simpleSharpe: number | null;
    simpleCagrPct: number;
    simpleMaxDdPct: number;
    simpleCalmar: number | null;
    comparisons: Array<{
      complexStrategyId: string;
      sharpeDelta: number | null;
      cagrDeltaPct: number;
      maxDdDeltaPct: number;
      calmarDelta: number | null;
      beatsSimpleOnSharpe: boolean;
      beatsSimpleOnCalmar: boolean;
      note: string;
    }>;
  };
}

interface AssetAuxStats {
  vol30: Array<Float64Array>; // [s][t] causal 30d daily-scaled vol
  beta60: Array<Float64Array>; // [s][t] causal 60d BTC beta
  adv14: Array<Float64Array>; // [s][t] causal 14d average daily quote volume
}

const auxCache = new WeakMap<UnbalancedPanel, AssetAuxStats>();

function getOrComputeAssetAuxStats(panel: UnbalancedPanel): AssetAuxStats {
  const existing = auxCache.get(panel);
  if (existing) return existing;

  const T = panel.timestamps.length;
  const S = panel.symbols.length;
  const B = panel.barsPerDay;
  const L14 = 14 * B;
  const L30 = 30 * B;
  const L60 = 60 * B;
  const sqrtDay = Math.sqrt(B);

  const btcIdx = panel.symbols.indexOf('BTCUSDT');
  const btcBars = btcIdx >= 0 ? panel.barsBySymbol[panel.symbols[btcIdx]] : null;
  const btcRet = new Float64Array(T).fill(NaN);
  if (btcBars) {
    for (let t = 1; t < T; t++) {
      const c0 = btcBars[t - 1]?.close;
      const c1 = btcBars[t]?.close;
      if (c0 && c1 && c0 > 0 && c1 > 0) btcRet[t] = Math.log(c1 / c0);
    }
  }

  const vol30: Float64Array[] = [];
  const beta60: Float64Array[] = [];
  const adv14: Float64Array[] = [];

  const pCnt = new Int32Array(T + 1);
  const pSum = new Float64Array(T + 1);
  const pSq = new Float64Array(T + 1);
  const pQvSum = new Float64Array(T + 1);
  const pQvCnt = new Int32Array(T + 1);
  const pBCnt = new Int32Array(T + 1);
  const pBX = new Float64Array(T + 1);
  const pBY = new Float64Array(T + 1);
  const pBXX = new Float64Array(T + 1);
  const pBXY = new Float64Array(T + 1);

  for (let s = 0; s < S; s++) {
    const bars = panel.barsBySymbol[panel.symbols[s]];
    const vArr = new Float64Array(T).fill(NaN);
    const bArr = new Float64Array(T).fill(NaN);
    const aArr = new Float64Array(T).fill(NaN);

    pCnt[0] = 0;
    pSum[0] = 0;
    pSq[0] = 0;
    pQvSum[0] = 0;
    pQvCnt[0] = 0;
    pBCnt[0] = 0;
    pBX[0] = 0;
    pBY[0] = 0;
    pBXX[0] = 0;
    pBXY[0] = 0;

    for (let t = 0; t < T; t++) {
      let r = NaN;
      if (t > 0) {
        const c0 = bars[t - 1]?.close;
        const c1 = bars[t]?.close;
        if (c0 && c1 && c0 > 0 && c1 > 0) r = Math.log(c1 / c0);
      }
      const hasR = Number.isFinite(r);
      pCnt[t + 1] = pCnt[t] + (hasR ? 1 : 0);
      pSum[t + 1] = pSum[t] + (hasR ? r : 0);
      pSq[t + 1] = pSq[t] + (hasR ? r * r : 0);

      const q = bars[t]?.quoteVolume ?? 0;
      const hasQ = q > 0;
      pQvSum[t + 1] = pQvSum[t] + (hasQ ? q * B : 0);
      pQvCnt[t + 1] = pQvCnt[t] + (hasQ ? 1 : 0);

      const rb = btcRet[t];
      const hasPair = hasR && Number.isFinite(rb);
      pBCnt[t + 1] = pBCnt[t] + (hasPair ? 1 : 0);
      pBX[t + 1] = pBX[t] + (hasPair ? rb : 0);
      pBY[t + 1] = pBY[t] + (hasPair ? r : 0);
      pBXX[t + 1] = pBXX[t] + (hasPair ? rb * rb : 0);
      pBXY[t + 1] = pBXY[t] + (hasPair ? rb * r : 0);

      if (t >= L14) {
        const qn = pQvCnt[t + 1] - pQvCnt[t - L14 + 1];
        if (qn >= Math.max(3, Math.floor(L14 * 0.6))) {
          aArr[t] = (pQvSum[t + 1] - pQvSum[t - L14 + 1]) / qn;
        }
      }
      if (t >= L30) {
        const n = pCnt[t + 1] - pCnt[t - L30 + 1];
        if (n >= Math.max(10, Math.floor(L30 * 0.75))) {
          const s1 = pSum[t + 1] - pSum[t - L30 + 1];
          const s2 = pSq[t + 1] - pSq[t - L30 + 1];
          const variance = Math.max(0, (s2 - (s1 * s1) / n) / (n - 1));
          vArr[t] = Math.sqrt(variance) * sqrtDay;
        }
      }
      if (t >= L60) {
        if (s === btcIdx) {
          bArr[t] = 1.0;
        } else {
          const n = pBCnt[t + 1] - pBCnt[t - L60 + 1];
          if (n >= Math.max(20, Math.floor(L60 * 0.7))) {
            const sx = pBX[t + 1] - pBX[t - L60 + 1];
            const sy = pBY[t + 1] - pBY[t - L60 + 1];
            const sxx = pBXX[t + 1] - pBXX[t - L60 + 1] - (sx * sx) / n;
            const sxy = pBXY[t + 1] - pBXY[t - L60 + 1] - (sx * sy) / n;
            if (sxx > 1e-10) {
              // Shrink beta slightly toward 1.0 (Vasicek shrinkage 0.85 raw + 0.15 prior)
              const rawBeta = sxy / sxx;
              bArr[t] = Math.max(-0.5, Math.min(3.0, 0.85 * rawBeta + 0.15 * 1.0));
            }
          }
        }
      }
    }

    vol30.push(vArr);
    beta60.push(bArr);
    adv14.push(aArr);
  }

  const res: AssetAuxStats = { vol30, beta60, adv14 };
  auxCache.set(panel, res);
  return res;
}

function roundOrNull(v: number | null | undefined, digits = 4): number | null {
  if (v === null || v === undefined || !Number.isFinite(v)) return null;
  const f = 10 ** digits;
  return Math.round(v * f) / f;
}

function computeSharpe(rets: number[], periodsPerYear: number): number | null {
  if (rets.length < 10) return null;
  const m = mean(rets);
  const sd = sampleStd(rets);
  if (!Number.isFinite(sd) || sd < 1e-12) return null;
  return roundOrNull((m / sd) * Math.sqrt(periodsPerYear), 3);
}

function computeSortino(rets: number[], periodsPerYear: number): number | null {
  if (rets.length < 10) return null;
  const m = mean(rets);
  let downSq = 0;
  for (let i = 0; i < rets.length; i++) {
    if (rets[i] < 0) downSq += rets[i] * rets[i];
  }
  const dd = Math.sqrt(downSq / rets.length);
  if (!Number.isFinite(dd) || dd < 1e-12) return null;
  return roundOrNull((m / dd) * Math.sqrt(periodsPerYear), 3);
}

function computeMaxDrawdownPct(equities: number[]): number {
  let peak = equities[0] ?? 1;
  let maxDd = 0;
  for (let i = 0; i < equities.length; i++) {
    const eq = equities[i];
    if (eq > peak) peak = eq;
    if (peak > 0) {
      const dd = ((peak - eq) / peak) * 100;
      if (dd > maxDd) maxDd = dd;
    }
  }
  return Number(maxDd.toFixed(2));
}

function computeBenchmarkStats(
  panel: UnbalancedPanel,
  symbol: string,
  startTsMs: number,
  endTsMs: number,
): {
  totalReturnPct: number;
  cagrPct: number;
  annualizedSharpe: number | null;
  maxDrawdownPct: number;
  dailyReturns: Array<{ date: string; ret: number }>;
} {
  const bars = panel.barsBySymbol[symbol];
  if (!bars) {
    return { totalReturnPct: 0, cagrPct: 0, annualizedSharpe: null, maxDrawdownPct: 0, dailyReturns: [] };
  }
  const byDate = new Map<string, { open: number; close: number }>();
  for (let t = 0; t < panel.timestamps.length; t++) {
    const ts = panel.timestamps[t];
    if (ts < startTsMs || ts > endTsMs) continue;
    const b = bars[t];
    if (!b || b.close <= 0) continue;
    const d = new Date(ts).toISOString().slice(0, 10);
    const existing = byDate.get(d);
    if (!existing) byDate.set(d, { open: b.open, close: b.close });
    else existing.close = b.close;
  }
  const dates = Array.from(byDate.keys()).sort();
  if (dates.length < 2) {
    return { totalReturnPct: 0, cagrPct: 0, annualizedSharpe: null, maxDrawdownPct: 0, dailyReturns: [] };
  }
  const eqs: number[] = [100_000];
  const dailyReturns: Array<{ date: string; ret: number }> = [];
  let prevClose = byDate.get(dates[0])!.close;
  for (let i = 1; i < dates.length; i++) {
    const curClose = byDate.get(dates[i])!.close;
    const r = prevClose > 0 ? curClose / prevClose - 1 : 0;
    dailyReturns.push({ date: dates[i], ret: r });
    eqs.push(eqs[eqs.length - 1] * (1 + r));
    prevClose = curClose;
  }
  const totalRet = (eqs[eqs.length - 1] / eqs[0] - 1) * 100;
  const years = Math.max(0.1, dailyReturns.length / 365);
  const cagr = (Math.pow(Math.max(0.001, eqs[eqs.length - 1] / eqs[0]), 1 / years) - 1) * 100;
  return {
    totalReturnPct: Number(totalRet.toFixed(2)),
    cagrPct: Number(cagr.toFixed(2)),
    annualizedSharpe: computeSharpe(dailyReturns.map(d => d.ret), 365),
    maxDrawdownPct: computeMaxDrawdownPct(eqs),
    dailyReturns,
  };
}

/**
 * Run a single shared-capital multi-asset cross-sectional portfolio backtest on `UnbalancedPanel`.
 */
export function runSharedCapitalPortfolioBacktest(
  rawConfig: PortfolioBacktestConfig,
  preloaded?: {
    panel?: UnbalancedPanel;
    computed?: ComputedFactorPanel;
    modelPanel?: ComputedMultiFactorPanel;
    regimes?: Array<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL'>;
  },
  archiveStore: HistoricalArchiveStore = defaultHistoricalArchiveStore,
): PortfolioBacktestResult {
  const cfg: Required<PortfolioBacktestConfig> = {
    strategyId: rawConfig.strategyId,
    familyId: rawConfig.familyId,
    label: rawConfig.label,
    modelId: rawConfig.modelId,
    interval: rawConfig.interval,
    rebalanceDays: rawConfig.rebalanceDays,
    construction: rawConfig.construction,
    weighting: rawConfig.weighting,
    initialCapitalUsd: rawConfig.initialCapitalUsd ?? 100_000,
    costBpsRoundTrip: rawConfig.costBpsRoundTrip ?? 24,
    executionDelayBars: Math.max(1, rawConfig.executionDelayBars ?? 1),
    quantilePct: rawConfig.quantilePct ?? 0.2,
    turnoverBufferPct: rawConfig.turnoverBufferPct ?? 0.06,
    maxGrossLeverage:
      rawConfig.maxGrossLeverage ??
      (rawConfig.construction === 'BETA_NEUTRAL' || rawConfig.construction === 'VOL_TARGET' ? 1.2 : 1.0),
    maxSingleWeight: rawConfig.maxSingleWeight ?? 0.12,
    targetAnnVolPct: rawConfig.targetAnnVolPct ?? 20,
    impactCoeffBps: rawConfig.impactCoeffBps ?? 25,
  };

  const contract = loadFactorResearchContract();
  const panel = preloaded?.panel ?? archiveStore.loadUnbalancedPanel(cfg.interval);
  const allFactorIds = contract.factorCatalog.map(f => f.id);
  const computed =
    preloaded?.computed ??
    computeFactorPanel(panel, {
      factorIds: allFactorIds,
      cacheKey: `${cfg.interval}:${panel.archiveRootSha256}:${allFactorIds.join(',')}`,
    });
  const spec = getMultiFactorModelSpec(cfg.modelId);
  if (!spec) {
    throw new Error(`UNKNOWN_MULTIFACTOR_MODEL_ID: ${cfg.modelId}`);
  }
  let modelPanel = preloaded?.modelPanel;
  if (!modelPanel) {
    if (spec.scheme === 'CAUSAL_ICIR_SHRINKAGE') {
      const fwdIcir = computeTradableForwardReturnsAndFunding(panel, 7 * panel.barsPerDay);
      modelPanel = computeMultiFactorModelPanel(spec, computed, panel, fwdIcir.totalLongRet, 7 * panel.barsPerDay);
    } else {
      modelPanel = computeMultiFactorModelPanel(spec, computed, panel);
    }
  }
  const regimes = preloaded?.regimes ?? computeCausalMarketRegimes(panel);
  const aux = getOrComputeAssetAuxStats(panel);

  const T = panel.timestamps.length;
  const S = panel.symbols.length;
  const B = panel.barsPerDay;
  const rebalanceStep = Math.max(1, Math.round(cfg.rebalanceDays * B));
  const minN = contract.marketAndExecutionAlignment.minCrossSectionSize;
  const oneWayFeeFrac = (cfg.costBpsRoundTrip / 2) / 10_000;
  const impactCoeffFrac = cfg.impactCoeffBps / 10_000;
  const delay = cfg.executionDelayBars;
  const oosStartMs = Date.parse(
    contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.internalTemporalOosStartUtc,
  );

  // Portfolio state (single shared equity pool + independent double-entry cash/cost-basis ledger)
  let equity = cfg.initialCapitalUsd;
  let ledgerCashUsd = cfg.initialCapitalUsd;
  let ledgerRealizedPnlUsd = 0;
  let maxMarginUtilizationPct = 0;
  let liquidationEventsCount = 0;
  const posUnits = new Float64Array(S); // signed coin units (>0 long, <0 short)
  const posAvgEntry = new Float64Array(S); // independent cost-basis average entry price
  const posMark = new Float64Array(S); // last mark price
  const prevSide = new Int8Array(S); // +1 long, -1 short, 0 flat (for turnover buffer)

  // Precompute per-symbol observed funding span so 4h non-settlement bars are distinguished from true missing funding
  const firstFundIdxBySym = new Int32Array(S).fill(T);
  const lastFundIdxBySym = new Int32Array(S).fill(-1);
  for (let s = 0; s < S; s++) {
    const fArr = panel.fundingBySymbol[panel.symbols[s]];
    if (!fArr) continue;
    for (let t = 0; t < T; t++) {
      if (fArr[t] !== null) {
        if (t < firstFundIdxBySym[s]) firstFundIdxBySym[s] = t;
        lastFundIdxBySym[s] = t;
      }
    }
  }

  // Scheduled target weights produced at bar `sigT` close, executed at `execT = sigT + delay` open
  const pendingTargets = new Map<number, { weights: Float64Array; infeasibleBeta: boolean }>();

  let cumPricePnl = 0;
  let cumFundingPnl = 0;
  let cumFeeSlippagePnl = 0;
  let cumMarketImpactPnl = 0;
  let cumLongLegPnl = 0;
  let cumShortLegPnl = 0;
  let cumOneWayTurnover = 0;

  let activeBars = 0;
  let firstActiveT = -1;
  let lastActiveT = -1;
  let rebalanceCount = 0;
  let delistedExitsCount = 0;
  let betaNeutralInfeasibleBars = 0;
  let fundingExpectedPosBars = 0;
  let fundingObservedPosBars = 0;
  let missingFundingPosBars = 0;
  let missingFundingStressUsd = 0;
  let grossLevSum = 0;
  let netExpSum = 0;
  let betaExpSum = 0;
  let betaExpCnt = 0;

  const barReturns: number[] = [];
  const barEquities: number[] = [];
  const barTimestamps: number[] = [];
  const barRegimes: Array<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL'> = [];
  const trailingPortRets: number[] = [];
  const equityCurveFull: PortfolioEquityPoint[] = [];

  // Track daily returns by aggregating equity close per UTC date
  const dayStartEq = new Map<string, number>();
  const dayEndEq = new Map<string, number>();
  const yearAcc = new Map<string, { rets: number[]; eqs: number[]; fundPnl: number; netPnl: number }>();
  const regAcc = new Map<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL', { rets: number[]; netPnl: number }>();
  const trainRets: number[] = [];
  const trainEqs: number[] = [];
  let trainNetPnl = 0;
  const oosRets: number[] = [];
  const oosEqs: number[] = [];
  let oosNetPnl = 0;

  // Find first bar with >= minN valid composite scores to start active trading
  let firstSignalT = -1;
  for (let t = 0; t < T; t++) {
    let cnt = 0;
    const row = modelPanel.scores[t];
    for (let s = 0; s < S; s++) {
      if (row[s] !== null && Number.isFinite(row[s])) cnt++;
    }
    if (cnt >= minN) {
      firstSignalT = t;
      break;
    }
  }

  let peakEquity = equity;

  for (let t = Math.max(0, firstSignalT); t < T; t++) {
    const startBarEquity = equity;
    let barPricePnl = 0;
    let barFundingPnl = 0;
    let barFeePnl = 0;
    let barImpactPnl = 0;

    // 1. Mark open positions from previous close -> current bar open (overnight/gap continuity)
    for (let s = 0; s < S; s++) {
      const units = posUnits[s];
      if (units === 0) continue;
      const b = panel.barsBySymbol[panel.symbols[s]][t];
      if (b && b.open > 0 && posMark[s] > 0) {
        const dp = units * (b.open - posMark[s]);
        barPricePnl += dp;
        if (units > 0) cumLongLegPnl += dp;
        else cumShortLegPnl += dp;
        posMark[s] = b.open;
      }
    }
    equity += barPricePnl;

    // 2. Execute any scheduled rebalance arriving at bar t open
    const scheduled = pendingTargets.get(t);
    if (scheduled && equity > 100) {
      pendingTargets.delete(t);
      if (scheduled.infeasibleBeta) betaNeutralInfeasibleBars++;

      const targetW = scheduled.weights;
      let totalTradeNotional = 0;
      for (let s = 0; s < S; s++) {
        const sym = panel.symbols[s];
        const b = panel.barsBySymbol[sym][t];
        const execPx = b && b.open > 0 ? b.open : posMark[s];
        if (execPx <= 0) continue;

        const curUnits = posUnits[s];
        const desiredNotional = targetW[s] * equity;
        const desiredUnits = b && b.open > 0 && b.volume > 0 ? desiredNotional / execPx : curUnits;
        const deltaUnits = desiredUnits - curUnits;
        const tradeNotional = Math.abs(deltaUnits) * execPx;

        if (tradeNotional > 1e-6) {
          totalTradeNotional += tradeNotional;
          const fee = tradeNotional * oneWayFeeFrac;
          const adv = aux.adv14[s][Math.max(0, t - 1)];
          const advSafe = Number.isFinite(adv) && adv > 100_000 ? adv : 5_000_000;
          const participation = Math.min(0.25, tradeNotional / advSafe);
          const impact = tradeNotional * impactCoeffFrac * Math.sqrt(participation);
          barFeePnl += fee;
          barImpactPnl += impact;
          const legCost = fee + impact;
          // Pro-rata leg cost attribution on direct long<->short flips (fixes M3 flip misattribution)
          if (curUnits !== 0 && desiredUnits !== 0 && Math.sign(curUnits) !== Math.sign(desiredUnits)) {
            const totalAbsDelta = Math.abs(curUnits) + Math.abs(desiredUnits);
            const closeShare = Math.abs(curUnits) / totalAbsDelta;
            const openShare = Math.abs(desiredUnits) / totalAbsDelta;
            if (curUnits > 0) {
              cumLongLegPnl -= legCost * closeShare;
              cumShortLegPnl -= legCost * openShare;
            } else {
              cumShortLegPnl -= legCost * closeShare;
              cumLongLegPnl -= legCost * openShare;
            }
          } else if (desiredUnits > 0 || (desiredUnits === 0 && curUnits > 0)) {
            cumLongLegPnl -= legCost;
          } else {
            cumShortLegPnl -= legCost;
          }

          // Independent double-entry cash & average-cost-basis ledger update
          const absDelta = Math.abs(deltaUnits);
          if (curUnits === 0) {
            posAvgEntry[s] = execPx;
          } else if (Math.sign(curUnits) === Math.sign(deltaUnits)) {
            // Increasing existing position
            const newAbs = Math.abs(curUnits) + absDelta;
            posAvgEntry[s] = (Math.abs(curUnits) * posAvgEntry[s] + absDelta * execPx) / newAbs;
          } else {
            // Reducing, closing, or flipping position
            const closedAbs = Math.min(Math.abs(curUnits), absDelta);
            const realized = (curUnits > 0 ? 1 : -1) * closedAbs * (execPx - posAvgEntry[s]);
            ledgerCashUsd += realized;
            ledgerRealizedPnlUsd += realized;
            if (Math.abs(desiredUnits) < 1e-12) {
              posAvgEntry[s] = 0;
            } else if (Math.sign(desiredUnits) !== Math.sign(curUnits)) {
              // Flipped side: remaining open units entered at execPx
              posAvgEntry[s] = execPx;
            }
          }
          ledgerCashUsd -= legCost;

          posUnits[s] = desiredUnits;
          posMark[s] = execPx;
        }
      }
      if (totalTradeNotional > 0) {
        cumOneWayTurnover += (0.5 * totalTradeNotional) / Math.max(1, equity);
        rebalanceCount++;
      }
      equity -= barFeePnl + barImpactPnl;
    }

    // 3. Mark open positions from bar t open -> bar t close + settle real perpetual funding + delisting exits
    let intraPricePnl = 0;
    let grossNotional = 0;
    let netNotional = 0;
    let betaWeightedNotional = 0;
    let betaKnownNotional = 0;

    for (let s = 0; s < S; s++) {
      const units = posUnits[s];
      if (units === 0) continue;
      const sym = panel.symbols[s];
      const b = panel.barsBySymbol[sym][t];
      if (b && b.close > 0 && posMark[s] > 0) {
        const dp = units * (b.close - posMark[s]);
        intraPricePnl += dp;
        if (units > 0) cumLongLegPnl += dp;
        else cumShortLegPnl += dp;
        posMark[s] = b.close;
      }

      const signedNotional = units * posMark[s];

      // Real settled funding cashflow over bar t: Long pays positive funding, Short receives positive funding!
      const fPt = panel.fundingBySymbol[sym]?.[t] ?? null;
      fundingExpectedPosBars++;
      if (fPt !== null && Number.isFinite(fPt.sum)) {
        fundingObservedPosBars++;
        const fCash = -signedNotional * fPt.sum;
        barFundingPnl += fCash;
        ledgerCashUsd += fCash;
        if (units > 0) cumLongLegPnl += fCash;
        else cumShortLegPnl += fCash;
      } else {
        // Distinguish genuinely missing funding from normal 8h-interval non-settlement 4h bars
        const isTrueMissing =
          B === 1 ||
          t < firstFundIdxBySym[s] ||
          t > lastFundIdxBySym[s] ||
          (t > 0 && panel.fundingBySymbol[sym]?.[t - 1] === null);
        if (isTrueMissing) {
          missingFundingPosBars++;
          missingFundingStressUsd += Math.abs(signedNotional) * (0.0005 / B); // conservative 5 bps/day adverse stress
        }
      }

      // Forced real delisting settlement at lastValidIdx close
      if (panel.isDelistedBySymbol[sym] && t === panel.lastValidIdxBySymbol[sym]) {
        const closeNotional = Math.abs(signedNotional);
        const exitFee = closeNotional * oneWayFeeFrac;
        const exitImpact = closeNotional * impactCoeffFrac * Math.sqrt(0.02); // conservative delisting exit spread
        barFeePnl += exitFee;
        barImpactPnl += exitImpact;
        if (units > 0) cumLongLegPnl -= exitFee + exitImpact;
        else cumShortLegPnl -= exitFee + exitImpact;

        // Independent double-entry realization on forced delisting close
        const realizedDelist = units * (posMark[s] - posAvgEntry[s]);
        ledgerCashUsd += realizedDelist - exitFee - exitImpact;
        ledgerRealizedPnlUsd += realizedDelist;
        posAvgEntry[s] = 0;
        posUnits[s] = 0;
        prevSide[s] = 0;
        delistedExitsCount++;
        continue;
      }

      grossNotional += Math.abs(signedNotional);
      netNotional += signedNotional;
      const b60 = aux.beta60[s][t];
      if (Number.isFinite(b60)) {
        betaWeightedNotional += signedNotional * b60;
        betaKnownNotional += Math.abs(signedNotional);
      }
    }

    barPricePnl += intraPricePnl;
    // Compute independent double-entry mark-to-market equity from Cash + Cost-Basis Unrealized PnL
    let barUnrealizedPnlUsd = 0;
    for (let s = 0; s < S; s++) {
      if (posUnits[s] !== 0) {
        barUnrealizedPnlUsd += posUnits[s] * (posMark[s] - posAvgEntry[s]);
      }
    }
    const independentNavUsd = ledgerCashUsd + barUnrealizedPnlUsd;
    if (independentNavUsd <= 0) {
      liquidationEventsCount++;
      equity = 0;
    } else {
      equity = independentNavUsd;
    }
    // Track initial margin utilization assuming 20% perp initial margin (5x nominal margin requirement)
    if (equity > 1) {
      const marginUtilPct = ((grossNotional * 0.2) / equity) * 100;
      if (marginUtilPct > maxMarginUtilizationPct) maxMarginUtilizationPct = marginUtilPct;
    }

    cumPricePnl += barPricePnl;
    cumFundingPnl += barFundingPnl;
    cumFeeSlippagePnl += barFeePnl;
    cumMarketImpactPnl += barImpactPnl;

    // Record bar stats once trading has begun (after first rebalance executed)
    if (rebalanceCount > 0) {
      if (firstActiveT < 0) firstActiveT = t;
      lastActiveT = t;
      activeBars++;

      const barRet = startBarEquity > 1 ? equity / startBarEquity - 1 : 0;
      const barNetPnl = equity - startBarEquity;
      barReturns.push(barRet);
      barEquities.push(equity);
      barTimestamps.push(panel.timestamps[t]);
      barRegimes.push(regimes[t]);
      trailingPortRets.push(barRet);

      const gLev = equity > 1 ? grossNotional / equity : 0;
      const nExp = equity > 1 ? netNotional / equity : 0;
      grossLevSum += gLev;
      netExpSum += nExp;
      if (betaKnownNotional > 10 && equity > 1) {
        betaExpSum += betaWeightedNotional / equity;
        betaExpCnt++;
      }

      if (equity > peakEquity) peakEquity = equity;
      const ddPct = peakEquity > 0 ? ((peakEquity - equity) / peakEquity) * 100 : 0;
      const tsMs = panel.timestamps[t];
      const dateStr = new Date(tsMs).toISOString().slice(0, 10);

      if (!dayStartEq.has(dateStr)) dayStartEq.set(dateStr, startBarEquity);
      dayEndEq.set(dateStr, equity);

      equityCurveFull.push({
        ts: dateStr,
        tsMs,
        equity: Number(equity.toFixed(2)),
        drawdownPct: Number(ddPct.toFixed(2)),
        grossLeverage: Number(gLev.toFixed(3)),
        netExposure: Number(nExp.toFixed(3)),
        cumFundingUsd: Number(cumFundingPnl.toFixed(2)),
      });

      const yr = dateStr.slice(0, 4);
      const yRec = yearAcc.get(yr) ?? { rets: [], eqs: [], fundPnl: 0, netPnl: 0 };
      yRec.rets.push(barRet);
      yRec.eqs.push(equity);
      yRec.fundPnl += barFundingPnl;
      yRec.netPnl += barNetPnl;
      yearAcc.set(yr, yRec);

      const reg = regimes[t];
      const rRec = regAcc.get(reg) ?? { rets: [], netPnl: 0 };
      rRec.rets.push(barRet);
      rRec.netPnl += barNetPnl;
      regAcc.set(reg, rRec);

      if (tsMs < oosStartMs) {
        trainRets.push(barRet);
        trainEqs.push(equity);
        trainNetPnl += barNetPnl;
      } else {
        oosRets.push(barRet);
        oosEqs.push(equity);
        oosNetPnl += barNetPnl;
      }
    }

    // 4. Signal generation at bar t close -> schedule rebalance for bar `t + delay` open
    if (firstSignalT >= 0 && (t - firstSignalT) % rebalanceStep === 0 && t + delay < T) {
      const scoreRow = modelPanel.scores[t];
      const candidates: Array<{ s: number; score: number }> = [];
      for (let s = 0; s < S; s++) {
        const sc = scoreRow[s];
        if (sc !== null && Number.isFinite(sc)) {
          candidates.push({ s, score: sc });
        }
      }
      if (candidates.length >= minN) {
        candidates.sort((a, b) => b.score - a.score); // descending: index 0 = best long
        const n = candidates.length;
        const targetK = Math.max(2, Math.floor(n * cfg.quantilePct));
        const bufferK = Math.min(Math.floor(n * 0.4), Math.floor(n * (cfg.quantilePct + cfg.turnoverBufferPct)));

        // Select Long leg with turnover buffer band
        const longSyms: number[] = [];
        for (let i = 0; i < n && longSyms.length < targetK; i++) {
          const s = candidates[i].s;
          if (i < targetK || (i < bufferK && prevSide[s] === 1)) {
            longSyms.push(s);
          }
        }
        // Ensure exact targetK if buffer skipped none
        for (let i = 0; i < n && longSyms.length < targetK; i++) {
          if (!longSyms.includes(candidates[i].s)) longSyms.push(candidates[i].s);
        }

        // Select Short leg with turnover buffer band (if not LONG_ONLY)
        const shortSyms: number[] = [];
        if (cfg.construction !== 'LONG_ONLY') {
          const longSet = new Set(longSyms);
          for (let i = n - 1; i >= 0 && shortSyms.length < targetK; i--) {
            const s = candidates[i].s;
            if (longSet.has(s)) continue;
            const rankFromBottom = n - 1 - i;
            if (rankFromBottom < targetK || (rankFromBottom < bufferK && prevSide[s] === -1)) {
              shortSyms.push(s);
            }
          }
          for (let i = n - 1; i >= 0 && shortSyms.length < targetK; i--) {
            const s = candidates[i].s;
            if (!longSet.has(s) && !shortSyms.includes(s)) shortSyms.push(s);
          }
        }

        // Compute raw positive weights within each leg according to weighting scheme
        const legWeightRaw = (syms: number[]): number[] => {
          const raw = syms.map(s => {
            if (cfg.weighting === 'EQUAL_WEIGHT') return 1.0;
            const v = aux.vol30[s][t];
            const invVol = Number.isFinite(v) && v > 0.005 ? 1 / Math.max(0.015, v) : 1 / 0.05;
            if (cfg.weighting === 'INVERSE_VOL') return invVol;
            // RISK_BUDGET_F08: scale inverse-vol by soft F08 risk dampening
            const f08 = computed.values.F08_VOL_STABILITY_RISK?.[t]?.[s];
            const riskMult = f08 !== null && f08 !== undefined && f08 > 0 ? 1 / (1 + 0.5 * f08) : 1.0;
            return invVol * riskMult;
          });
          const sum = raw.reduce((a, b) => a + b, 0) || 1;
          return raw.map(w => w / sum);
        };

        const wLongNorm = legWeightRaw(longSyms);
        const wShortNorm = legWeightRaw(shortSyms);
        const targetW = new Float64Array(S);
        let infeasibleBeta = false;

        if (cfg.construction === 'LONG_ONLY') {
          const legCap = Math.min(1.0, cfg.maxGrossLeverage);
          for (let i = 0; i < longSyms.length; i++) {
            targetW[longSyms[i]] = Math.min(cfg.maxSingleWeight, wLongNorm[i] * legCap);
          }
        } else if (cfg.construction === 'BETA_NEUTRAL') {
          // Solve L + S = targetGross, L * beta_L - S * beta_S = 0 -> L/S = beta_S / beta_L
          let betaL = 0;
          let betaS = 0;
          let validB = true;
          for (let i = 0; i < longSyms.length; i++) {
            const b = aux.beta60[longSyms[i]][t];
            if (!Number.isFinite(b)) validB = false;
            else betaL += wLongNorm[i] * b;
          }
          for (let i = 0; i < shortSyms.length; i++) {
            const b = aux.beta60[shortSyms[i]][t];
            if (!Number.isFinite(b)) validB = false;
            else betaS += wShortNorm[i] * b;
          }
          let grossL = 0.5;
          let grossS = 0.5;
          if (!validB || betaL <= 0.15 || betaS <= 0.15) {
            infeasibleBeta = true;
          } else {
            const ratio = betaS / betaL;
            if (ratio < 0.35 || ratio > 2.8) {
              infeasibleBeta = true;
            } else {
              const targetGross = Math.min(1.0, cfg.maxGrossLeverage);
              grossL = (targetGross * ratio) / (1 + ratio);
              grossS = targetGross / (1 + ratio);
            }
          }
          for (let i = 0; i < longSyms.length; i++) {
            targetW[longSyms[i]] = Math.min(cfg.maxSingleWeight, wLongNorm[i] * grossL);
          }
          for (let i = 0; i < shortSyms.length; i++) {
            targetW[shortSyms[i]] = -Math.min(cfg.maxSingleWeight, wShortNorm[i] * grossS);
          }
        } else {
          // LONG_SHORT or VOL_TARGET
          let grossTarget = 1.0;
          if (cfg.construction === 'VOL_TARGET') {
            const lookback = 30 * B;
            if (trailingPortRets.length >= Math.max(15, Math.floor(lookback * 0.7))) {
              const slice = trailingPortRets.slice(-lookback);
              const annVol = sampleStd(slice) * Math.sqrt(365 * B);
              if (Number.isFinite(annVol) && annVol > 0.02) {
                grossTarget = Math.max(0.25, Math.min(cfg.maxGrossLeverage, (cfg.targetAnnVolPct / 100) / annVol));
              }
            }
          } else {
            grossTarget = Math.min(1.0, cfg.maxGrossLeverage);
          }
          const half = 0.5 * grossTarget;
          for (let i = 0; i < longSyms.length; i++) {
            targetW[longSyms[i]] = Math.min(cfg.maxSingleWeight, wLongNorm[i] * half);
          }
          for (let i = 0; i < shortSyms.length; i++) {
            targetW[shortSyms[i]] = -Math.min(cfg.maxSingleWeight, wShortNorm[i] * half);
          }
        }

        // Enforce hard maxGrossLeverage cap after per-asset caps
        let grossCheck = 0;
        for (let s = 0; s < S; s++) grossCheck += Math.abs(targetW[s]);
        if (grossCheck > cfg.maxGrossLeverage && grossCheck > 0) {
          const scale = cfg.maxGrossLeverage / grossCheck;
          for (let s = 0; s < S; s++) targetW[s] *= scale;
        }

        prevSide.fill(0);
        for (const s of longSyms) prevSide[s] = 1;
        for (const s of shortSyms) prevSide[s] = -1;
        pendingTargets.set(t + delay, { weights: targetW, infeasibleBeta });
      }
    }
  }

  // Compute daily return series from daily equity closes
  const dailyDates = Array.from(dayEndEq.keys()).sort();
  const dailyReturns: Array<{ date: string; ret: number }> = [];
  for (let i = 0; i < dailyDates.length; i++) {
    const d = dailyDates[i];
    const startE = i === 0 ? dayStartEq.get(d)! : dayEndEq.get(dailyDates[i - 1])!;
    const endE = dayEndEq.get(d)!;
    const r = startE > 1 ? endE / startE - 1 : 0;
    dailyReturns.push({ date: d, ret: r });
  }

  const periodsPerYear = 365 * B;
  const totalYears = Math.max(0.1, activeBars / periodsPerYear);
  const netPnlUsd = equity - cfg.initialCapitalUsd;
  const totalReturnPct = (netPnlUsd / cfg.initialCapitalUsd) * 100;
  const cagrPct = (Math.pow(Math.max(0.001, equity / cfg.initialCapitalUsd), 1 / totalYears) - 1) * 100;
  const annVolPct = barReturns.length >= 10 ? sampleStd(barReturns) * Math.sqrt(periodsPerYear) * 100 : 0;
  const annSharpe = computeSharpe(barReturns, periodsPerYear);
  const sortino = computeSortino(barReturns, periodsPerYear);
  const maxDdPct = computeMaxDrawdownPct([cfg.initialCapitalUsd, ...barEquities]);
  const calmar = maxDdPct > 0.1 ? roundOrNull(cagrPct / maxDdPct, 3) : null;
  const winRatePct =
    dailyReturns.length > 0
      ? Number(((dailyReturns.filter(d => d.ret > 0).length / dailyReturns.length) * 100).toFixed(1))
      : 0;
  const annTurnover = Number((cumOneWayTurnover / totalYears).toFixed(2));
  let finalUnrealizedPnlUsd = 0;
  for (let s = 0; s < S; s++) {
    if (posUnits[s] !== 0) {
      finalUnrealizedPnlUsd += posUnits[s] * (posMark[s] - posAvgEntry[s]);
    }
  }
  const independentEndingNavUsd = ledgerCashUsd + finalUnrealizedPnlUsd;
  const attributedEndingEquityUsd =
    cfg.initialCapitalUsd + cumPricePnl + cumFundingPnl - cumFeeSlippagePnl - cumMarketImpactPnl;
  const accountingResidualUsd =
    netPnlUsd - (cumPricePnl + cumFundingPnl - cumFeeSlippagePnl - cumMarketImpactPnl);
  const independentLedgerResidualUsd = independentEndingNavUsd - attributedEndingEquityUsd;

  // Correlation with BTC & ETH daily returns + rolling 60d realized beta tracking error + tail-event audit
  const firstActiveMs = firstActiveT >= 0 ? panel.timestamps[firstActiveT] : 0;
  const lastActiveMs = lastActiveT >= 0 ? panel.timestamps[lastActiveT] : 0;
  const btcBench = computeBenchmarkStats(panel, 'BTCUSDT', firstActiveMs, lastActiveMs);
  const ethBench = computeBenchmarkStats(panel, 'ETHUSDT', firstActiveMs, lastActiveMs);

  const alignCorr = (benchDaily: Array<{ date: string; ret: number }>): number | null => {
    const bMap = new Map(benchDaily.map(x => [x.date, x.ret]));
    const xs: number[] = [];
    const ys: number[] = [];
    for (const d of dailyReturns) {
      const br = bMap.get(d.date);
      if (br !== undefined) {
        xs.push(d.ret);
        ys.push(br);
      }
    }
    return xs.length >= 30 ? roundOrNull(computePearson(xs, ys), 3) : null;
  };

  // Compute skewness, excess kurtosis, top/worst single day, ex-top-1-day Sharpe/CAGR, and rolling 60d BTC beta
  const dRets = dailyReturns.map(d => d.ret);
  let dailySkewness: number | null = null;
  let dailyExcessKurtosis: number | null = null;
  if (dRets.length >= 30) {
    const m = mean(dRets);
    const sd = sampleStd(dRets);
    if (sd > 1e-12) {
      let m3 = 0;
      let m4 = 0;
      for (let i = 0; i < dRets.length; i++) {
        const z = (dRets[i] - m) / sd;
        m3 += z * z * z;
        m4 += z * z * z * z;
      }
      dailySkewness = roundOrNull(m3 / dRets.length, 3);
      dailyExcessKurtosis = roundOrNull(m4 / dRets.length - 3, 2);
    }
  }
  let topDayIdx = -1;
  let worstDayIdx = -1;
  for (let i = 0; i < dailyReturns.length; i++) {
    if (topDayIdx === -1 || dailyReturns[i].ret > dailyReturns[topDayIdx].ret) topDayIdx = i;
    if (worstDayIdx === -1 || dailyReturns[i].ret < dailyReturns[worstDayIdx].ret) worstDayIdx = i;
  }
  let exTop1DaySharpe: number | null = null;
  let exTop1DayCagrPct: number | null = null;
  if (topDayIdx >= 0 && dailyReturns.length >= 30) {
    const exRets = dRets.filter((_, idx) => idx !== topDayIdx);
    exTop1DaySharpe = computeSharpe(exRets, 365);
    const exComp = exRets.reduce((acc, r) => acc * (1 + r), 1);
    const exYears = Math.max(0.1, exRets.length / 365);
    exTop1DayCagrPct = Number(((Math.pow(Math.max(0.001, exComp), 1 / exYears) - 1) * 100).toFixed(2));
  }

  const btcMap = new Map(btcBench.dailyReturns.map(x => [x.date, x.ret]));
  const alignedStrat: number[] = [];
  const alignedBtc: number[] = [];
  for (const d of dailyReturns) {
    const br = btcMap.get(d.date);
    if (br !== undefined) {
      alignedStrat.push(d.ret);
      alignedBtc.push(br);
    }
  }
  const calcBeta = (ys: number[], xs: number[]): number | null => {
    if (ys.length < 20) return null;
    const mx = mean(xs);
    const my = mean(ys);
    let cov = 0;
    let varX = 0;
    for (let i = 0; i < xs.length; i++) {
      const dx = xs[i] - mx;
      cov += dx * (ys[i] - my);
      varX += dx * dx;
    }
    return varX > 1e-12 ? cov / varX : null;
  };
  const realizedFullSampleBtcBeta = roundOrNull(calcBeta(alignedStrat, alignedBtc), 3);
  const rollBetas: number[] = [];
  for (let i = 60; i <= alignedStrat.length; i += 5) {
    const rb = calcBeta(alignedStrat.slice(i - 60, i), alignedBtc.slice(i - 60, i));
    if (rb !== null && Number.isFinite(rb)) rollBetas.push(rb);
  }
  const maxAbsRolling60dBtcBeta =
    rollBetas.length > 0 ? roundOrNull(Math.max(...rollBetas.map(b => Math.abs(b))), 3) : null;
  const rolling60dBtcBetaStd = rollBetas.length >= 3 ? roundOrNull(sampleStd(rollBetas), 3) : null;
  const dynamicWeightsUsed =
    spec.scheme === 'CAUSAL_ICIR_SHRINKAGE' &&
    Object.values(modelPanel.latestWeights).some((w, idx) => Math.abs(w - (spec.components[idx]?.weight ?? 0)) > 1e-4);

  const byYear: PortfolioYearlySlice[] = Array.from(yearAcc.entries())
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([year, acc]) => {
      const startEq = acc.eqs[0] ? acc.eqs[0] / (1 + (acc.rets[0] ?? 0)) : cfg.initialCapitalUsd;
      const endEq = acc.eqs[acc.eqs.length - 1] ?? startEq;
      const retPct = startEq > 1 ? ((endEq / startEq) - 1) * 100 : 0;
      return {
        year,
        bars: acc.rets.length,
        returnPct: Number(retPct.toFixed(2)),
        annualizedSharpe: computeSharpe(acc.rets, periodsPerYear),
        maxDrawdownPct: computeMaxDrawdownPct([startEq, ...acc.eqs]),
        fundingPnlUsd: Number(acc.fundPnl.toFixed(2)),
        netPnlUsd: Number(acc.netPnl.toFixed(2)),
      };
    });

  const regimeOrder: Array<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL'> = [
    'UPTREND',
    'DOWNTREND',
    'HIGH_VOL',
    'LOW_VOL',
  ];
  const byRegime: PortfolioRegimeSlice[] = regimeOrder.map(regime => {
    const acc = regAcc.get(regime);
    if (!acc || acc.rets.length === 0) {
      return { regime, bars: 0, totalReturnPct: 0, annualizedSharpe: null, netPnlUsd: 0 };
    }
    const compound = acc.rets.reduce((a, r) => a * (1 + r), 1) - 1;
    return {
      regime,
      bars: acc.rets.length,
      totalReturnPct: Number((compound * 100).toFixed(2)),
      annualizedSharpe: computeSharpe(acc.rets, periodsPerYear),
      netPnlUsd: Number(acc.netPnl.toFixed(2)),
    };
  });

  const makeSplit = (
    label: string,
    startUtc: string,
    endUtc: string,
    rets: number[],
    eqs: number[],
    netUsd: number,
  ): PortfolioSplitMetrics => {
    if (rets.length < 5 || eqs.length < 5) {
      return {
        label,
        startUtc,
        endUtc,
        bars: rets.length,
        totalReturnPct: 0,
        cagrPct: 0,
        annualizedSharpe: null,
        maxDrawdownPct: 0,
        netPnlUsd: 0,
      };
    }
    const sEq = eqs[0] / (1 + (rets[0] ?? 0));
    const eEq = eqs[eqs.length - 1];
    const tRet = sEq > 1 ? (eEq / sEq - 1) * 100 : 0;
    const yrs = Math.max(0.1, rets.length / periodsPerYear);
    const cg = (Math.pow(Math.max(0.001, eEq / Math.max(1, sEq)), 1 / yrs) - 1) * 100;
    return {
      label,
      startUtc,
      endUtc,
      bars: rets.length,
      totalReturnPct: Number(tRet.toFixed(2)),
      cagrPct: Number(cg.toFixed(2)),
      annualizedSharpe: computeSharpe(rets, periodsPerYear),
      maxDrawdownPct: computeMaxDrawdownPct([sEq, ...eqs]),
      netPnlUsd: Number(netUsd.toFixed(2)),
    };
  };

  // Downsample equity curve to <= 260 points for lean JSON & snappy charts
  const eqStep = Math.max(1, Math.floor(equityCurveFull.length / 260));
  const equityCurve = equityCurveFull.filter((_, idx) => idx % eqStep === 0 || idx === equityCurveFull.length - 1);

  const firstTsUtc = firstActiveT >= 0 ? new Date(panel.timestamps[firstActiveT]).toISOString() : null;
  const lastTsUtc = lastActiveT >= 0 ? new Date(panel.timestamps[lastActiveT]).toISOString() : null;

  const exploratorySplit = makeSplit(
    'EXPLORATORY_TRAIN_VALID',
    firstTsUtc ?? '2022-01-01T00:00:00Z',
    contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.exploratoryTrainValidEndUtc,
    trainRets,
    trainEqs,
    trainNetPnl,
  );
  const internalOosSplit = makeSplit(
    'INTERNAL_TEMPORAL_OOS_NON_VIRGIN',
    contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.internalTemporalOosStartUtc,
    contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.internalTemporalOosEndUtc,
    oosRets,
    oosEqs,
    oosNetPnl,
  );

  // Honest candidate gate verdict
  const reasons: string[] = [];
  let verdict: PortfolioBacktestResult['verdict'] = 'CANDIDATE_FAIL';
  if (activeBars < 180 * B) {
    verdict = 'INSUFFICIENT_DATA';
    reasons.push(`Active bars (${activeBars}) below minimum 180-day span.`);
  } else {
    const sharpeOk = (annSharpe ?? -99) >= 0.8;
    const ddOk = maxDdPct <= 35;
    const oosOk = (internalOosSplit.annualizedSharpe ?? -99) >= 0.3;
    const posYears = byYear.filter(y => y.bars >= 90 * B && y.returnPct > 0).length;
    const validYears = byYear.filter(y => y.bars >= 90 * B).length;
    const yrOk = validYears > 0 && posYears / validYears >= 0.6;

    if (!sharpeOk) reasons.push(`Annualized Sharpe ${annSharpe ?? '--'} < 0.80`);
    if (!ddOk) reasons.push(`Max Drawdown ${maxDdPct}% > 35%`);
    if (!oosOk) reasons.push(`Internal OOS Sharpe ${internalOosSplit.annualizedSharpe ?? '--'} < 0.30`);
    if (!yrOk) reasons.push(`Positive years ${posYears}/${validYears} < 60%`);

    if (sharpeOk && ddOk && oosOk && yrOk) {
      verdict = 'CANDIDATE_PASS_EXPLORATORY';
      reasons.push(
        'Passed M3 exploratory portfolio criteria (Sharpe >= 0.80, MaxDD <= 35%, Internal OOS Sharpe >= 0.30, >= 60% positive years). Exploratory only; not production-certified.',
      );
    } else if ((annSharpe ?? -99) >= 0.35 && totalReturnPct > 0) {
      verdict = 'MARGINAL_EXPLORATORY';
    } else {
      verdict = 'CANDIDATE_FAIL';
    }
  }

  return {
    strategyId: cfg.strategyId,
    familyId: cfg.familyId,
    label: cfg.label,
    modelId: cfg.modelId,
    usesCuratedStaticSector: spec.usesCuratedStaticSector,
    config: cfg,
    engineVersion: PORTFOLIO_ENGINE_VERSION,
    runtimeMode: 'STANDALONE_NODE_EXPLORATORY',
    productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY',
    pitStatus: panel.pitStatus,
    firstTsUtc,
    lastTsUtc,
    activeBars,
    rebalanceCount,
    delistedExitsCount,
    betaNeutralInfeasibleBars,
    fundingCoverageRatio:
      fundingExpectedPosBars > 0 ? Number((fundingObservedPosBars / fundingExpectedPosBars).toFixed(4)) : 0,
    totalReturnPct: Number(totalReturnPct.toFixed(2)),
    cagrPct: Number(cagrPct.toFixed(2)),
    annualizedVolPct: Number(annVolPct.toFixed(2)),
    annualizedSharpe: annSharpe,
    sortinoRatio: sortino,
    calmarRatio: calmar,
    maxDrawdownPct: maxDdPct,
    winRatePct,
    annualizedTurnover: annTurnover,
    avgGrossLeverage: activeBars > 0 ? Number((grossLevSum / activeBars).toFixed(3)) : 0,
    avgNetExposure: activeBars > 0 ? Number((netExpSum / activeBars).toFixed(3)) : 0,
    avgRealizedBtcBeta: betaExpCnt > 0 ? Number((betaExpSum / betaExpCnt).toFixed(3)) : null,
    corrWithBtc: alignCorr(btcBench.dailyReturns),
    corrWithEth: alignCorr(ethBench.dailyReturns),
    attribution: {
      initialCapitalUsd: cfg.initialCapitalUsd,
      endingEquityUsd: Number(equity.toFixed(2)),
      netPnlUsd: Number(netPnlUsd.toFixed(2)),
      pricePnlUsd: Number(cumPricePnl.toFixed(2)),
      fundingPnlUsd: Number(cumFundingPnl.toFixed(2)),
      feeSlippagePnlUsd: Number(cumFeeSlippagePnl.toFixed(2)),
      marketImpactPnlUsd: Number(cumMarketImpactPnl.toFixed(2)),
      longLegPnlUsd: Number(cumLongLegPnl.toFixed(2)),
      shortLegPnlUsd: Number(cumShortLegPnl.toFixed(2)),
      accountingResidualUsd: Number(accountingResidualUsd.toFixed(4)),
      independentLedgerResidualUsd: Number(independentLedgerResidualUsd.toFixed(4)),
      endingCashUsd: Number(ledgerCashUsd.toFixed(2)),
      realizedPnlUsd: Number(ledgerRealizedPnlUsd.toFixed(2)),
      unrealizedPnlUsd: Number(finalUnrealizedPnlUsd.toFixed(2)),
      maxMarginUtilizationPct: Number(maxMarginUtilizationPct.toFixed(2)),
      liquidationEventsCount,
      missingFundingAudit: {
        heldPositionBars: fundingExpectedPosBars,
        missingFundingPosBars,
        missingFundingPosBarSharePct:
          fundingExpectedPosBars > 0 ? Number(((missingFundingPosBars / fundingExpectedPosBars) * 100).toFixed(4)) : 0,
        conservativeStress5bpsPerDayUsd: Number(missingFundingStressUsd.toFixed(2)),
      },
    },
    byYear,
    byRegime,
    exploratorySplit,
    internalOosSplit,
    equityCurve,
    dailyReturns,
    tailAndBetaAudit: {
      dailySkewness,
      dailyExcessKurtosis,
      top1DayDate: topDayIdx >= 0 ? dailyReturns[topDayIdx].date : null,
      top1DayReturnPct: topDayIdx >= 0 ? Number((dailyReturns[topDayIdx].ret * 100).toFixed(2)) : null,
      worst1DayDate: worstDayIdx >= 0 ? dailyReturns[worstDayIdx].date : null,
      worst1DayReturnPct: worstDayIdx >= 0 ? Number((dailyReturns[worstDayIdx].ret * 100).toFixed(2)) : null,
      exTop1DaySharpe,
      exTop1DayCagrPct,
      realizedFullSampleBtcBeta,
      maxAbsRolling60dBtcBeta,
      rolling60dBtcBetaStd,
      dynamicWeightsUsed,
    },
    verdict,
    verdictReasons: reasons,
  };
}

/**
 * Pre-registered finite M3 Candidate Strategy Suite across all 6 candidate families,
 * construction modes, cadences (1D & 4H), cost stress (1x/1.5x/2x), and +1 bar delay.
 */
export const PRE_REGISTERED_M3_SUITE: PortfolioBacktestConfig[] = [
  // Family 1: CAND-CS-MFMT (Original 8F & Crypto 8F controls)
  {
    strategyId: 'CAND_CS_MFMT_ORIG8F_LS_7D',
    familyId: 'CAND-CS-MFMT',
    label: 'Orig 8F Approx (LS 7d EW)',
    modelId: 'ORIG_8F_APPROX',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'EQUAL_WEIGHT',
  },
  {
    strategyId: 'CAND_CS_MFMT_CRYPTO8F_LS_7D',
    familyId: 'CAND-CS-MFMT',
    label: 'Crypto 8F EW (LS 7d EW)',
    modelId: 'CRYPTO_8F_EW',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'EQUAL_WEIGHT',
  },
  {
    strategyId: 'CAND_CS_MFMT_4STAGE_LS_7D',
    familyId: 'CAND-CS-MFMT',
    label: 'Crypto 4-Stage Layered (LS 7d IV)',
    modelId: 'CRYPTO_LAYERED_4STAGE',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },

  // Family 2: CAND-CS-FLOW (Standalone E01)
  {
    strategyId: 'CAND_CS_FLOW_E01_LS_7D',
    familyId: 'CAND-CS-FLOW',
    label: 'Taker Flow E01 (LS 7d IV)',
    modelId: 'SINGLE_FLOW_E01',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },

  // Family 3: CAND-CS-CROWD (Standalone E02)
  {
    strategyId: 'CAND_CS_CROWD_E02_LS_7D',
    familyId: 'CAND-CS-CROWD',
    label: 'Funding Crowding E02 (LS 7d IV)',
    modelId: 'SINGLE_CROWD_E02',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_CROWD_E02_LS_14D',
    familyId: 'CAND-CS-CROWD',
    label: 'Funding Crowding E02 (LS 14d IV)',
    modelId: 'SINGLE_CROWD_E02',
    interval: '1d',
    rebalanceDays: 14,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_CROWD_E02_LO_7D',
    familyId: 'CAND-CS-CROWD',
    label: 'Funding Crowding E02 (Long-Only 7d IV)',
    modelId: 'SINGLE_CROWD_E02',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_ONLY',
    weighting: 'INVERSE_VOL',
  },

  // Family 4: CAND-CS-SECTOR (F04 static vs F04B causal cluster)
  {
    strategyId: 'CAND_CS_SECTOR_F04_LS_7D',
    familyId: 'CAND-CS-SECTOR',
    label: 'Curated Sector F04 (LS 7d IV, Static PIT)',
    modelId: 'SINGLE_SECTOR_F04',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_SECTOR_F04B_LS_7D',
    familyId: 'CAND-CS-SECTOR',
    label: 'Causal Cluster F04B (LS 7d IV)',
    modelId: 'SINGLE_CLUSTER_F04B',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },

  // Family 5: CAND-CS-REV (Independent reversal strategies)
  {
    strategyId: 'CAND_CS_REV_F01B_LS_7D',
    familyId: 'CAND-CS-REV',
    label: '5D Reversal -F01B (LS 7d IV)',
    modelId: 'SINGLE_REV_SHORT_F01B',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_REV_F03_LS_7D',
    familyId: 'CAND-CS-REV',
    label: '1M Residual Reversal -F03 (LS 7d IV)',
    modelId: 'SINGLE_REV_RESID_F03',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },

  // Family 6: CAND-CS-MF-CRYPTO (Main crypto-native multi-factor candidates + ablations + stress tests)
  {
    strategyId: 'CAND_CS_MF_DUAL_LS_7D_EW',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Dual Core E01+E02 (LS 7d EW)',
    modelId: 'DUAL_FLOW_CROWD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'EQUAL_WEIGHT',
  },
  {
    strategyId: 'CAND_CS_MF_3F_LS_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Crypto-Native 3F (LS 7d IV)',
    modelId: 'CRYPTO_NATIVE_3F',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_7D_EW',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 7d EW)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'EQUAL_WEIGHT',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 7d Inverse-Vol)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_7D_RB',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 7d Risk-Budget F08)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'RISK_BUDGET_F08',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_LO_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (Long-Only 7d IV)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_ONLY',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_BN_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (Beta-Neutral 7d IV)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'BETA_NEUTRAL',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_VT_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (Vol-Target 20% 7d IV)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'VOL_TARGET',
    weighting: 'INVERSE_VOL',
  },
  // Cadence sensitivity (3d, 14d, 21d on 1D)
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_3D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 3d IV)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 3,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_14D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 14d IV)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 14,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_21D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 21d IV)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 21,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  // Cost stress (1.5x = 36 bps, 2x = 48 bps) & +1 bar delay stress
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_7D_COST36',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 7d IV, 1.5x Cost 36bps)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
    costBpsRoundTrip: 36,
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_7D_COST48',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 7d IV, 2x Cost 48bps)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
    costBpsRoundTrip: 48,
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_LS_7D_DELAY2',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (LS 7d IV, +1 Bar Delay)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
    executionDelayBars: 2,
  },
  // Alternative multi-factor blends
  {
    strategyId: 'CAND_CS_MF_PLUSREV_LS_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Crypto-Native + Residual Rev (LS 7d IV)',
    modelId: 'CRYPTO_NATIVE_PLUS_REV',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_ICIR_LS_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Causal 180d ICIR Shrinkage (LS 7d IV)',
    modelId: 'CAUSAL_ICIR_SHRINKAGE',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_LOWDIN_LS_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Löwdin Orthogonal Blend (LS 7d IV)',
    modelId: 'LOWDIN_ORTHO_BLEND',
    interval: '1d',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  // 4H Cadence tests (3d & 7d)
  {
    strategyId: 'CAND_CS_MF_RMGD_4H_LS_3D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (4H LS 3d IV)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '4h',
    rebalanceDays: 3,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
  {
    strategyId: 'CAND_CS_MF_RMGD_4H_LS_7D_IV',
    familyId: 'CAND-CS-MF-CRYPTO',
    label: 'Risk-Managed Core (4H LS 7d IV)',
    modelId: 'CRYPTO_NATIVE_RISK_MGD',
    interval: '4h',
    rebalanceDays: 7,
    construction: 'LONG_SHORT',
    weighting: 'INVERSE_VOL',
  },
];

/**
 * Execute the full pre-registered M3 candidate strategy suite, persisting the report and
 * recording EVERY trial (both successes and failures) in `experimentRegistry.ts`.
 */
export function runM3PortfolioSuite(options?: {
  configs?: PortfolioBacktestConfig[];
  archiveStore?: HistoricalArchiveStore;
  persistArtifact?: boolean;
  recordInExperimentRegistry?: boolean;
  artifactsDir?: string;
}): M3PortfolioSuiteReport {
  const t0 = performance.now();
  const store = options?.archiveStore ?? defaultHistoricalArchiveStore;
  const contract = loadFactorResearchContract();
  const configs = options?.configs ?? PRE_REGISTERED_M3_SUITE;
  const allFactorIds = contract.factorCatalog.map(f => f.id);

  // Cache panel, computed factor panel, regimes, and computed model panels per interval
  const intervalCache = new Map<
    ArchiveInterval,
    {
      panel: UnbalancedPanel;
      computed: ComputedFactorPanel;
      regimes: Array<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL'>;
      fwd7dTotalLong: Array<Array<number | null>> | null;
      models: Map<string, ComputedMultiFactorPanel>;
    }
  >();

  const getIntervalEnv = (interval: ArchiveInterval) => {
    let env = intervalCache.get(interval);
    if (!env) {
      const panel = store.loadUnbalancedPanel(interval);
      const computed = computeFactorPanel(panel, {
        factorIds: allFactorIds,
        cacheKey: `${interval}:${panel.archiveRootSha256}:${allFactorIds.join(',')}`,
      });
      const regimes = computeCausalMarketRegimes(panel);
      env = { panel, computed, regimes, fwd7dTotalLong: null, models: new Map() };
      intervalCache.set(interval, env);
    }
    return env;
  };

  const results: PortfolioBacktestResult[] = [];
  for (const cfg of configs) {
    const env = getIntervalEnv(cfg.interval);
    let mp = env.models.get(cfg.modelId);
    if (!mp) {
      const spec = getMultiFactorModelSpec(cfg.modelId)!;
      if (spec.scheme === 'CAUSAL_ICIR_SHRINKAGE') {
        if (!env.fwd7dTotalLong) {
          env.fwd7dTotalLong = computeTradableForwardReturnsAndFunding(env.panel, 7 * env.panel.barsPerDay).totalLongRet;
        }
        mp = computeMultiFactorModelPanel(
          spec,
          env.computed,
          env.panel,
          env.fwd7dTotalLong,
          7 * env.panel.barsPerDay,
        );
      } else {
        mp = computeMultiFactorModelPanel(spec, env.computed, env.panel);
      }
      env.models.set(cfg.modelId, mp);
    }
    const res = runSharedCapitalPortfolioBacktest(
      cfg,
      { panel: env.panel, computed: env.computed, modelPanel: mp, regimes: env.regimes },
      store,
    );
    results.push(res);

    if (options?.recordInExperimentRegistry !== false) {
      const specHash = crypto.createHash('sha256').update(JSON.stringify(res.config)).digest('hex').slice(0, 16);
      defaultExperimentRegistry.recordArchiveExperiment({
        runId: specHash,
        sessionId: 'm3-cs-mf-crypto-suite',
        specId: res.strategyId,
        specName: '[' + res.familyId + '] ' + res.label,
        specHash,
        timeframe: res.config.interval + '/' + res.config.rebalanceDays + 'd',
        symbols: env.panel.symbols,
        outcome: res.verdict === 'INSUFFICIENT_DATA' ? 'VALIDATION_BLOCKED' : 'SUCCEEDED',
        failureReason: res.verdict === 'INSUFFICIENT_DATA' ? res.verdict : null,
        dataFingerprintSha256: env.panel.archiveRootSha256,
        barCount: null,
        trialsEvaluatedInRun: 1,
        engineVersion: PORTFOLIO_ENGINE_VERSION,
        costModelVersion: 'rt_' + res.config.costBpsRoundTrip + 'bps_sqrt_impact_' + res.config.impactCoeffBps + 'bps',
        metrics: {
          totalReturn1xPct: res.totalReturnPct,
          sharpe1x: res.annualizedSharpe,
          maxDrawdownPct: res.maxDrawdownPct,
        },
      });
    }
  }

  // Compute aligned BTC/ETH benchmarks on 1D active span
  const env1d = getIntervalEnv('1d');
  const firstMs = results.find(r => r.config.interval === '1d' && r.firstTsUtc)?.firstTsUtc
    ? Date.parse(results.find(r => r.config.interval === '1d' && r.firstTsUtc)!.firstTsUtc!)
    : env1d.panel.timestamps[0];
  const lastMs = env1d.panel.timestamps[env1d.panel.timestamps.length - 1];
  const btcBench = computeBenchmarkStats(env1d.panel, 'BTCUSDT', firstMs, lastMs);
  const ethBench = computeBenchmarkStats(env1d.panel, 'ETHUSDT', firstMs, lastMs);

  // Build family summary
  const families: CandidateFamilyId[] = [
    'CAND-CS-MFMT',
    'CAND-CS-FLOW',
    'CAND-CS-CROWD',
    'CAND-CS-SECTOR',
    'CAND-CS-REV',
    'CAND-CS-MF-CRYPTO',
  ];
  const familySummary = families.map(familyId => {
    const members = results.filter(r => r.familyId === familyId);
    const sorted = members.slice().sort((a, b) => (b.annualizedSharpe ?? -99) - (a.annualizedSharpe ?? -99));
    const best = sorted[0];
    return {
      familyId,
      variantsTested: members.length,
      passedCount: members.filter(r => r.verdict === 'CANDIDATE_PASS_EXPLORATORY').length,
      bestStrategyId: best?.strategyId ?? '--',
      bestSharpe: best?.annualizedSharpe ?? null,
      bestCagrPct: best?.cagrPct ?? 0,
      bestMaxDrawdownPct: best?.maxDrawdownPct ?? 0,
    };
  });

  const topCandidateIds = results
    .filter(r => r.verdict === 'CANDIDATE_PASS_EXPLORATORY' && r.config.costBpsRoundTrip === 24 && r.config.executionDelayBars === 1)
    .sort((a, b) => (b.annualizedSharpe ?? -99) - (a.annualizedSharpe ?? -99))
    .slice(0, 6)
    .map(r => r.strategyId);

  const simpleBase = results.find(r => r.strategyId === 'CAND_CS_CROWD_E02_LS_7D');
  const complexCompareIds = [
    'CAND_CS_MF_RMGD_LS_7D_IV',
    'CAND_CS_MF_RMGD_BN_7D_IV',
    'CAND_CS_MF_RMGD_4H_LS_7D_IV',
    'CAND_CS_MF_ICIR_LS_7D_IV',
  ];
  const simpleVsComplexComparison = simpleBase
    ? {
        simpleBaselineId: simpleBase.strategyId,
        simpleSharpe: simpleBase.annualizedSharpe,
        simpleCagrPct: simpleBase.cagrPct,
        simpleMaxDdPct: simpleBase.maxDrawdownPct,
        simpleCalmar: simpleBase.calmarRatio,
        comparisons: complexCompareIds
          .map(cid => results.find(r => r.strategyId === cid))
          .filter((r): r is PortfolioBacktestResult => Boolean(r))
          .map(r => {
            const srDelta =
              r.annualizedSharpe !== null && simpleBase.annualizedSharpe !== null
                ? Number((r.annualizedSharpe - simpleBase.annualizedSharpe).toFixed(3))
                : null;
            const calmarDelta =
              r.calmarRatio !== null && simpleBase.calmarRatio !== null
                ? Number((r.calmarRatio - simpleBase.calmarRatio).toFixed(3))
                : null;
            const ddDelta = Number((r.maxDrawdownPct - simpleBase.maxDrawdownPct).toFixed(2));
            return {
              complexStrategyId: r.strategyId,
              sharpeDelta: srDelta,
              cagrDeltaPct: Number((r.cagrPct - simpleBase.cagrPct).toFixed(2)),
              maxDdDeltaPct: ddDelta,
              calmarDelta,
              beatsSimpleOnSharpe: (srDelta ?? -1) > 0,
              beatsSimpleOnCalmar: (calmarDelta ?? -1) > 0,
              note:
                (srDelta ?? -1) > 0
                  ? `Outperforms single-factor E02 on both Sharpe (+${srDelta}) and MaxDD (${ddDelta}pp).`
                  : `Lower raw Sharpe (${srDelta}) than single-factor E02, but reduces MaxDD by ${Math.abs(ddDelta)}pp (Calmar ${calmarDelta !== null && calmarDelta >= 0 ? '+' : ''}${calmarDelta ?? '--'}).`,
            };
          }),
      }
    : undefined;

  const manifest = store.loadManifest();
  const report: M3PortfolioSuiteReport = {
    schemaVersion: 'sigforge.m3_portfolio_suite.v1',
    engineVersion: PORTFOLIO_ENGINE_VERSION,
    generatedAtUtc: new Date().toISOString(),
    elapsedMs: Number((performance.now() - t0).toFixed(1)),
    runtimeMode: 'STANDALONE_NODE_EXPLORATORY',
    authoritativeKernelAttached: false,
    productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY',
    archiveRootSha256: manifest?.rootSha256 ?? env1d.panel.archiveRootSha256,
    pitStatus: manifest?.readiness.researchReadyStatus ?? 'PARTIAL_PIT',
    prospectiveHoldoutLockUtc: contract.dataUsageAndHoldoutGovernance.prospectiveHoldoutLockStartUtc,
    totalTrialsRecorded: results.length,
    benchmarks: {
      btc: btcBench,
      eth: ethBench,
    },
    results,
    familySummary,
    topCandidateIds,
    simpleVsComplexComparison,
  };

  if (options?.persistArtifact !== false) {
    const outDir = path.resolve(options?.artifactsDir ?? DEFAULT_RESEARCH_ARTIFACTS_DIR);
    fs.mkdirSync(outDir, { recursive: true });
    const outPath = path.join(outDir, 'm3_portfolio_suite.latest.json');
    const tmp = `${outPath}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(report, null, 2), 'utf-8');
    fs.renameSync(tmp, outPath);
  }

  return report;
}

export function loadPersistedM3PortfolioSuite(
  artifactsDir = DEFAULT_RESEARCH_ARTIFACTS_DIR,
): M3PortfolioSuiteReport | null {
  const safeBase = path.resolve(artifactsDir);
  const filePath = path.resolve(safeBase, 'm3_portfolio_suite.latest.json');
  if (!filePath.startsWith(safeBase + path.sep) || !fs.existsSync(filePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf-8')) as M3PortfolioSuiteReport;
  } catch {
    return null;
  }
}

void computeDeflatedSharpeRatio;
void median;
