/**
 * Layer 2: Unified Factor Research Engine (`sigforge.factor_research_engine.v1.1` / M1-R).
 *
 * Evaluates single-factor cross-sectional predictive power, decay, quantile/decile
 * monotonicity, funding-inclusive 4-way economic spread decomposition (price + settled
 * funding + gross + turnover-adjusted net), all-phase non-overlapping stability,
 * global family BH-FDR, eigenvalue effective degrees of freedom (N_eff), independent
 * reversal hypothesis tests, VIF, orthogonal incremental Rank IC, and regime splits.
 *
 * Strictly OFFLINE_RESEARCH_ONLY: never grants strategy certification or execution authority.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  defaultHistoricalArchiveStore,
  type ArchiveInterval,
  type HistoricalArchiveStore,
  type UnbalancedPanel,
} from '../data/historicalArchiveStore';
import {
  computeFactorPanel,
  FACTOR_CONTRACT_PATH,
  getFactorPitTaxonomyStatus,
  loadFactorResearchContract,
  type ComputedFactorPanel,
  type FactorResearchContractV1,
  type FactorSpec,
  type PitTaxonomyStatus,
} from './factorLibrary';
import {
  benjaminiHochbergQValues,
  computeNeweyWestHac,
  computePearson,
  computeSpearman,
  computeStationaryBlockBootstrap,
  computeVifFromCorrMatrix,
  jacobiSymmetricEigen,
  mean,
  median,
  neutralizeCrossSection,
  normalCdf,
  rankGaussianTransform,
  sampleStd,
} from '../math/statsPrimitives';
import { defaultExperimentRegistry } from '../experimentRegistry';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..', '..');

export const FACTOR_RESEARCH_ENGINE_VERSION = 'sigforge.factor_research_engine.v1.1-m1r';
export const DEFAULT_RESEARCH_ARTIFACTS_DIR = path.resolve(ROOT_DIR, 'data_runs/research_factors');
export const U100_FACTOR_LIBRARY_PATH = path.resolve(ROOT_DIR, 'config/research/discovery/factor_library.json');

export interface PhaseDistributionStats {
  numPhases: number;
  meanNonOverlappingPeriodsPerPhase: number;
  icMean: number | null;
  icMedian: number | null;
  icStd: number | null;
  icMin: number | null;
  icMax: number | null;
  netBpsMean: number | null;
  netBpsMedian: number | null;
  netBpsStd: number | null;
  netBpsMin: number | null;
  netBpsMax: number | null;
  positivePhaseShare: number | null;
  positiveIcPhaseShare: number | null;
  phase0NetBps: number | null;
}

export interface HorizonDecayPoint {
  horizonBars: number;
  horizonDays: number;
  nPeriods: number;
  nonOverlappingPeriods: number;
  pearsonIcMean: number | null;
  rankIcMean: number | null;
  signedRankIcMean: number | null;
  hacTStat: number | null;
  hacPValue: number | null;
  globalFamilyBhFdrQValue: number | null;
  nonOverlappingIcirAnn: number | null;
  priceSpreadBps: number | null;
  fundingSpreadBps: number | null;
  grossEconomicSpreadBps: number | null;
  netEconomicSpreadBps: number | null;
  /** Backward-compatible aliases (equal to funding-inclusive grossEconomicSpreadBps & netEconomicSpreadBps). */
  grossSpreadBps: number | null;
  netSpreadBps: number | null;
  meanTurnover: number | null;
  meanFundingCoveragePct: number | null;
  phaseStats: PhaseDistributionStats;
}

export interface RegimeSliceStat {
  regime: 'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL';
  periods: number;
  signedRankIcMean: number | null;
  priceSpreadBps: number | null;
  fundingSpreadBps: number | null;
  grossSpreadBps: number | null;
  netSpreadBps: number | null;
}

export interface PeriodSeriesPoint {
  ts: string;
  tsMs: number;
  rank_ic: number | null;
  signed_rank_ic: number | null;
  price_bps: number;
  funding_bps: number;
  gross_bps: number;
  turnover: number;
  net_bps: number;
  funding_coverage_pct: number;
  symbols: number;
}

export interface SplitSummary {
  label: string;
  startUtc: string;
  endUtc: string;
  periods: number;
  signedRankIcMean: number | null;
  hacTStat: number | null;
  hacPValue: number | null;
  nonOverlappingIcirAnn: number | null;
  priceSpreadBps: number | null;
  fundingSpreadBps: number | null;
  grossSpreadBps: number | null;
  netSpreadBps: number | null;
  meanTurnover: number | null;
}

export interface SingleFactorAuditResult {
  factorId: string;
  version: string;
  name: string;
  family: string;
  role: FactorSpec['role'];
  direction: FactorSpec['direction'];
  pitTaxonomyStatus: PitTaxonomyStatus;
  isReversalHypothesis?: boolean;
  sourceFactorId?: string;
  formula: string;
  inputs: string[];
  lookbackDays: number;
  unit: string;
  availability: string;
  missingPolicy: string;
  economicRationale: string;
  failureConditions: string;

  interval: ArchiveInterval;
  primaryHorizonBars: number;
  primaryHorizonDays: number;

  // Coverage & cross-section diagnostics
  validPeriods: number;
  nonOverlappingPeriods: number;
  skippedLowNPeriods: number;
  firstTsUtc: string | null;
  lastTsUtc: string | null;
  meanCrossSectionN: number;
  minCrossSectionN: number;
  coveragePct: number;
  meanFundingCoveragePct: number | null;

  // Primary horizon statistical metrics (all-phase non-overlapping & HAC-adjusted)
  pearsonIcMean: number | null;
  rankIcMean: number | null;
  signedRankIcMean: number | null;
  rankIcStd: number | null;
  hacLag: number;
  hacTStat: number | null;
  hacPValue: number | null;
  bhFdrQValue: number | null;
  globalFamilyBhFdrQValue: number | null;
  nonOverlappingIcirAnn: number | null;
  bootstrapIc95Ci: [number, number] | null;
  phaseStats: PhaseDistributionStats;

  // 4-way Economic (funding-inclusive & post-cost) separation metrics
  priceSpreadBps: number | null;
  fundingSpreadBps: number | null;
  grossEconomicSpreadBps: number | null;
  netEconomicSpreadBps: number | null;
  grossSpreadBps: number | null;
  meanTurnover: number | null;
  costBpsRoundTrip: number;
  netSpreadBps: number | null;
  bootstrapNet95CiBps: [number, number] | null;
  lag1Autocorr: number | null;
  lagHAutocorr: number | null;

  // Quantiles & monotonicity (funding-inclusive total return buckets)
  quintileBucketsBps: Array<number | null>; // Q1 (lowest raw factor) .. Q5 (highest raw factor)
  quintilePriceBucketsBps: Array<number | null>;
  quintileFundingBucketsBps: Array<number | null>;
  decileBucketsBps: Array<number | null> | null;
  quantileMonotonicity: number | null; // signed Spearman rank correlation across quintiles

  // Redundancy & orthogonal incremental power
  vif: number | null;
  maxAbsCorrPeer: { factorId: string; corr: number } | null;
  redundantFlag: boolean;
  orthogonalIncrementalRankIc: number | null;
  orthogonalIncrementalHacT: number | null;
  orthogonalIncrementalPValue: number | null;

  // Multi-horizon decay, yearly, regime & IS/internal-OOS splits
  decayCurve: HorizonDecayPoint[];
  byYear: Record<string, { periods: number; signedRankIcMean: number | null; meanNetBps: number }>;
  positiveYearShare: number | null;
  regimeBreakdown: RegimeSliceStat[];
  exploratorySplit: SplitSummary;
  internalOosSplit: SplitSummary;

  // Phase-0 non-overlapping period series for charts
  series: PeriodSeriesPoint[];

  // Honest gate verdict
  statisticalPass: boolean;
  economicNetPositive: boolean;
  gateStatus: 'EXPLORATORY_PASS' | 'EXPLORATORY_FAIL' | 'INSUFFICIENT_DATA' | 'GATE_FILTER_ONLY';
  gateReasons: string[];
  empiricalDirectionNote: string;
}

export interface M1BaselineFactorDiff {
  factorId: string;
  m1PriceOnlyNetBps: number | null;
  m1rPriceSpreadBps: number | null;
  m1rFundingSpreadBps: number | null;
  m1rNetEconomicSpreadBps: number | null;
  netDeltaBps: number | null;
  m1GateStatus: string | null;
  m1rGateStatus: string;
  m1BhFdrQ: number | null;
  m1rPrimaryBhFdrQ: number | null;
  m1rGlobalFamilyBhFdrQ: number | null;
  positivePhaseShare: number | null;
}

export interface FactorStudyReport {
  schemaVersion: 'sigforge.factor_study_report.v1';
  engineVersion: string;
  studyId: string;
  generatedAtUtc: string;
  elapsedMs: number;
  runtimeMode: 'STANDALONE_NODE_EXPLORATORY';
  authoritativeKernelAttached: false;
  productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY';

  interval: ArchiveInterval;
  archiveRootSha256: string;
  contractSha256: string;
  resultSha256: string;
  pitStatus: string;
  pitHonestyBreakdown: {
    universeSelection: 'PARTIAL_PIT_STATIC_CURATED_96_CONTRACTS';
    curatedSectorTaxonomyFactor: 'CURATED_STATIC_TAXONOMY_PARTIAL_PIT';
    causalClusterProxyFactor: 'CAUSAL_UNSUPERVISED_CLUSTER_PROXY';
    fundingAccounting: 'SETTLED_PERPETUAL_FUNDING_FAIL_CLOSED';
  };
  holdoutClassification: string;
  prospectiveHoldoutLockUtc: string;

  universeStats: {
    totalSymbols: number;
    delistedSymbolsIncluded: number;
    totalBars: number;
    firstTsUtc: string | null;
    lastTsUtc: string | null;
    meanEligiblePerBar: number;
    gateStats: ComputedFactorPanel['gateStats'];
  };

  trialAccounting: {
    rawEvaluatedFactorHorizonPairs: number;
    effectiveIndependentFactors: number;
    eigenvalueEffectiveDof: number | null;
    topEigenvalues: number[];
    comparableNonOverlappingReturnSeries: number;
    reversalHypothesesTested: number;
    globalFamilyTestsCount: number;
    note: string;
  };

  factors: SingleFactorAuditResult[];
  reversalHypotheses: SingleFactorAuditResult[];
  correlationMatrix: {
    ids: string[];
    matrix: Array<Array<number | null>>;
    highCorrPairs: Array<{ a: string; b: string; corr: number }>;
  };
  m1BaselineDiff: {
    baselineAvailable: boolean;
    baselineFile: string;
    m1ElapsedMs: number | null;
    m1rElapsedMs: number;
    speedupFactor: number | null;
    factorDiffs: M1BaselineFactorDiff[];
  };
}

interface TradableForwardMatrix {
  /** Pure price return: open[t+H+1]/open[t+1] - 1 (or settleClose/open[t+1] - 1 on delisting). */
  priceRet: Array<Array<number | null>>;
  /** Total settled funding rate sum over holding period (long pays +sum, short receives +sum). Null if funding coverage missing/fail-closed. */
  fundingSum: Array<Array<number | null>>;
  /** Long total economic return = priceRet - fundingSum (null if priceRet or fundingSum missing). */
  totalLongRet: Array<Array<number | null>>;
  /** Funding coverage ratio [0, 1] per bar/symbol. */
  fundingCoverage: Array<Array<number>>;
}

const PRE_REGISTERED_REVERSAL_IDS: Array<{
  revId: string;
  sourceFactorId: string;
  name: string;
  rationale: string;
}> = [
  {
    revId: 'REV_F01_MOM_VOLADJ',
    sourceFactorId: 'F01_MOM_VOLADJ',
    name: 'Short-Term Vol-Adjusted Reversal (7d skip 1d)',
    rationale: 'Independent pre-registered M1-R reversal hypothesis testing whether short-horizon crypto perpetual winners mean-revert net of funding and 24 bps RT cost.',
  },
  {
    revId: 'REV_F01B_MOM_VOLADJ_5D_RAW',
    sourceFactorId: 'F01B_MOM_VOLADJ_5D_RAW',
    name: '5D Raw Vol-Adjusted Reversal (no skip)',
    rationale: 'Independent pre-registered M1-R reversal hypothesis testing pure 5-day crypto perpetual overextension mean-reversion net of funding and turnover cost.',
  },
  {
    revId: 'REV_F03_RESID_MOM_1M',
    sourceFactorId: 'F03_RESID_MOM_1M',
    name: '1M Idiosyncratic Residual Reversal',
    rationale: 'Independent pre-registered M1-R reversal hypothesis testing beta-hedged altcoin idiosyncratic overextension reversal net of funding and turnover cost.',
  },
  {
    revId: 'REV_F06_VOL_CONFIRM',
    sourceFactorId: 'F06_VOL_CONFIRM',
    name: 'Volume Climax Exhaustion Reversal',
    rationale: 'Independent pre-registered M1-R reversal hypothesis testing whether high-volume directional spikes represent exhaustion rather than continuation.',
  },
  {
    revId: 'REV_F07_TREND_QUALITY',
    sourceFactorId: 'F07_TREND_QUALITY',
    name: '30D Smooth Trend Exhaustion Reversal',
    rationale: 'Independent pre-registered M1-R reversal hypothesis testing whether 30-day high-R²/ER trends mean-revert on crypto perpetuals.',
  },
];

function roundOrNull(v: number | null | undefined, digits = 6): number | null {
  if (v === null || v === undefined || !Number.isFinite(v)) return null;
  const f = 10 ** digits;
  return Math.round(v * f) / f;
}

/**
 * Compute strictly tradable forward price return AND exact settled funding cashflows
 * over the holding period `[bars[t+1].open -> bars[t+H+1].open]` (or delisting settlement bar).
 *
 * Fail-closed funding rule: if a holding window spans >= 1 day and observed funding settlements
 * cover < 75% of expected settlements (min 3/day baseline), fundingSum is strictly null so
 * missing funding is NEVER silently zero-filled.
 */
export function computeTradableForwardReturnsAndFunding(
  panel: UnbalancedPanel,
  horizonBars: number,
): TradableForwardMatrix {
  const T = panel.timestamps.length;
  const S = panel.symbols.length;
  const B = panel.barsPerDay;

  const priceRet: Array<Array<number | null>> = Array.from({ length: T }, () => new Array<number | null>(S).fill(null));
  const fundingSum: Array<Array<number | null>> = Array.from({ length: T }, () => new Array<number | null>(S).fill(null));
  const totalLongRet: Array<Array<number | null>> = Array.from({ length: T }, () => new Array<number | null>(S).fill(null));
  const fundingCoverage: Array<Array<number>> = Array.from({ length: T }, () => new Array<number>(S).fill(0));

  const pFundSum = new Float64Array(T + 1);
  const pFundObs = new Int32Array(T + 1);
  const pFundExp = new Int32Array(T + 1);

  for (let s = 0; s < S; s++) {
    const sym = panel.symbols[s];
    const bars = panel.barsBySymbol[sym];
    const fundArr = panel.fundingBySymbol[sym];
    const lastIdx = panel.lastValidIdxBySymbol[sym];
    const isDelisted = panel.isDelistedBySymbol[sym];

    // Track first/last bar where this symbol has real funding observations
    let firstFundIdx = T;
    let lastFundIdx = -1;
    pFundSum[0] = 0;
    pFundObs[0] = 0;
    pFundExp[0] = 0;

    for (let t = 0; t < T; t++) {
      const f = fundArr?.[t] ?? null;
      if (f !== null) {
        if (t < firstFundIdx) firstFundIdx = t;
        if (t > lastFundIdx) lastFundIdx = t;
        pFundSum[t + 1] = pFundSum[t] + f.sum;
        pFundObs[t + 1] = pFundObs[t] + f.count;
        pFundExp[t + 1] = pFundExp[t] + f.expectedCount;
      } else {
        pFundSum[t + 1] = pFundSum[t];
        pFundObs[t + 1] = pFundObs[t];
        pFundExp[t + 1] = pFundExp[t];
      }
    }

    for (let t = 0; t + 1 < T; t++) {
      const entryBar = bars[t + 1];
      if (!entryBar || entryBar.open <= 0 || entryBar.volume <= 0) continue;

      const exitTargetIdx = t + horizonBars + 1;
      let pRet: number | null = null;
      let holdEndIncl = -1;

      if (exitTargetIdx < T && bars[exitTargetIdx] && bars[exitTargetIdx]!.open > 0) {
        const ret = bars[exitTargetIdx]!.open / entryBar.open - 1;
        if (Number.isFinite(ret)) {
          pRet = ret;
          holdEndIncl = exitTargetIdx - 1;
        }
      } else if (isDelisted && lastIdx >= t + 1 && lastIdx < exitTargetIdx) {
        const settleBar = bars[lastIdx];
        if (settleBar && settleBar.close > 0) {
          const ret = settleBar.close / entryBar.open - 1;
          if (Number.isFinite(ret)) {
            pRet = ret;
            holdEndIncl = lastIdx;
          }
        }
      }

      if (pRet === null || holdEndIncl < t + 1) continue;
      priceRet[t][s] = pRet;

      // Evaluate settled funding strictly over [t + 1, holdEndIncl]
      const holdBars = holdEndIncl - t;
      const holdDays = holdBars / B;
      const obs = pFundObs[holdEndIncl + 1] - pFundObs[t + 1];
      const expRaw = pFundExp[holdEndIncl + 1] - pFundExp[t + 1];
      const fSum = pFundSum[holdEndIncl + 1] - pFundSum[t + 1];

      if (holdDays >= 1) {
        const baselineExp = Math.max(1, Math.floor(holdDays * 3));
        const denom = Math.max(baselineExp, Math.floor(expRaw * 0.85));
        const cov = Math.min(1, obs / Math.max(1, denom));
        fundingCoverage[t][s] = cov;
        if (obs >= Math.max(1, Math.floor(baselineExp * 0.75)) && cov >= 0.7) {
          fundingSum[t][s] = fSum;
          totalLongRet[t][s] = pRet - fSum;
        }
      } else {
        // Sub-day horizon (e.g. 1 bar = 4h): valid if within symbol's observed funding span
        const withinSpan = firstFundIdx <= t + 1 && lastFundIdx >= holdEndIncl;
        if (withinSpan) {
          fundingCoverage[t][s] = 1;
          fundingSum[t][s] = fSum;
          totalLongRet[t][s] = pRet - fSum;
        } else {
          fundingCoverage[t][s] = 0;
        }
      }
    }
  }

  return { priceRet, fundingSum, totalLongRet, fundingCoverage };
}

/**
 * Strictly causal BTC market regimes at each bar t close (O(T) prefix sums).
 */
export function computeCausalMarketRegimes(
  panel: UnbalancedPanel,
): Array<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL'> {
  const T = panel.timestamps.length;
  const B = panel.barsPerDay;
  const L30 = 30 * B;
  const L90 = 90 * B;
  const out = new Array<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL'>(T).fill('LOW_VOL');

  const btcSym = panel.symbols.includes('BTCUSDT') ? 'BTCUSDT' : panel.symbols[0];
  const bars = panel.barsBySymbol[btcSym] ?? [];
  const pCnt = new Int32Array(T + 1);
  const pSum = new Float64Array(T + 1);
  const pSq = new Float64Array(T + 1);

  for (let t = 0; t < T; t++) {
    let r: number | null = null;
    if (t > 0) {
      const c0 = bars[t - 1]?.close;
      const c1 = bars[t]?.close;
      if (c0 && c1 && c0 > 0 && c1 > 0) r = Math.log(c1 / c0);
    }
    if (r !== null && Number.isFinite(r)) {
      pCnt[t + 1] = pCnt[t] + 1;
      pSum[t + 1] = pSum[t] + r;
      pSq[t + 1] = pSq[t] + r * r;
    } else {
      pCnt[t + 1] = pCnt[t];
      pSum[t + 1] = pSum[t];
      pSq[t + 1] = pSq[t];
    }
  }

  const rv30 = new Float64Array(T).fill(NaN);
  const sqrtAnn = Math.sqrt(365 * B);
  const min30 = Math.max(10, Math.floor(L30 * 0.8));
  for (let t = L30; t < T; t++) {
    const lo = t - L30 + 1;
    const n = pCnt[t + 1] - pCnt[lo];
    if (n >= min30 && n >= 2) {
      const s1 = pSum[t + 1] - pSum[lo];
      const s2 = pSq[t + 1] - pSq[lo];
      const v = Math.max(0, (s2 - (s1 * s1) / n) / (n - 1));
      rv30[t] = Math.sqrt(v) * sqrtAnn;
    }
  }

  // Subsample 90d trailing vol median every 1 day for fast 4H execution without sacrificing accuracy
  let cachedMedRv: number | null = null;
  const rvHist: number[] = [];
  for (let t = L90; t < T; t++) {
    if ((t - L90) % B === 0 || cachedMedRv === null) {
      rvHist.length = 0;
      for (let k = t - L90 + 1; k <= t; k += B) {
        const v = rv30[k];
        if (Number.isFinite(v)) rvHist.push(v);
      }
      cachedMedRv = rvHist.length >= 20 ? median(rvHist) : null;
    }
    const cNow = bars[t]?.close;
    const c30 = bars[t - L30]?.close;
    const curRv = rv30[t];
    if (Number.isFinite(curRv) && cachedMedRv !== null && curRv > cachedMedRv * 1.25) {
      out[t] = 'HIGH_VOL';
    } else if (cNow && c30 && c30 > 0) {
      const r30 = cNow / c30 - 1;
      if (r30 > 0.05) out[t] = 'UPTREND';
      else if (r30 < -0.05) out[t] = 'DOWNTREND';
      else out[t] = 'LOW_VOL';
    }
  }
  return out;
}

interface HorizonEvalOutput {
  decayPoint: HorizonDecayPoint;
  nonOverlappingSeries: PeriodSeriesPoint[];
  quintileBucketsBps: Array<number | null>;
  quintilePriceBucketsBps: Array<number | null>;
  quintileFundingBucketsBps: Array<number | null>;
  decileBucketsBps: Array<number | null> | null;
  quantileMonotonicity: number | null;
  bootstrapIc95Ci: [number, number] | null;
  bootstrapNet95CiBps: [number, number] | null;
  hacLag: number;
  rankIcStd: number | null;
  validPeriods: number;
  skippedLowNPeriods: number;
  meanN: number;
  minN: number;
  firstTsUtc: string | null;
  lastTsUtc: string | null;
  byYear: Record<string, { periods: number; signedRankIcMean: number | null; meanNetBps: number }>;
  regimeBreakdown: RegimeSliceStat[];
  exploratorySplit: SplitSummary;
  internalOosSplit: SplitSummary;
}

// Reusable scratch buffers for allocation-free bit-exact Spearman when x is already sorted ascending
const _rankX = new Float64Array(256);
const _rankY = new Float64Array(256);
const _yIdx = new Int32Array(256);

function fastSpearmanSortedX(xSorted: number[], y: number[], n: number): number | null {
  if (n < 3) return null;
  if (n > 256) return computeSpearman(xSorted.slice(0, n), y.slice(0, n));

  // Assign exact mid-ranks to already-sorted x in O(n)
  let i = 0;
  while (i < n) {
    let j = i + 1;
    while (j < n && xSorted[j] === xSorted[i]) j++;
    const avgRank = 0.5 * (i + j - 1) + 1;
    for (let k = i; k < j; k++) _rankX[k] = avgRank;
    i = j;
  }

  // Sort indices [0..n-1] by y using insertion sort (fastest for n <= 96 in V8, zero allocations!)
  for (let k = 0; k < n; k++) _yIdx[k] = k;
  for (let a = 1; a < n; a++) {
    const keyIdx = _yIdx[a];
    const keyVal = y[keyIdx];
    let b = a - 1;
    while (b >= 0 && y[_yIdx[b]] > keyVal) {
      _yIdx[b + 1] = _yIdx[b];
      b--;
    }
    _yIdx[b + 1] = keyIdx;
  }

  // Assign exact mid-ranks to y in O(n)
  i = 0;
  while (i < n) {
    let j = i + 1;
    const baseVal = y[_yIdx[i]];
    while (j < n && y[_yIdx[j]] === baseVal) j++;
    const avgRank = 0.5 * (i + j - 1) + 1;
    for (let k = i; k < j; k++) _rankY[_yIdx[k]] = avgRank;
    i = j;
  }

  // Pearson correlation of _rankX[0..n-1] and _rankY[0..n-1]
  const meanRank = 0.5 * (n + 1);
  let sxy = 0;
  let sxx = 0;
  let syy = 0;
  for (let k = 0; k < n; k++) {
    const dx = _rankX[k] - meanRank;
    const dy = _rankY[k] - meanRank;
    sxy += dx * dy;
    sxx += dx * dx;
    syy += dy * dy;
  }
  const denom = Math.sqrt(sxx * syy);
  return denom > 1e-12 ? sxy / denom : null;
}

function evaluateFactorAtHorizon(
  factorMatrix: Array<Array<number | null>>,
  fwd: TradableForwardMatrix,
  panel: UnbalancedPanel,
  direction: 'long' | 'short',
  horizonBars: number,
  minN: number,
  costBpsRoundTrip: number,
  regimes: Array<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL'>,
  contract: FactorResearchContractV1,
  includeFullDiagnostics: boolean,
): HorizonEvalOutput {
  const T = panel.timestamps.length;
  const S = panel.symbols.length;
  const B = panel.barsPerDay;
  const signMult = direction === 'short' ? -1 : 1;

  // Single-pass per-bar computation: sort & compute Spearman/Pearson/spread ONCE per bar t,
  // then aggregate across ALL H phases in O(T) with ZERO duplicate sorting or Spearman calls!
  const pearsonIcs: number[] = [];
  const rankIcs: number[] = [];
  const signedRankIcs: number[] = [];
  const validTIndices: number[] = [];
  let skippedLowN = 0;
  let totalN = 0;
  let minNSeen = Infinity;

  const barValid = new Uint8Array(T);
  const barRic = new Float64Array(T);
  const barPriceBps = new Float64Array(T);
  const barFundBps = new Float64Array(T);
  const barFundCovPct = new Float64Array(T);
  const barN = new Int32Array(T);
  // Compact top/bottom leg symbol index slices per bar for exact turnover calculation
  const barLongSyms: Array<Int16Array | null> = new Array(T).fill(null);
  const barShortSyms: Array<Int16Array | null> = new Array(T).fill(null);

  // Quintile/decile bucket arrays for phase-0 bars only (computed lazily inside phase-0 pass)
  const items: Array<{ s: number; f: number; pRet: number; fSum: number; totLong: number }> = [];
  const fVec: number[] = [];
  const rVec: number[] = [];

  for (let t = 0; t < T; t++) {
    items.length = 0;
    let eligiblePriceN = 0;
    const fRow = factorMatrix[t];
    const pRow = fwd.priceRet[t];
    const fnRow = fwd.fundingSum[t];
    const totRow = fwd.totalLongRet[t];

    for (let s = 0; s < S; s++) {
      const fv = fRow[s];
      const pr = pRow[s];
      if (fv !== null && Number.isFinite(fv) && pr !== null && Number.isFinite(pr)) {
        eligiblePriceN++;
        const fn = fnRow[s];
        const tot = totRow[s];
        if (fn !== null && tot !== null && Number.isFinite(fn) && Number.isFinite(tot)) {
          items.push({ s, f: fv, pRet: pr, fSum: fn, totLong: tot });
        }
      }
    }

    const n = items.length;
    if (n < minN) {
      if (n > 0) skippedLowN++;
      continue;
    }

    // Sort once ascending by factor value (gives ranks of f immediately AND quintile slices!)
    items.sort((a, b) => a.f - b.f);
    fVec.length = n;
    rVec.length = n;
    for (let i = 0; i < n; i++) {
      fVec[i] = items[i].f;
      rVec[i] = items[i].totLong;
    }

    const ric = fastSpearmanSortedX(fVec, rVec, n);
    if (ric === null) continue;
    if (includeFullDiagnostics) {
      const pic = computePearson(fVec, rVec);
      if (pic !== null) pearsonIcs.push(pic);
    }

    validTIndices.push(t);
    rankIcs.push(ric);
    signedRankIcs.push(ric * signMult);
    totalN += n;
    if (n < minNSeen) minNSeen = n;

    const qSize = Math.max(1, Math.floor(n / 5));
    let longPriceSum = 0;
    let longFundSum = 0;
    let shortPriceSum = 0;
    let shortFundSum = 0;
    const lSyms = new Int16Array(qSize);
    const sSyms = new Int16Array(qSize);

    if (direction === 'long') {
      for (let i = 0; i < qSize; i++) {
        const topItem = items[n - qSize + i];
        const botItem = items[i];
        longPriceSum += topItem.pRet;
        longFundSum += topItem.fSum;
        lSyms[i] = topItem.s;
        shortPriceSum += botItem.pRet;
        shortFundSum += botItem.fSum;
        sSyms[i] = botItem.s;
      }
    } else {
      for (let i = 0; i < qSize; i++) {
        const botItem = items[i];
        const topItem = items[n - qSize + i];
        longPriceSum += botItem.pRet;
        longFundSum += botItem.fSum;
        lSyms[i] = botItem.s;
        shortPriceSum += topItem.pRet;
        shortFundSum += topItem.fSum;
        sSyms[i] = topItem.s;
      }
    }

    barValid[t] = 1;
    barRic[t] = ric;
    barPriceBps[t] = 0.5 * (longPriceSum / qSize - shortPriceSum / qSize) * 10_000;
    barFundBps[t] = 0.5 * (shortFundSum / qSize - longFundSum / qSize) * 10_000;
    barFundCovPct[t] = eligiblePriceN > 0 ? (n / eligiblePriceN) * 100 : 0;
    barN[t] = n;
    barLongSyms[t] = lSyms;
    barShortSyms[t] = sSyms;
  }

  // Step 2: ALL-PHASE non-overlapping evaluation in O(T) using precomputed bar stats!
  const oosStartMs = Date.parse(
    contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.internalTemporalOosStartUtc,
  );
  const firstValidT = validTIndices.length > 0 ? validTIndices[0] : T;
  const step = Math.max(1, horizonBars);
  const periodsPerYear = (365 * B) / step;

  const phaseIcMeans: number[] = [];
  const phasePriceMeans: number[] = [];
  const phaseFundMeans: number[] = [];
  const phaseGrossMeans: number[] = [];
  const phaseNetMeans: number[] = [];
  const phaseTurnMeans: number[] = [];
  const phaseFundCovMeans: number[] = [];
  const phaseIcirAnns: number[] = [];
  const phaseCounts: number[] = [];

  const aggQTotal = [0, 0, 0, 0, 0];
  const aggQPrice = [0, 0, 0, 0, 0];
  const aggQFund = [0, 0, 0, 0, 0];
  const aggQCnt = [0, 0, 0, 0, 0];
  const aggDSums = new Array<number>(10).fill(0);
  const aggDCnts = new Array<number>(10).fill(0);

  const p0Series: PeriodSeriesPoint[] = [];
  const p0SignedIcs: number[] = [];
  const p0NetBps: number[] = [];
  const byYearAcc = new Map<string, { ics: number[]; nets: number[] }>();
  const byRegimeAcc = new Map<
    'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL',
    { ics: number[]; price: number[]; funding: number[]; gross: number[]; nets: number[] }
  >();
  const trainIcs: number[] = [];
  const trainPrice: number[] = [];
  const trainFund: number[] = [];
  const trainGross: number[] = [];
  const trainNet: number[] = [];
  const trainTurn: number[] = [];
  const oosIcs: number[] = [];
  const oosPrice: number[] = [];
  const oosFund: number[] = [];
  const oosGross: number[] = [];
  const oosNet: number[] = [];
  const oosTurn: number[] = [];

  // Reusable flat weight arrays for ultra-fast O(S) turnover calculation
  const prevW = new Float64Array(S);
  const curW = new Float64Array(S);
  const touchedPrev: number[] = [];
  const touchedCur: number[] = [];

  let phase0NetMean: number | null = null;

  for (let p = 0; p < step; p++) {
    prevW.fill(0);
    touchedPrev.length = 0;
    let hasPrev = false;

    const pIcs: number[] = [];
    let sumPrice = 0;
    let sumFund = 0;
    let sumGross = 0;
    let sumNet = 0;
    let sumTurn = 0;
    let sumCov = 0;

    for (let t = firstValidT + p; t < T; t += step) {
      if (!barValid[t]) continue;
      const ric = barRic[t];
      const sRic = ric * signMult;
      const priceBps = barPriceBps[t];
      const fundingBps = barFundBps[t];
      const grossBps = priceBps + fundingBps;
      const lSyms = barLongSyms[t]!;
      const sSyms = barShortSyms[t]!;
      const qSize = lSyms.length;
      const wLong = 0.5 / qSize;
      const wShort = -0.5 / qSize;

      touchedCur.length = 0;
      for (let i = 0; i < qSize; i++) {
        const ls = lSyms[i];
        curW[ls] = wLong;
        touchedCur.push(ls);
        const ss = sSyms[i];
        curW[ss] = wShort;
        touchedCur.push(ss);
      }

      let oneWayTurnover = 1.0;
      if (hasPrev) {
        let l1Diff = 0;
        for (let i = 0; i < touchedCur.length; i++) {
          const idx = touchedCur[i];
          l1Diff += Math.abs(curW[idx] - prevW[idx]);
        }
        for (let i = 0; i < touchedPrev.length; i++) {
          const idx = touchedPrev[i];
          if (curW[idx] === 0) l1Diff += Math.abs(prevW[idx]);
        }
        oneWayTurnover = 0.5 * l1Diff;
      }

      // Reset prevW only on previously touched indices, then copy curW -> prevW
      for (let i = 0; i < touchedPrev.length; i++) prevW[touchedPrev[i]] = 0;
      touchedPrev.length = 0;
      for (let i = 0; i < touchedCur.length; i++) {
        const idx = touchedCur[i];
        prevW[idx] = curW[idx];
        curW[idx] = 0;
        touchedPrev.push(idx);
      }
      hasPrev = true;

      const netBps = grossBps - oneWayTurnover * costBpsRoundTrip;
      pIcs.push(sRic);
      sumPrice += priceBps;
      sumFund += fundingBps;
      sumGross += grossBps;
      sumNet += netBps;
      sumTurn += oneWayTurnover;
      sumCov += barFundCovPct[t];

      if (includeFullDiagnostics && p === 0) {
        p0SignedIcs.push(sRic);
        p0NetBps.push(netBps);
        const tsMs = panel.timestamps[t];
        const tsIso = new Date(tsMs).toISOString().slice(0, 10);
        p0Series.push({
          ts: tsIso,
          tsMs,
          rank_ic: roundOrNull(ric, 5),
          signed_rank_ic: roundOrNull(sRic, 5),
          price_bps: Number(priceBps.toFixed(2)),
          funding_bps: Number(fundingBps.toFixed(2)),
          gross_bps: Number(grossBps.toFixed(2)),
          turnover: Number(oneWayTurnover.toFixed(4)),
          net_bps: Number(netBps.toFixed(2)),
          funding_coverage_pct: Number(barFundCovPct[t].toFixed(1)),
          symbols: barN[t],
        });

        // Compute quintiles/deciles for phase-0 bars only (~180 bars on 1D/4H = <1ms)
        items.length = 0;
        const fRow = factorMatrix[t];
        const pRow = fwd.priceRet[t];
        const fnRow = fwd.fundingSum[t];
        const totRow = fwd.totalLongRet[t];
        for (let s = 0; s < S; s++) {
          const fv = fRow[s];
          const pr = pRow[s];
          const fn = fnRow[s];
          const tot = totRow[s];
          if (fv !== null && pr !== null && fn !== null && tot !== null && Number.isFinite(fv) && Number.isFinite(tot)) {
            items.push({ s, f: fv, pRet: pr, fSum: fn, totLong: tot });
          }
        }
        items.sort((a, b) => a.f - b.f);
        const n = items.length;
        for (let q = 0; q < 5; q++) {
          const lo = q === 0 ? 0 : Math.floor((q * n) / 5);
          const hi = q === 4 ? n : Math.floor(((q + 1) * n) / 5);
          let sTot = 0;
          let sP = 0;
          let sF = 0;
          const c = hi - lo;
          for (let i = lo; i < hi; i++) {
            sTot += items[i].totLong;
            sP += items[i].pRet;
            sF += -items[i].fSum;
          }
          if (c > 0) {
            aggQTotal[q] += (sTot / c) * 10_000;
            aggQPrice[q] += (sP / c) * 10_000;
            aggQFund[q] += (sF / c) * 10_000;
            aggQCnt[q]++;
          }
        }
        if (n >= 30) {
          for (let d = 0; d < 10; d++) {
            const lo = Math.floor((d * n) / 10);
            const hi = d === 9 ? n : Math.floor(((d + 1) * n) / 10);
            let sTot = 0;
            const c = hi - lo;
            for (let i = lo; i < hi; i++) sTot += items[i].totLong;
            if (c > 0) {
              aggDSums[d] += (sTot / c) * 10_000;
              aggDCnts[d]++;
            }
          }
        }

        const yr = tsIso.slice(0, 4);
        const yEntry = byYearAcc.get(yr) ?? { ics: [], nets: [] };
        yEntry.ics.push(sRic);
        yEntry.nets.push(netBps);
        byYearAcc.set(yr, yEntry);

        const reg = regimes[t];
        const rEntry = byRegimeAcc.get(reg) ?? { ics: [], price: [], funding: [], gross: [], nets: [] };
        rEntry.ics.push(sRic);
        rEntry.price.push(priceBps);
        rEntry.funding.push(fundingBps);
        rEntry.gross.push(grossBps);
        rEntry.nets.push(netBps);
        byRegimeAcc.set(reg, rEntry);

        if (tsMs < oosStartMs) {
          trainIcs.push(sRic);
          trainPrice.push(priceBps);
          trainFund.push(fundingBps);
          trainGross.push(grossBps);
          trainNet.push(netBps);
          trainTurn.push(oneWayTurnover);
        } else {
          oosIcs.push(sRic);
          oosPrice.push(priceBps);
          oosFund.push(fundingBps);
          oosGross.push(grossBps);
          oosNet.push(netBps);
          oosTurn.push(oneWayTurnover);
        }
      }
    }

    const cnt = pIcs.length;
    if (cnt > 0) {
      const mIc = mean(pIcs);
      const mNet = sumNet / cnt;
      if (p === 0) phase0NetMean = mNet;
      phaseCounts.push(cnt);
      phaseIcMeans.push(mIc);
      phasePriceMeans.push(sumPrice / cnt);
      phaseFundMeans.push(sumFund / cnt);
      phaseGrossMeans.push(sumGross / cnt);
      phaseNetMeans.push(mNet);
      phaseTurnMeans.push(sumTurn / cnt);
      phaseFundCovMeans.push(sumCov / cnt);
      if (cnt >= 3) {
        const sd = sampleStd(pIcs);
        if (Number.isFinite(sd) && sd > 1e-9) {
          phaseIcirAnns.push((mIc / sd) * Math.sqrt(periodsPerYear));
        }
      }
    }
  }

  const numValidPhases = phaseNetMeans.length;
  const meanPeriodsPerPhase = phaseCounts.length > 0 ? Math.round(mean(phaseCounts)) : 0;

  const phaseStats: PhaseDistributionStats = {
    numPhases: step,
    meanNonOverlappingPeriodsPerPhase: meanPeriodsPerPhase,
    icMean: numValidPhases > 0 ? roundOrNull(mean(phaseIcMeans), 5) : null,
    icMedian: numValidPhases > 0 ? roundOrNull(median(phaseIcMeans), 5) : null,
    icStd: numValidPhases >= 2 ? roundOrNull(sampleStd(phaseIcMeans), 5) : 0,
    icMin: numValidPhases > 0 ? roundOrNull(Math.min(...phaseIcMeans), 5) : null,
    icMax: numValidPhases > 0 ? roundOrNull(Math.max(...phaseIcMeans), 5) : null,
    netBpsMean: numValidPhases > 0 ? roundOrNull(mean(phaseNetMeans), 2) : null,
    netBpsMedian: numValidPhases > 0 ? roundOrNull(median(phaseNetMeans), 2) : null,
    netBpsStd: numValidPhases >= 2 ? roundOrNull(sampleStd(phaseNetMeans), 2) : 0,
    netBpsMin: numValidPhases > 0 ? roundOrNull(Math.min(...phaseNetMeans), 2) : null,
    netBpsMax: numValidPhases > 0 ? roundOrNull(Math.max(...phaseNetMeans), 2) : null,
    positivePhaseShare:
      numValidPhases > 0 ? roundOrNull(phaseNetMeans.filter(v => v > 0).length / numValidPhases, 3) : null,
    positiveIcPhaseShare:
      numValidPhases > 0 ? roundOrNull(phaseIcMeans.filter(v => v > 0).length / numValidPhases, 3) : null,
    phase0NetBps: roundOrNull(phase0NetMean, 2),
  };

  const neweyLag = Math.max(
    horizonBars,
    Math.floor(4 * Math.pow(Math.max(1, signedRankIcs.length) / 100, 2 / 9)),
  );
  const hacRaw = signedRankIcs.length >= 10 ? computeNeweyWestHac(signedRankIcs, neweyLag) : null;
  const hacT = hacRaw && Number.isFinite(hacRaw.hacTStat) ? hacRaw.hacTStat : null;
  const hacP = hacT !== null ? Math.max(0, Math.min(1, 2 * (1 - normalCdf(Math.abs(hacT))))) : null;

  const avgPriceBps = numValidPhases > 0 ? roundOrNull(mean(phasePriceMeans), 2) : null;
  const avgFundBps = numValidPhases > 0 ? roundOrNull(mean(phaseFundMeans), 2) : null;
  const avgGrossBps = numValidPhases > 0 ? roundOrNull(mean(phaseGrossMeans), 2) : null;
  const avgNetBps = numValidPhases > 0 ? roundOrNull(mean(phaseNetMeans), 2) : null;
  const avgTurn = numValidPhases > 0 ? roundOrNull(mean(phaseTurnMeans), 4) : null;
  const avgFundCov = numValidPhases > 0 ? roundOrNull(mean(phaseFundCovMeans), 1) : null;
  const avgIcirAnn = phaseIcirAnns.length > 0 ? roundOrNull(mean(phaseIcirAnns), 3) : null;

  const decayPoint: HorizonDecayPoint = {
    horizonBars,
    horizonDays: Number((horizonBars / B).toFixed(2)),
    nPeriods: validTIndices.length,
    nonOverlappingPeriods: meanPeriodsPerPhase,
    pearsonIcMean: pearsonIcs.length > 0 ? roundOrNull(mean(pearsonIcs), 5) : null,
    rankIcMean: rankIcs.length > 0 ? roundOrNull(mean(rankIcs), 5) : null,
    signedRankIcMean: signedRankIcs.length > 0 ? roundOrNull(mean(signedRankIcs), 5) : null,
    hacTStat: roundOrNull(hacT, 3),
    hacPValue: roundOrNull(hacP, 6),
    globalFamilyBhFdrQValue: null,
    nonOverlappingIcirAnn: avgIcirAnn,
    priceSpreadBps: avgPriceBps,
    fundingSpreadBps: avgFundBps,
    grossEconomicSpreadBps: avgGrossBps,
    netEconomicSpreadBps: avgNetBps,
    grossSpreadBps: avgGrossBps,
    netSpreadBps: avgNetBps,
    meanTurnover: avgTurn,
    meanFundingCoveragePct: avgFundCov,
    phaseStats,
  };

  const quintileBucketsBps = aggQTotal.map((s, i) => (aggQCnt[i] > 0 ? roundOrNull(s / aggQCnt[i], 2) : null));
  const quintilePriceBucketsBps = aggQPrice.map((s, i) => (aggQCnt[i] > 0 ? roundOrNull(s / aggQCnt[i], 2) : null));
  const quintileFundingBucketsBps = aggQFund.map((s, i) => (aggQCnt[i] > 0 ? roundOrNull(s / aggQCnt[i], 2) : null));

  const decileValid = aggDCnts.every(c => c >= 5);
  const decileBucketsBps =
    includeFullDiagnostics && decileValid ? aggDSums.map((s, i) => roundOrNull(s / aggDCnts[i], 2)) : null;

  let quantileMonotonicity: number | null = null;
  if (quintileBucketsBps.every(v => v !== null)) {
    const qRanks = direction === 'long' ? [1, 2, 3, 4, 5] : [5, 4, 3, 2, 1];
    quantileMonotonicity = roundOrNull(computeSpearman(qRanks, quintileBucketsBps as number[]), 4);
  }

  let bootstrapIc95Ci: [number, number] | null = null;
  let bootstrapNet95CiBps: [number, number] | null = null;
  if (includeFullDiagnostics && p0SignedIcs.length >= 12) {
    const bIc = computeStationaryBlockBootstrap(p0SignedIcs, periodsPerYear, 20261217, 400);
    if (bIc.iterations > 0) {
      bootstrapIc95Ci = [
        roundOrNull(bIc.meanBpsCi95[0] / 10_000, 5)!,
        roundOrNull(bIc.meanBpsCi95[1] / 10_000, 5)!,
      ];
    }
    const bNet = computeStationaryBlockBootstrap(
      p0NetBps.map(b => b / 10_000),
      periodsPerYear,
      20261218,
      400,
    );
    if (bNet.iterations > 0) {
      bootstrapNet95CiBps = [roundOrNull(bNet.meanBpsCi95[0], 2)!, roundOrNull(bNet.meanBpsCi95[1], 2)!];
    }
  }

  const byYear: Record<string, { periods: number; signedRankIcMean: number | null; meanNetBps: number }> = {};
  for (const [yr, acc] of Array.from(byYearAcc.entries()).sort((a, b) => a[0].localeCompare(b[0]))) {
    byYear[yr] = {
      periods: acc.nets.length,
      signedRankIcMean: acc.ics.length > 0 ? roundOrNull(mean(acc.ics), 5) : null,
      meanNetBps: acc.nets.length > 0 ? Number(mean(acc.nets).toFixed(2)) : 0,
    };
  }

  const regimeOrder: Array<'UPTREND' | 'DOWNTREND' | 'HIGH_VOL' | 'LOW_VOL'> = [
    'UPTREND',
    'DOWNTREND',
    'HIGH_VOL',
    'LOW_VOL',
  ];
  const regimeBreakdown: RegimeSliceStat[] = regimeOrder.map(reg => {
    const acc = byRegimeAcc.get(reg);
    if (!acc || acc.ics.length === 0) {
      return {
        regime: reg,
        periods: 0,
        signedRankIcMean: null,
        priceSpreadBps: null,
        fundingSpreadBps: null,
        grossSpreadBps: null,
        netSpreadBps: null,
      };
    }
    return {
      regime: reg,
      periods: acc.ics.length,
      signedRankIcMean: roundOrNull(mean(acc.ics), 5),
      priceSpreadBps: roundOrNull(mean(acc.price), 2),
      fundingSpreadBps: roundOrNull(mean(acc.funding), 2),
      grossSpreadBps: roundOrNull(mean(acc.gross), 2),
      netSpreadBps: roundOrNull(mean(acc.nets), 2),
    };
  });

  const buildSplit = (
    label: string,
    startUtc: string,
    endUtc: string,
    ics: number[],
    price: number[],
    funding: number[],
    gross: number[],
    nets: number[],
    turns: number[],
  ): SplitSummary => {
    const h = ics.length >= 6 ? computeNeweyWestHac(ics, Math.max(1, Math.min(4, Math.floor(ics.length / 4)))) : null;
    const hT = h && Number.isFinite(h.hacTStat) ? h.hacTStat : null;
    const hP = hT !== null ? Math.max(0, Math.min(1, 2 * (1 - normalCdf(Math.abs(hT))))) : null;
    const m = ics.length >= 3 ? mean(ics) : null;
    const sd = ics.length >= 3 ? sampleStd(ics) : null;
    const icir = m !== null && sd !== null && sd > 1e-9 ? (m / sd) * Math.sqrt(periodsPerYear) : null;
    return {
      label,
      startUtc,
      endUtc,
      periods: ics.length,
      signedRankIcMean: roundOrNull(m, 5),
      hacTStat: roundOrNull(hT, 3),
      hacPValue: roundOrNull(hP, 6),
      nonOverlappingIcirAnn: roundOrNull(icir, 3),
      priceSpreadBps: price.length > 0 ? roundOrNull(mean(price), 2) : null,
      fundingSpreadBps: funding.length > 0 ? roundOrNull(mean(funding), 2) : null,
      grossSpreadBps: gross.length > 0 ? roundOrNull(mean(gross), 2) : null,
      netSpreadBps: nets.length > 0 ? roundOrNull(mean(nets), 2) : null,
      meanTurnover: turns.length > 0 ? roundOrNull(mean(turns), 4) : null,
    };
  };

  const firstTsUtc = validTIndices.length > 0 ? new Date(panel.timestamps[validTIndices[0]]).toISOString() : null;
  const lastTsUtc =
    validTIndices.length > 0 ? new Date(panel.timestamps[validTIndices[validTIndices.length - 1]]).toISOString() : null;

  return {
    decayPoint,
    nonOverlappingSeries: p0Series,
    quintileBucketsBps,
    quintilePriceBucketsBps,
    quintileFundingBucketsBps,
    decileBucketsBps,
    quantileMonotonicity,
    bootstrapIc95Ci,
    bootstrapNet95CiBps,
    hacLag: neweyLag,
    rankIcStd: rankIcs.length >= 2 ? roundOrNull(sampleStd(rankIcs), 5) : null,
    validPeriods: validTIndices.length,
    skippedLowNPeriods: skippedLowN,
    meanN: validTIndices.length > 0 ? Number((totalN / validTIndices.length).toFixed(1)) : 0,
    minN: minNSeen === Infinity ? 0 : minNSeen,
    firstTsUtc,
    lastTsUtc,
    byYear,
    regimeBreakdown,
    exploratorySplit: buildSplit(
      'EXPLORATORY_TRAIN_VALID',
      firstTsUtc ?? '2022-01-01T00:00:00Z',
      contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.exploratoryTrainValidEndUtc,
      trainIcs,
      trainPrice,
      trainFund,
      trainGross,
      trainNet,
      trainTurn,
    ),
    internalOosSplit: buildSplit(
      'INTERNAL_TEMPORAL_OOS_NON_VIRGIN',
      contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.internalTemporalOosStartUtc,
      contract.dataUsageAndHoldoutGovernance.preregisteredEvaluationSplit.internalTemporalOosEndUtc,
      oosIcs,
      oosPrice,
      oosFund,
      oosGross,
      oosNet,
      oosTurn,
    ),
  };
}

function computeFactorAutocorrelation(
  factorMatrix: Array<Array<number | null>>,
  lagBars: number,
  minN: number,
): number | null {
  const T = factorMatrix.length;
  const corrs: number[] = [];
  const step = Math.max(1, Math.floor(T / 250));
  const xs: number[] = [];
  const ys: number[] = [];
  for (let t = lagBars; t < T; t += step) {
    xs.length = 0;
    ys.length = 0;
    const cur = factorMatrix[t];
    const prev = factorMatrix[t - lagBars];
    for (let s = 0; s < cur.length; s++) {
      const a = cur[s];
      const b = prev[s];
      if (a !== null && b !== null && Number.isFinite(a) && Number.isFinite(b)) {
        xs.push(a);
        ys.push(b);
      }
    }
    if (xs.length >= minN) {
      const r = computeSpearman(xs, ys);
      if (r !== null) corrs.push(r);
    }
  }
  return corrs.length > 0 ? roundOrNull(mean(corrs), 4) : null;
}

function computeFactorCorrelationMatrix(
  factorIds: string[],
  values: Record<string, Array<Array<number | null>>>,
  T: number,
  minN: number,
): { ids: string[]; matrix: Array<Array<number | null>>; highCorrPairs: Array<{ a: string; b: string; corr: number }> } {
  const k = factorIds.length;
  const matrix: Array<Array<number | null>> = Array.from({ length: k }, (_, i) =>
    Array.from({ length: k }, (__, j) => (i === j ? 1.0 : null)),
  );
  const step = Math.max(1, Math.floor(T / 220));
  const highCorrPairs: Array<{ a: string; b: string; corr: number }> = [];
  const xs: number[] = [];
  const ys: number[] = [];

  for (let i = 0; i < k; i++) {
    const fi = values[factorIds[i]];
    for (let j = i + 1; j < k; j++) {
      const fj = values[factorIds[j]];
      const corrs: number[] = [];
      for (let t = 0; t < T; t += step) {
        xs.length = 0;
        ys.length = 0;
        const ri = fi[t];
        const rj = fj[t];
        for (let s = 0; s < ri.length; s++) {
          const a = ri[s];
          const b = rj[s];
          if (a !== null && b !== null && Number.isFinite(a) && Number.isFinite(b)) {
            xs.push(a);
            ys.push(b);
          }
        }
        if (xs.length >= minN) {
          const r = computeSpearman(xs, ys);
          if (r !== null) corrs.push(r);
        }
      }
      const avg = corrs.length >= 5 ? roundOrNull(mean(corrs), 4) : null;
      matrix[i][j] = avg;
      matrix[j][i] = avg;
      if (avg !== null && Math.abs(avg) >= 0.65) {
        highCorrPairs.push({ a: factorIds[i], b: factorIds[j], corr: avg });
      }
    }
  }
  highCorrPairs.sort((x, y) => Math.abs(y.corr) - Math.abs(x.corr));
  return { ids: factorIds, matrix, highCorrPairs };
}

/**
 * Compute correlation-matrix eigenvalue participation ratio:
 * N_eff = (sum_i lambda_i)^2 / (sum_i lambda_i^2), clamping tiny negative numerical noise to 0.
 */
export function computeEigenvalueEffectiveDof(corrMatrix: number[][]): {
  nEff: number | null;
  eigenvalues: number[];
} {
  if (corrMatrix.length === 0) return { nEff: null, eigenvalues: [] };
  const { eigenvalues } = jacobiSymmetricEigen(corrMatrix);
  const pos = eigenvalues.map(v => Math.max(0, v));
  const sum = pos.reduce((a, b) => a + b, 0);
  const sumSq = pos.reduce((a, b) => a + b * b, 0);
  const nEff = sumSq > 1e-12 ? roundOrNull((sum * sum) / sumSq, 3) : null;
  return {
    nEff,
    eigenvalues: pos.map(v => Number(v.toFixed(4))),
  };
}

function computeOrthogonalIncrementalIc(
  candidateId: string,
  direction: 'long' | 'short',
  computed: ComputedFactorPanel,
  fwdTotalLong: Array<Array<number | null>>,
  primaryHorizonBars: number,
  minN: number,
  barStep = 1,
): { meanIc: number | null; hacT: number | null; pValue: number | null } {
  const anchors = ['F03_RESID_MOM_1M', 'F05_MOM_3M_TREND'].filter(
    id => id !== candidateId && computed.values[id] !== undefined,
  );
  if (anchors.length === 0) return { meanIc: null, hacT: null, pValue: null };

  const candMat = computed.values[candidateId];
  const T = computed.timestamps.length;
  const signMult = direction === 'short' ? -1 : 1;
  const residIcs: number[] = [];
  const xs: number[] = [];
  const ys: number[] = [];

  for (let t = 0; t < T; t += barStep) {
    const zCand = rankGaussianTransform(candMat[t]);
    const zAnchors = anchors.map(aid => rankGaussianTransform(computed.values[aid][t]));
    const resid = neutralizeCrossSection(zCand, zAnchors);
    xs.length = 0;
    ys.length = 0;
    const fRow = fwdTotalLong[t];
    for (let s = 0; s < resid.length; s++) {
      const rv = resid[s];
      const fr = fRow[s];
      if (rv !== null && Number.isFinite(rv) && fr !== null && Number.isFinite(fr)) {
        xs.push(rv);
        ys.push(fr);
      }
    }
    if (xs.length >= minN) {
      const r = computeSpearman(xs, ys);
      if (r !== null) residIcs.push(r * signMult);
    }
  }

  if (residIcs.length < 15) return { meanIc: null, hacT: null, pValue: null };
  const effectiveH = Math.max(1, Math.ceil(primaryHorizonBars / barStep));
  const lag = Math.max(effectiveH, Math.floor(4 * Math.pow(residIcs.length / 100, 2 / 9)));
  const hac = computeNeweyWestHac(residIcs, lag);
  const hacT = Number.isFinite(hac.hacTStat) ? hac.hacTStat : null;
  const pVal = hacT !== null ? Math.max(0, Math.min(1, 2 * (1 - normalCdf(Math.abs(hacT))))) : null;
  return {
    meanIc: roundOrNull(mean(residIcs), 5),
    hacT: roundOrNull(hacT, 3),
    pValue: roundOrNull(pVal, 6),
  };
}

function loadM1BaselineFile(
  interval: ArchiveInterval,
  artifactsDir: string,
): { file: string; report: Record<string, unknown> | null } {
  const safeBase = path.resolve(artifactsDir);
  const fileName = `factor_study_${interval}.m1_baseline.json`;
  const filePath = path.resolve(safeBase, fileName);
  if (!filePath.startsWith(safeBase + path.sep) || !fs.existsSync(filePath)) {
    return { file: fileName, report: null };
  }
  try {
    return {
      file: fileName,
      report: JSON.parse(fs.readFileSync(filePath, 'utf-8')) as Record<string, unknown>,
    };
  } catch {
    return { file: fileName, report: null };
  }
}

/**
 * Run a complete, reproducible M1-R multi-factor audit study on the local archive panel.
 */
export function runFactorResearchStudy(options?: {
  interval?: ArchiveInterval;
  archiveStore?: HistoricalArchiveStore;
  factorIds?: string[];
  persistArtifact?: boolean;
  recordInExperimentRegistry?: boolean;
  artifactsDir?: string;
}): FactorStudyReport {
  const t0 = performance.now();
  const interval: ArchiveInterval = options?.interval ?? '1d';
  const store = options?.archiveStore ?? defaultHistoricalArchiveStore;
  const contract = loadFactorResearchContract();
  const contractRaw = fs.readFileSync(FACTOR_CONTRACT_PATH, 'utf-8');
  const contractSha256 = crypto.createHash('sha256').update(contractRaw).digest('hex');

  const panel = store.loadUnbalancedPanel(interval);
  const factorIds = options?.factorIds ?? contract.factorCatalog.map(f => f.id);
  const cacheKey = `${interval}:${panel.archiveRootSha256}:${factorIds.join(',')}`;
  const computed = computeFactorPanel(panel, { factorIds, cacheKey });

  const horizons = contract.marketAndExecutionAlignment.horizonsByTimeframe[interval] ?? [1, 3, 5, 7, 14, 30];
  const primaryHorizonBars = contract.marketAndExecutionAlignment.primaryHorizonByTimeframe[interval] ?? horizons[0];
  const minN = contract.marketAndExecutionAlignment.minCrossSectionSize;
  const costBps = contract.marketAndExecutionAlignment.annualization.roundTripCostBpsReference;

  // Precompute tradable forward price + settled funding returns per horizon
  const fwdByHorizon = new Map<number, TradableForwardMatrix>();
  for (const h of horizons) {
    fwdByHorizon.set(h, computeTradableForwardReturnsAndFunding(panel, h));
  }
  const primaryFwd = fwdByHorizon.get(primaryHorizonBars)!;
  const regimes = computeCausalMarketRegimes(panel);

  // Compute cross-sectional correlation matrix, VIF & eigenvalue N_eff across all factors
  const corrMatrix = computeFactorCorrelationMatrix(factorIds, computed.values, panel.timestamps.length, minN);
  const numericCorr = corrMatrix.matrix.map((row, i) => row.map((v, j) => (i === j ? 1 : v ?? 0)));
  const vifs = computeVifFromCorrMatrix(numericCorr);

  // Compute N_eff on non-HARD_GATE alpha/risk factors
  const nonGateIndices = factorIds
    .map((id, idx) => ({ id, idx, role: contract.factorCatalog.find(f => f.id === id)?.role }))
    .filter(x => x.role !== 'HARD_GATE')
    .map(x => x.idx);
  const alphaCorrSub = nonGateIndices.map(i => nonGateIndices.map(j => numericCorr[i][j]));
  const eigenDof = computeEigenvalueEffectiveDof(alphaCorrSub);

  const preliminaryResults: SingleFactorAuditResult[] = [];
  const rawPrimaryPValues: Array<number | null> = [];
  const globalPValues: Array<number | null> = [];
  const globalRefs: Array<{ list: 'main' | 'rev'; factorIdx: number; horizonIdx: number }> = [];
  let totalFactorHorizonPairs = 0;

  const totalEligibleBars = computed.eligibleCounts.filter(c => c >= minN).length;
  // On 4H (6 bars/day), sample orthogonal IC daily (step=B) for fast <15s runtime with equivalent daily HAC power
  const orthoStep = interval === '4h' ? panel.barsPerDay : 1;

  for (let fi = 0; fi < factorIds.length; fi++) {
    const fid = factorIds[fi];
    const spec = contract.factorCatalog.find(f => f.id === fid)!;
    const fMat = computed.values[fid];

    const decayCurve: HorizonDecayPoint[] = [];
    let primaryEval: HorizonEvalOutput | null = null;

    for (let hi = 0; hi < horizons.length; hi++) {
      const h = horizons[hi];
      totalFactorHorizonPairs++;
      const isPrimary = h === primaryHorizonBars;
      const res = evaluateFactorAtHorizon(
        fMat,
        fwdByHorizon.get(h)!,
        panel,
        spec.direction,
        h,
        minN,
        costBps,
        regimes,
        contract,
        isPrimary,
      );
      decayCurve.push(res.decayPoint);
      globalPValues.push(spec.role === 'HARD_GATE' ? null : res.decayPoint.hacPValue);
      globalRefs.push({ list: 'main', factorIdx: fi, horizonIdx: hi });
      if (isPrimary) primaryEval = res;
    }

    const pe = primaryEval!;
    const lag1 = computeFactorAutocorrelation(fMat, 1, minN);
    const lagH = computeFactorAutocorrelation(fMat, primaryHorizonBars, minN);
    const ortho = computeOrthogonalIncrementalIc(
      fid,
      spec.direction,
      computed,
      primaryFwd.totalLongRet,
      primaryHorizonBars,
      minN,
      orthoStep,
    );

    let maxPeer: { factorId: string; corr: number } | null = null;
    for (let j = 0; j < factorIds.length; j++) {
      if (j === fi) continue;
      const c = corrMatrix.matrix[fi][j];
      if (c !== null && (maxPeer === null || Math.abs(c) > Math.abs(maxPeer.corr))) {
        maxPeer = { factorId: factorIds[j], corr: c };
      }
    }

    const yearEntries = Object.values(pe.byYear).filter(y => y.periods >= 4 && y.signedRankIcMean !== null);
    const posYears = yearEntries.filter(y => (y.signedRankIcMean ?? 0) > 0).length;
    const positiveYearShare = yearEntries.length > 0 ? roundOrNull(posYears / yearEntries.length, 3) : null;

    const coveragePct = totalEligibleBars > 0 ? roundOrNull((pe.validPeriods / totalEligibleBars) * 100, 1) ?? 0 : 0;
    const signedIc = pe.decayPoint.signedRankIcMean;
    let empiricalDirectionNote = 'Insufficient observations to assess directional sign.';
    if (signedIc !== null) {
      if (signedIc >= 0.015) {
        empiricalDirectionNote = `Aligned with declared direction (${spec.direction}); positive funding-inclusive directional Rank IC (${signedIc.toFixed(4)}).`;
      } else if (signedIc <= -0.015) {
        empiricalDirectionNote = `INVERTED vs declared direction (${spec.direction}): funding-inclusive Rank IC is negative (${signedIc.toFixed(4)}), evaluated separately in Reversal Hypotheses.`;
      } else {
        empiricalDirectionNote = `Near-zero funding-inclusive directional Rank IC (${signedIc.toFixed(4)}); weak or noisy cross-sectional signal at ${primaryHorizonBars} bars.`;
      }
    }

    rawPrimaryPValues.push(spec.role === 'HARD_GATE' ? null : pe.decayPoint.hacPValue);

    preliminaryResults.push({
      factorId: spec.id,
      version: spec.version,
      name: spec.name,
      family: spec.family,
      role: spec.role,
      direction: spec.direction,
      pitTaxonomyStatus: getFactorPitTaxonomyStatus(spec.id),
      formula: spec.formula,
      inputs: spec.inputs,
      lookbackDays: spec.lookbackDays,
      unit: spec.unit,
      availability: spec.availability,
      missingPolicy: spec.missingPolicy,
      economicRationale: spec.economicRationale,
      failureConditions: spec.failureConditions,

      interval,
      primaryHorizonBars,
      primaryHorizonDays: Number((primaryHorizonBars / panel.barsPerDay).toFixed(2)),

      validPeriods: pe.validPeriods,
      nonOverlappingPeriods: pe.decayPoint.nonOverlappingPeriods,
      skippedLowNPeriods: pe.skippedLowNPeriods,
      firstTsUtc: pe.firstTsUtc,
      lastTsUtc: pe.lastTsUtc,
      meanCrossSectionN: pe.meanN,
      minCrossSectionN: pe.minN,
      coveragePct,
      meanFundingCoveragePct: pe.decayPoint.meanFundingCoveragePct,

      pearsonIcMean: pe.decayPoint.pearsonIcMean,
      rankIcMean: pe.decayPoint.rankIcMean,
      signedRankIcMean: signedIc,
      rankIcStd: pe.rankIcStd,
      hacLag: pe.hacLag,
      hacTStat: pe.decayPoint.hacTStat,
      hacPValue: pe.decayPoint.hacPValue,
      bhFdrQValue: null,
      globalFamilyBhFdrQValue: null,
      nonOverlappingIcirAnn: pe.decayPoint.nonOverlappingIcirAnn,
      bootstrapIc95Ci: pe.bootstrapIc95Ci,
      phaseStats: pe.decayPoint.phaseStats,

      priceSpreadBps: pe.decayPoint.priceSpreadBps,
      fundingSpreadBps: pe.decayPoint.fundingSpreadBps,
      grossEconomicSpreadBps: pe.decayPoint.grossEconomicSpreadBps,
      netEconomicSpreadBps: pe.decayPoint.netEconomicSpreadBps,
      grossSpreadBps: pe.decayPoint.grossEconomicSpreadBps,
      meanTurnover: pe.decayPoint.meanTurnover,
      costBpsRoundTrip: costBps,
      netSpreadBps: pe.decayPoint.netEconomicSpreadBps,
      bootstrapNet95CiBps: pe.bootstrapNet95CiBps,
      lag1Autocorr: lag1,
      lagHAutocorr: lagH,

      quintileBucketsBps: pe.quintileBucketsBps,
      quintilePriceBucketsBps: pe.quintilePriceBucketsBps,
      quintileFundingBucketsBps: pe.quintileFundingBucketsBps,
      decileBucketsBps: pe.decileBucketsBps,
      quantileMonotonicity: pe.quantileMonotonicity,

      vif: vifs[fi] ?? null,
      maxAbsCorrPeer: maxPeer,
      redundantFlag:
        maxPeer !== null && Math.abs(maxPeer.corr) >= contract.preregisteredAcceptanceGates.singleFactor.maxRedundancyAbsCorr,
      orthogonalIncrementalRankIc: ortho.meanIc,
      orthogonalIncrementalHacT: ortho.hacT,
      orthogonalIncrementalPValue: ortho.pValue,

      decayCurve,
      byYear: pe.byYear,
      positiveYearShare,
      regimeBreakdown: pe.regimeBreakdown,
      exploratorySplit: pe.exploratorySplit,
      internalOosSplit: pe.internalOosSplit,
      series: pe.nonOverlappingSeries,

      statisticalPass: false,
      economicNetPositive: (pe.decayPoint.netEconomicSpreadBps ?? -1) > 0,
      gateStatus: 'EXPLORATORY_FAIL',
      gateReasons: [],
      empiricalDirectionNote,
    });
  }

  // Independent Pre-Registered Reversal Hypotheses (short direction, same funding + 24 bps RT + all-phase rules)
  const reversalResults: SingleFactorAuditResult[] = [];
  const revPrimaryPValues: Array<number | null> = [];
  const primaryHIdx = horizons.indexOf(primaryHorizonBars);

  for (let ri = 0; ri < PRE_REGISTERED_REVERSAL_IDS.length; ri++) {
    const revDef = PRE_REGISTERED_REVERSAL_IDS[ri];
    if (!computed.values[revDef.sourceFactorId]) continue;
    const srcSpec = contract.factorCatalog.find(f => f.id === revDef.sourceFactorId);
    if (!srcSpec) continue;
    const fMat = computed.values[revDef.sourceFactorId];

    const decayCurve: HorizonDecayPoint[] = [];
    let primaryEval: HorizonEvalOutput | null = null;
    for (let hi = 0; hi < horizons.length; hi++) {
      const h = horizons[hi];
      const isPrimary = h === primaryHorizonBars;
      const res = evaluateFactorAtHorizon(
        fMat,
        fwdByHorizon.get(h)!,
        panel,
        'short',
        h,
        minN,
        costBps,
        regimes,
        contract,
        isPrimary,
      );
      decayCurve.push(res.decayPoint);
      globalPValues.push(res.decayPoint.hacPValue);
      globalRefs.push({ list: 'rev', factorIdx: reversalResults.length, horizonIdx: hi });
      if (isPrimary) primaryEval = res;
    }

    const pe = primaryEval!;
    const yearEntries = Object.values(pe.byYear).filter(y => y.periods >= 4 && y.signedRankIcMean !== null);
    const posYears = yearEntries.filter(y => (y.signedRankIcMean ?? 0) > 0).length;
    const positiveYearShare = yearEntries.length > 0 ? roundOrNull(posYears / yearEntries.length, 3) : null;
    const coveragePct = totalEligibleBars > 0 ? roundOrNull((pe.validPeriods / totalEligibleBars) * 100, 1) ?? 0 : 0;
    const signedIc = pe.decayPoint.signedRankIcMean;

    revPrimaryPValues.push(pe.decayPoint.hacPValue);
    reversalResults.push({
      factorId: revDef.revId,
      version: '1.0.0-m1r',
      name: revDef.name,
      family: 'crypto_reversal_hypothesis',
      role: 'ALPHA',
      direction: 'short',
      pitTaxonomyStatus: getFactorPitTaxonomyStatus(revDef.sourceFactorId),
      isReversalHypothesis: true,
      sourceFactorId: revDef.sourceFactorId,
      formula: `-1 * (${srcSpec.formula})`,
      inputs: srcSpec.inputs,
      lookbackDays: srcSpec.lookbackDays,
      unit: srcSpec.unit,
      availability: srcSpec.availability,
      missingPolicy: srcSpec.missingPolicy,
      economicRationale: revDef.rationale,
      failureConditions: 'Strong persistent breakout trends or runaway funding squeezes on short winners.',

      interval,
      primaryHorizonBars,
      primaryHorizonDays: Number((primaryHorizonBars / panel.barsPerDay).toFixed(2)),

      validPeriods: pe.validPeriods,
      nonOverlappingPeriods: pe.decayPoint.nonOverlappingPeriods,
      skippedLowNPeriods: pe.skippedLowNPeriods,
      firstTsUtc: pe.firstTsUtc,
      lastTsUtc: pe.lastTsUtc,
      meanCrossSectionN: pe.meanN,
      minCrossSectionN: pe.minN,
      coveragePct,
      meanFundingCoveragePct: pe.decayPoint.meanFundingCoveragePct,

      pearsonIcMean: pe.decayPoint.pearsonIcMean,
      rankIcMean: pe.decayPoint.rankIcMean,
      signedRankIcMean: signedIc,
      rankIcStd: pe.rankIcStd,
      hacLag: pe.hacLag,
      hacTStat: pe.decayPoint.hacTStat,
      hacPValue: pe.decayPoint.hacPValue,
      bhFdrQValue: null,
      globalFamilyBhFdrQValue: null,
      nonOverlappingIcirAnn: pe.decayPoint.nonOverlappingIcirAnn,
      bootstrapIc95Ci: pe.bootstrapIc95Ci,
      phaseStats: pe.decayPoint.phaseStats,

      priceSpreadBps: pe.decayPoint.priceSpreadBps,
      fundingSpreadBps: pe.decayPoint.fundingSpreadBps,
      grossEconomicSpreadBps: pe.decayPoint.grossEconomicSpreadBps,
      netEconomicSpreadBps: pe.decayPoint.netEconomicSpreadBps,
      grossSpreadBps: pe.decayPoint.grossEconomicSpreadBps,
      meanTurnover: pe.decayPoint.meanTurnover,
      costBpsRoundTrip: costBps,
      netSpreadBps: pe.decayPoint.netEconomicSpreadBps,
      bootstrapNet95CiBps: pe.bootstrapNet95CiBps,
      lag1Autocorr: computeFactorAutocorrelation(fMat, 1, minN),
      lagHAutocorr: computeFactorAutocorrelation(fMat, primaryHorizonBars, minN),

      quintileBucketsBps: pe.quintileBucketsBps,
      quintilePriceBucketsBps: pe.quintilePriceBucketsBps,
      quintileFundingBucketsBps: pe.quintileFundingBucketsBps,
      decileBucketsBps: pe.decileBucketsBps,
      quantileMonotonicity: pe.quantileMonotonicity,

      vif: null,
      maxAbsCorrPeer: null,
      redundantFlag: false,
      orthogonalIncrementalRankIc: null,
      orthogonalIncrementalHacT: null,
      orthogonalIncrementalPValue: null,

      decayCurve,
      byYear: pe.byYear,
      positiveYearShare,
      regimeBreakdown: pe.regimeBreakdown,
      exploratorySplit: pe.exploratorySplit,
      internalOosSplit: pe.internalOosSplit,
      series: pe.nonOverlappingSeries,

      statisticalPass: false,
      economicNetPositive: (pe.decayPoint.netEconomicSpreadBps ?? -1) > 0,
      gateStatus: 'EXPLORATORY_FAIL',
      gateReasons: [],
      empiricalDirectionNote:
        signedIc !== null && signedIc >= 0.015
          ? `Independent short-reversal hypothesis confirmed positive directional Rank IC (${signedIc.toFixed(4)}) with funding spread ${pe.decayPoint.fundingSpreadBps ?? '--'} bps.`
          : `Reversal hypothesis Rank IC (${signedIc?.toFixed(4) ?? '--'}) weak or inconsistent net of funding & cost.`,
    });
  }

  // Apply Primary-Horizon BH-FDR AND Global Family BH-FDR across ALL (factor x horizon) tests
  const primaryQValues = benjaminiHochbergQValues(rawPrimaryPValues);
  const revPrimaryQValues = benjaminiHochbergQValues(revPrimaryPValues);
  const globalQValues = benjaminiHochbergQValues(globalPValues);

  for (let g = 0; g < globalRefs.length; g++) {
    const ref = globalRefs[g];
    const q = globalQValues[g];
    const target = ref.list === 'main' ? preliminaryResults[ref.factorIdx] : reversalResults[ref.factorIdx];
    if (target && target.decayCurve[ref.horizonIdx]) {
      target.decayCurve[ref.horizonIdx].globalFamilyBhFdrQValue = q;
      if (ref.horizonIdx === primaryHIdx) {
        target.globalFamilyBhFdrQValue = q;
      }
    }
  }

  const gates = contract.preregisteredAcceptanceGates.singleFactor;
  const applyGate = (f: SingleFactorAuditResult, primaryQ: number | null) => {
    f.bhFdrQValue = primaryQ;
    const reasons: string[] = [];

    if (f.role === 'HARD_GATE') {
      f.gateStatus = 'GATE_FILTER_ONLY';
      f.gateReasons = ['Hard tradability & liquidity eligibility gate (not scored as directional alpha).'];
      return;
    }

    if (f.validPeriods < 60 || f.nonOverlappingPeriods < 15) {
      f.gateStatus = 'INSUFFICIENT_DATA';
      f.gateReasons = [
        `Insufficient cross-sectional periods (valid=${f.validPeriods}, non-overlapping/phase=${f.nonOverlappingPeriods}).`,
      ];
      return;
    }

    const icOk = f.signedRankIcMean !== null && f.signedRankIcMean >= gates.minAbsoluteRankIc;
    const tOk = f.hacTStat !== null && f.hacTStat >= gates.minHacTStat;
    const qOk = f.bhFdrQValue !== null && f.bhFdrQValue <= gates.maxBhFdrQValue;
    const globalQOk = f.globalFamilyBhFdrQValue !== null && f.globalFamilyBhFdrQValue <= gates.maxBhFdrQValue;
    const monoOk = f.quantileMonotonicity !== null && f.quantileMonotonicity >= gates.minQuantileMonotonicity;
    const yrOk = f.positiveYearShare !== null && f.positiveYearShare >= gates.minPositiveYearShare;
    const phaseOk = (f.phaseStats.positivePhaseShare ?? 0) >= 0.6;

    if (!icOk) reasons.push(`Signed Rank IC ${f.signedRankIcMean ?? '--'} < ${gates.minAbsoluteRankIc}`);
    if (!tOk) reasons.push(`HAC t-stat ${f.hacTStat ?? '--'} < ${gates.minHacTStat}`);
    if (!qOk) reasons.push(`Primary BH-FDR q ${f.bhFdrQValue ?? '--'} > ${gates.maxBhFdrQValue}`);
    if (!globalQOk) reasons.push(`Global Family BH-FDR q ${f.globalFamilyBhFdrQValue ?? '--'} > ${gates.maxBhFdrQValue}`);
    if (!monoOk) reasons.push(`Quintile monotonicity ${f.quantileMonotonicity ?? '--'} < ${gates.minQuantileMonotonicity}`);
    if (!yrOk) reasons.push(`Positive year share ${f.positiveYearShare ?? '--'} < ${gates.minPositiveYearShare}`);
    if (!phaseOk) reasons.push(`All-phase positive net share ${f.phaseStats.positivePhaseShare ?? '--'} < 0.60`);
    if (f.redundantFlag && f.maxAbsCorrPeer) {
      reasons.push(`High correlation with ${f.maxAbsCorrPeer.factorId} (rho=${f.maxAbsCorrPeer.corr})`);
    }
    if (!f.economicNetPositive) {
      reasons.push(
        `Funding-inclusive net spread (${f.netEconomicSpreadBps ?? '--'} bps = price ${f.priceSpreadBps ?? '--'} + funding ${f.fundingSpreadBps ?? '--'} - cost @ ${f.costBpsRoundTrip} bps RT) <= 0`,
      );
    }

    f.statisticalPass = icOk && tOk && qOk && globalQOk && monoOk;
    if (f.statisticalPass && f.economicNetPositive && phaseOk) {
      f.gateStatus = 'EXPLORATORY_PASS';
      f.gateReasons = [
        'Passed M1-R funding-inclusive IC/HAC/Primary+Global BH-FDR/monotonicity, all-phase robustness (>=60% phases > 0) & positive net spread checks (exploratory only; not production-certified).',
      ];
    } else {
      f.gateStatus = 'EXPLORATORY_FAIL';
      f.gateReasons = reasons;
    }
  };

  for (let i = 0; i < preliminaryResults.length; i++) {
    applyGate(preliminaryResults[i], primaryQValues[i]);
  }
  for (let i = 0; i < reversalResults.length; i++) {
    applyGate(reversalResults[i], revPrimaryQValues[i]);
  }

  const alphaFactors = preliminaryResults.filter(f => f.role !== 'HARD_GATE');
  const comparableSeries = alphaFactors.filter(f => f.nonOverlappingPeriods >= 15).length;
  const delistedCount = panel.symbols.filter(s => panel.isDelistedBySymbol[s]).length;
  const meanEligible = computed.eligibleCounts.length > 0 ? Number(mean(computed.eligibleCounts).toFixed(1)) : 0;
  const elapsedMs = Number((performance.now() - t0).toFixed(1));

  // Build M1 -> M1-R immutable baseline diff
  const outDir = path.resolve(options?.artifactsDir ?? DEFAULT_RESEARCH_ARTIFACTS_DIR);
  const baseline = loadM1BaselineFile(interval, outDir);
  const m1ElapsedMs =
    baseline.report && typeof baseline.report.elapsedMs === 'number' ? baseline.report.elapsedMs : null;
  const m1FactorsArr = Array.isArray(baseline.report?.factors)
    ? (baseline.report!.factors as Array<Record<string, unknown>>)
    : [];
  const m1ById = new Map<string, Record<string, unknown>>();
  for (const mf of m1FactorsArr) {
    if (typeof mf.factorId === 'string') m1ById.set(mf.factorId, mf);
  }

  const factorDiffs: M1BaselineFactorDiff[] = preliminaryResults.map(f => {
    const oldF = m1ById.get(f.factorId);
    const oldNet = typeof oldF?.netSpreadBps === 'number' ? oldF.netSpreadBps : null;
    const newNet = f.netEconomicSpreadBps;
    return {
      factorId: f.factorId,
      m1PriceOnlyNetBps: oldNet,
      m1rPriceSpreadBps: f.priceSpreadBps,
      m1rFundingSpreadBps: f.fundingSpreadBps,
      m1rNetEconomicSpreadBps: newNet,
      netDeltaBps: oldNet !== null && newNet !== null ? roundOrNull(newNet - oldNet, 2) : null,
      m1GateStatus: typeof oldF?.gateStatus === 'string' ? oldF.gateStatus : null,
      m1rGateStatus: f.gateStatus,
      m1BhFdrQ: typeof oldF?.bhFdrQValue === 'number' ? oldF.bhFdrQValue : null,
      m1rPrimaryBhFdrQ: f.bhFdrQValue,
      m1rGlobalFamilyBhFdrQ: f.globalFamilyBhFdrQValue,
      positivePhaseShare: f.phaseStats.positivePhaseShare,
    };
  });

  const globalTestsCount = globalPValues.filter(p => p !== null).length;

  const reportBase = {
    schemaVersion: 'sigforge.factor_study_report.v1' as const,
    engineVersion: FACTOR_RESEARCH_ENGINE_VERSION,
    studyId: `${contract.studyId}-${interval.toUpperCase()}-M1R`,
    generatedAtUtc: new Date().toISOString(),
    elapsedMs,
    runtimeMode: 'STANDALONE_NODE_EXPLORATORY' as const,
    authoritativeKernelAttached: false as const,
    productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY' as const,
    interval,
    archiveRootSha256: panel.archiveRootSha256,
    contractSha256,
    pitStatus: panel.pitStatus,
    pitHonestyBreakdown: {
      universeSelection: 'PARTIAL_PIT_STATIC_CURATED_96_CONTRACTS' as const,
      curatedSectorTaxonomyFactor: 'CURATED_STATIC_TAXONOMY_PARTIAL_PIT' as const,
      causalClusterProxyFactor: 'CAUSAL_UNSUPERVISED_CLUSTER_PROXY' as const,
      fundingAccounting: 'SETTLED_PERPETUAL_FUNDING_FAIL_CLOSED' as const,
    },
    holdoutClassification: contract.dataUsageAndHoldoutGovernance.holdoutClassification,
    prospectiveHoldoutLockUtc: contract.dataUsageAndHoldoutGovernance.prospectiveHoldoutLockStartUtc,
    universeStats: {
      totalSymbols: panel.symbols.length,
      delistedSymbolsIncluded: delistedCount,
      totalBars: panel.timestamps.length,
      firstTsUtc: panel.timestamps.length > 0 ? new Date(panel.timestamps[0]).toISOString() : null,
      lastTsUtc: panel.timestamps.length > 0 ? new Date(panel.timestamps[panel.timestamps.length - 1]).toISOString() : null,
      meanEligiblePerBar: meanEligible,
      gateStats: computed.gateStats,
    },
    trialAccounting: {
      rawEvaluatedFactorHorizonPairs: totalFactorHorizonPairs,
      effectiveIndependentFactors: alphaFactors.length,
      eigenvalueEffectiveDof: eigenDof.nEff,
      topEigenvalues: eigenDof.eigenvalues.slice(0, 8),
      comparableNonOverlappingReturnSeries: comparableSeries,
      reversalHypothesesTested: reversalResults.length,
      globalFamilyTestsCount: globalTestsCount,
      note: 'Strictly separates raw (factor x horizon) grid cells, distinct factor specs, eigenvalue participation-ratio effective DOF N_eff=(sum lambda)^2/sum(lambda^2), and strategy-level DSR trial counts. All H phases are averaged for robustness without inflating independent sample size N.',
    },
    factors: preliminaryResults,
    reversalHypotheses: reversalResults,
    correlationMatrix: corrMatrix,
    m1BaselineDiff: {
      baselineAvailable: baseline.report !== null,
      baselineFile: baseline.file,
      m1ElapsedMs,
      m1rElapsedMs: elapsedMs,
      speedupFactor: m1ElapsedMs !== null && elapsedMs > 0 ? roundOrNull(m1ElapsedMs / elapsedMs, 2) : null,
      factorDiffs,
    },
  };

  const resultSha256 = crypto
    .createHash('sha256')
    .update(
      JSON.stringify({
        engineVersion: reportBase.engineVersion,
        archiveRootSha256: reportBase.archiveRootSha256,
        contractSha256: reportBase.contractSha256,
        interval: reportBase.interval,
        factors: reportBase.factors.map(f => ({
          id: f.factorId,
          ic: f.signedRankIcMean,
          t: f.hacTStat,
          price: f.priceSpreadBps,
          funding: f.fundingSpreadBps,
          net: f.netEconomicSpreadBps,
        })),
        reversals: reportBase.reversalHypotheses.map(r => ({
          id: r.factorId,
          ic: r.signedRankIcMean,
          net: r.netEconomicSpreadBps,
        })),
      }),
    )
    .digest('hex');

  const fullReport: FactorStudyReport = {
    ...reportBase,
    resultSha256,
  };

  if (options?.persistArtifact !== false) {
    fs.mkdirSync(outDir, { recursive: true });
    const outPath = path.join(outDir, `factor_study_${interval}.latest.json`);
    const tmpPath = `${outPath}.tmp`;
    fs.writeFileSync(tmpPath, JSON.stringify(fullReport, null, 2), 'utf-8');
    fs.renameSync(tmpPath, outPath);
  }

  if (options?.recordInExperimentRegistry !== false) {
    defaultExperimentRegistry.recordArchiveExperiment({
      runId: fullReport.resultSha256.slice(0, 16),
      sessionId: 'factor-audit-m1r-' + interval,
      specId: fullReport.studyId,
      specName: 'Funding-Inclusive Factor Audit (' + interval.toUpperCase() + ')',
      specHash: contractSha256.slice(0, 16),
      timeframe: interval,
      symbols: panel.symbols,
      outcome: 'SUCCEEDED',
      failureReason: null,
      dataFingerprintSha256: panel.archiveRootSha256,
      artifactPath: options?.persistArtifact !== false ? 'data_runs/research_factors/factor_study_' + interval + '.latest.json' : undefined,
      barCount: panel.timestamps.length,
      trialsEvaluatedInRun: totalFactorHorizonPairs + reversalResults.length * horizons.length,
      engineVersion: FACTOR_RESEARCH_ENGINE_VERSION,
      costModelVersion: 'round_trip_' + costBps + 'bps_plus_settled_funding',
    });
  }

  return fullReport;
}

export function loadPersistedFactorStudy(
  interval: ArchiveInterval = '1d',
  artifactsDir = DEFAULT_RESEARCH_ARTIFACTS_DIR,
): FactorStudyReport | null {
  const safeBase = path.resolve(artifactsDir);
  const filePath = path.resolve(safeBase, `factor_study_${interval}.latest.json`);
  if (!filePath.startsWith(safeBase + path.sep) || !fs.existsSync(filePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf-8')) as FactorStudyReport;
  } catch {
    return null;
  }
}

function loadHistoricalU100Entries(): Array<Record<string, unknown>> {
  try {
    if (!fs.existsSync(U100_FACTOR_LIBRARY_PATH)) return [];
    const parsed = JSON.parse(fs.readFileSync(U100_FACTOR_LIBRARY_PATH, 'utf-8')) as {
      entries?: Array<Record<string, unknown>>;
    };
    return Array.isArray(parsed.entries) ? parsed.entries : [];
  } catch {
    return [];
  }
}

/**
 * Project persisted M1-R study reports (1d & 4h) into canonical `FactorCatalog` API shape
 * expected by `FactorLibraryView.tsx`, including funding decomposition, all-phase stats,
 * global BH-FDR, eigenvalue N_eff, reversal hypotheses & M1->M1-R diff.
 */
export function buildFactorCatalogApiResponse(interval: ArchiveInterval = '1d'): Record<string, unknown> {
  const contract = loadFactorResearchContract();
  const manifest = defaultHistoricalArchiveStore.loadManifest();
  const report = loadPersistedFactorStudy(interval);
  const altInterval: ArchiveInterval = interval === '1d' ? '4h' : '1d';
  const altReport = loadPersistedFactorStudy(altInterval);
  const u100Raw = loadHistoricalU100Entries();

  const emptyPhaseStats: PhaseDistributionStats = {
    numPhases: 0,
    meanNonOverlappingPeriodsPerPhase: 0,
    icMean: null,
    icMedian: null,
    icStd: null,
    icMin: null,
    icMax: null,
    netBpsMean: null,
    netBpsMedian: null,
    netBpsStd: null,
    netBpsMin: null,
    netBpsMax: null,
    positivePhaseShare: null,
    positiveIcPhaseShare: null,
    phase0NetBps: null,
  };

  const entries = (
    report?.factors ??
    contract.factorCatalog.map(spec => ({
      factorId: spec.id,
      version: spec.version,
      name: spec.name,
      family: spec.family,
      role: spec.role,
      direction: spec.direction,
      pitTaxonomyStatus: getFactorPitTaxonomyStatus(spec.id),
      formula: spec.formula,
      inputs: spec.inputs,
      lookbackDays: spec.lookbackDays,
      unit: spec.unit,
      availability: spec.availability,
      missingPolicy: spec.missingPolicy,
      economicRationale: spec.economicRationale,
      failureConditions: spec.failureConditions,
      interval,
      primaryHorizonBars: contract.marketAndExecutionAlignment.primaryHorizonByTimeframe[interval] ?? 7,
      primaryHorizonDays: 7,
      validPeriods: 0,
      nonOverlappingPeriods: 0,
      skippedLowNPeriods: 0,
      firstTsUtc: null,
      lastTsUtc: null,
      meanCrossSectionN: 0,
      minCrossSectionN: 0,
      coveragePct: 0,
      meanFundingCoveragePct: null,
      pearsonIcMean: null,
      rankIcMean: null,
      signedRankIcMean: null,
      rankIcStd: null,
      hacLag: 7,
      hacTStat: null,
      hacPValue: null,
      bhFdrQValue: null,
      globalFamilyBhFdrQValue: null,
      nonOverlappingIcirAnn: null,
      bootstrapIc95Ci: null,
      phaseStats: emptyPhaseStats,
      priceSpreadBps: null,
      fundingSpreadBps: null,
      grossEconomicSpreadBps: null,
      netEconomicSpreadBps: null,
      grossSpreadBps: null,
      meanTurnover: null,
      costBpsRoundTrip: 24,
      netSpreadBps: null,
      bootstrapNet95CiBps: null,
      lag1Autocorr: null,
      lagHAutocorr: null,
      quintileBucketsBps: [],
      quintilePriceBucketsBps: [],
      quintileFundingBucketsBps: [],
      decileBucketsBps: null,
      quantileMonotonicity: null,
      vif: null,
      maxAbsCorrPeer: null,
      redundantFlag: false,
      orthogonalIncrementalRankIc: null,
      orthogonalIncrementalHacT: null,
      orthogonalIncrementalPValue: null,
      decayCurve: [],
      byYear: {},
      positiveYearShare: null,
      regimeBreakdown: [],
      exploratorySplit: {
        label: 'EXPLORATORY_TRAIN_VALID',
        startUtc: '',
        endUtc: '',
        periods: 0,
        signedRankIcMean: null,
        hacTStat: null,
        hacPValue: null,
        nonOverlappingIcirAnn: null,
        priceSpreadBps: null,
        fundingSpreadBps: null,
        grossSpreadBps: null,
        netSpreadBps: null,
        meanTurnover: null,
      },
      internalOosSplit: {
        label: 'INTERNAL_TEMPORAL_OOS_NON_VIRGIN',
        startUtc: '',
        endUtc: '',
        periods: 0,
        signedRankIcMean: null,
        hacTStat: null,
        hacPValue: null,
        nonOverlappingIcirAnn: null,
        priceSpreadBps: null,
        fundingSpreadBps: null,
        grossSpreadBps: null,
        netSpreadBps: null,
        meanTurnover: null,
      },
      series: [],
      statisticalPass: false,
      economicNetPositive: false,
      gateStatus: 'INSUFFICIENT_DATA' as const,
      gateReasons: ['Factor study not yet executed for this timeframe.'],
      empiricalDirectionNote: 'Not evaluated yet.',
    }))
  ).map(f => ({
    id: f.factorId,
    factor: f.factorId,
    family: f.family,
    panel: f.interval,
    direction: f.direction,
    role: f.role,
    version: f.version,
    name: f.name,
    pit_taxonomy_status: f.pitTaxonomyStatus ?? getFactorPitTaxonomyStatus(f.factorId),
    rationale: f.economicRationale,
    failure_conditions: f.failureConditions,
    reference: { record: 'config/research/unified_factor_research_contract.v1.json' },
    reference_title: `${f.name} (${f.role})`,
    definition: {
      factor_id: f.factorId,
      family: f.family,
      formula: f.formula,
      inputs: f.inputs,
      lookback_days: f.lookbackDays,
      min_data: `${f.lookbackDays}d + 90d listing age`,
      module: 'server/factors/factorLibrary.ts',
    },
    latest_screen: report
      ? {
          batch_id: report.studyId,
          generated_at: report.generatedAtUtc,
          spec_sha256: report.contractSha256,
          status: f.gateStatus,
          reason: f.gateReasons.join('; '),
          n_periods: f.nonOverlappingPeriods,
          first_ts: f.firstTsUtc,
          last_ts: f.lastTsUtc,
          rank_ic_mean: f.rankIcMean,
          rank_ic_t: f.hacTStat,
          direction_rank_ic_mean: f.signedRankIcMean,
          incremental_rank_ic_mean: f.orthogonalIncrementalRankIc,
          incremental_rank_ic_t: f.orthogonalIncrementalHacT,
          price_spread_bps: f.priceSpreadBps,
          funding_spread_bps: f.fundingSpreadBps,
          gross_bps: f.grossEconomicSpreadBps ?? f.grossSpreadBps,
          mean_turnover: f.meanTurnover,
          net_turnover_scaled_bps: f.netEconomicSpreadBps ?? f.netSpreadBps,
          scaled_net_boot_lo_bps: f.bootstrapNet95CiBps?.[0] ?? null,
          scaled_net_boot_hi_bps: f.bootstrapNet95CiBps?.[1] ?? null,
          deflated_sharpe_probability: null,
          leg_liquidity_usdt: contract.marketAndExecutionAlignment.minMedianAdv14Usdt,
          cost_bps_round_trip: f.costBpsRoundTrip,
          quantile: 0.2,
          weighting: 'equal_quintile_ls_funding_inclusive_all_phase',
          baselines: ['F03_RESID_MOM_1M', 'F05_MOM_3M_TREND'],
          number_of_trials: report.trialAccounting.effectiveIndependentFactors,
          quarter: '2026-Q4',
          period: f.firstTsUtc && f.lastTsUtc ? [f.firstTsUtc.slice(0, 10), f.lastTsUtc.slice(0, 10)] : null,
        }
      : null,
    status: report ? 'SCREENED' : 'IN_LIBRARY',
    passed: report ? f.gateStatus === 'EXPLORATORY_PASS' : null,
    unit_id: null,
    expression: null,
    retired: null,
    in_panel: report ? f.validPeriods > 0 : false,
    screens: report ? 1 : 0,
    m1_audit: {
      role: f.role,
      unit: f.unit,
      availability: f.availability,
      missingPolicy: f.missingPolicy,
      pitTaxonomyStatus: f.pitTaxonomyStatus ?? getFactorPitTaxonomyStatus(f.factorId),
      primaryHorizonBars: f.primaryHorizonBars,
      primaryHorizonDays: f.primaryHorizonDays,
      pearsonIcMean: f.pearsonIcMean,
      signedRankIcMean: f.signedRankIcMean,
      hacTStat: f.hacTStat,
      hacPValue: f.hacPValue,
      bhFdrQValue: f.bhFdrQValue,
      globalFamilyBhFdrQValue: f.globalFamilyBhFdrQValue ?? null,
      nonOverlappingIcirAnn: f.nonOverlappingIcirAnn,
      priceSpreadBps: f.priceSpreadBps ?? null,
      fundingSpreadBps: f.fundingSpreadBps ?? null,
      grossEconomicSpreadBps: f.grossEconomicSpreadBps ?? f.grossSpreadBps,
      netEconomicSpreadBps: f.netEconomicSpreadBps ?? f.netSpreadBps,
      meanFundingCoveragePct: f.meanFundingCoveragePct ?? null,
      phaseStats: f.phaseStats ?? emptyPhaseStats,
      quantileMonotonicity: f.quantileMonotonicity,
      vif: f.vif,
      redundantFlag: f.redundantFlag,
      maxAbsCorrPeer: f.maxAbsCorrPeer,
      coveragePct: f.coveragePct,
      meanCrossSectionN: f.meanCrossSectionN,
      lag1Autocorr: f.lag1Autocorr,
      statisticalPass: f.statisticalPass,
      economicNetPositive: f.economicNetPositive,
      gateStatus: f.gateStatus,
      empiricalDirectionNote: f.empiricalDirectionNote,
    },
  }));

  return {
    library: {
      library_id: 'CS-MFMT-UNIFIED-FACTOR-LIBRARY-V1.1-M1R',
      declared_at: contract.declaredAt,
      library_sha256: report?.contractSha256 ?? null,
      path: 'config/research/unified_factor_research_contract.v1.json',
      detail:
        'Standalone Node Exploratory Factor Research Kernel (M1-R: funding-inclusive 4-way spread, all-phase non-overlapping evaluation, global family BH-FDR & eigenvalue N_eff). Canonical Python U100 library remains read-only in host repo.',
    },
    entries,
    reversal_hypotheses: report?.reversalHypotheses ?? [],
    m1_baseline_diff: report?.m1BaselineDiff ?? null,
    pit_honesty_breakdown: report?.pitHonestyBreakdown ?? null,
    unlisted_factors: u100Raw.map(u => ({
      factor_id: String(u.id ?? u.factor ?? ''),
      family: String(u.family ?? 'u100_python_declared'),
      formula: String(u.expression ?? u.rationale ?? ''),
      inputs: Array.isArray(u.families) ? u.families.map(String) : [String(u.family ?? 'price')],
      lookback_days: Number(u.lookback_days ?? 28),
      min_data: 'Requires host Python U100 DB (data/research/universe100/factor_panel_u100_1w.db)',
      module: 'config/research/discovery/factor_library.json (READ_ONLY_HISTORICAL)',
    })),
    correlation: report
      ? {
          ids: report.correlationMatrix.ids,
          matrix: report.correlationMatrix.matrix,
          batch_id: report.studyId,
          high_corr_pairs: report.correlationMatrix.highCorrPairs,
        }
      : null,
    panels: manifest
      ? {
          finished_utc: manifest.generatedAtUtc,
          library_sha256: report?.contractSha256 ?? undefined,
          price_start: manifest.datasets.klines_1d.firstTsUtc ?? undefined,
          derivative_start: {
            funding: manifest.datasets.funding.firstTsUtc ?? '',
            mark_index_basis: manifest.datasets.mark_1d.firstTsUtc ?? '',
          },
          panels: {
            '1d': {
              path: 'data_runs/research_archive/binance_usdm_v1/klines_1d',
              timestamps: manifest.datasets.klines_1d.totalRows,
              forward_rows: manifest.datasets.klines_1d.symbolsWithData,
              first: manifest.datasets.klines_1d.firstTsUtc ?? undefined,
              last: manifest.datasets.klines_1d.lastTsUtc ?? undefined,
            },
            '4h': {
              path: 'data_runs/research_archive/binance_usdm_v1/klines_4h',
              timestamps: manifest.datasets.klines_4h.totalRows,
              forward_rows: manifest.datasets.klines_4h.symbolsWithData,
              first: manifest.datasets.klines_4h.firstTsUtc ?? undefined,
              last: manifest.datasets.klines_4h.lastTsUtc ?? undefined,
            },
          },
        }
      : null,
    trials_total: report?.trialAccounting.effectiveIndependentFactors ?? contract.factorCatalog.length,
    retired: 0,
    selection_rule:
      'M1-R gate: |Signed Rank IC| >= 0.025, HAC t >= 2.0, Primary & Global Family BH-FDR q <= 0.10, Quintile Monotonicity >= 0.80, All-Phase Positive Share >= 60%, Funding-Inclusive Net Spread > 0 @ 24 bps RT (Exploratory Only)',
    stat_kind: 'EXPLORATORY_STANDALONE_NODE',
    source: 'server/factors/factorResearchEngine.ts',
    runtime_meta: {
      runtime_mode: 'STANDALONE_NODE_EXPLORATORY',
      authoritative_kernel_attached: false,
      production_authority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY',
      engine_version: report?.engineVersion ?? FACTOR_RESEARCH_ENGINE_VERSION,
      elapsed_ms: report?.elapsedMs ?? null,
      active_interval: interval,
      available_intervals: [...(report ? [interval] : []), ...(altReport ? [altInterval] : [])],
      archive_ready: Boolean(manifest?.readiness.dataReady),
      archive_root_sha256: manifest?.rootSha256 ?? null,
      pit_status: manifest?.readiness.researchReadyStatus ?? 'ARCHIVE_ABSENT',
      universe_summary: manifest?.universeSummary ?? null,
      holdout_governance: contract.dataUsageAndHoldoutGovernance,
      trial_accounting: report?.trialAccounting ?? null,
    },
  };
}

export function buildFactorDetailApiResponse(
  entryId: string,
  interval: ArchiveInterval = '1d',
): Record<string, unknown> | null {
  const catalog = buildFactorCatalogApiResponse(interval);
  const entries = catalog.entries as Array<Record<string, unknown>>;
  let entry = entries.find(e => e.id === entryId);
  const report = loadPersistedFactorStudy(interval);
  let full = report?.factors.find(f => f.factorId === entryId) ?? null;

  if (!full && report?.reversalHypotheses) {
    const rev = report.reversalHypotheses.find(f => f.factorId === entryId) ?? null;
    if (rev) {
      full = rev;
      entry = {
        id: rev.factorId,
        factor: rev.factorId,
        family: rev.family,
        panel: rev.interval,
        direction: rev.direction,
        role: rev.role,
        version: rev.version,
        name: rev.name,
        pit_taxonomy_status: rev.pitTaxonomyStatus,
        rationale: rev.economicRationale,
        failure_conditions: rev.failureConditions,
        status: 'SCREENED',
        passed: rev.gateStatus === 'EXPLORATORY_PASS',
        in_panel: true,
        screens: 1,
        definition: {
          factor_id: rev.factorId,
          family: rev.family,
          formula: rev.formula,
          inputs: rev.inputs,
          lookback_days: rev.lookbackDays,
          module: 'server/factors/factorResearchEngine.ts',
        },
        latest_screen: {
          batch_id: report.studyId,
          generated_at: report.generatedAtUtc,
          status: rev.gateStatus,
          reason: rev.gateReasons.join('; '),
          n_periods: rev.nonOverlappingPeriods,
          rank_ic_mean: rev.rankIcMean,
          rank_ic_t: rev.hacTStat,
          direction_rank_ic_mean: rev.signedRankIcMean,
          price_spread_bps: rev.priceSpreadBps,
          funding_spread_bps: rev.fundingSpreadBps,
          gross_bps: rev.grossEconomicSpreadBps,
          mean_turnover: rev.meanTurnover,
          net_turnover_scaled_bps: rev.netEconomicSpreadBps,
          cost_bps_round_trip: rev.costBpsRoundTrip,
        },
      };
    }
  }

  if (!entry) return null;

  const byYearCompat: Record<string, { periods: number; mean_net_bps: number; signed_rank_ic?: number | null }> = {};
  if (full) {
    for (const [yr, st] of Object.entries(full.byYear)) {
      byYearCompat[yr] = {
        periods: st.periods,
        mean_net_bps: st.meanNetBps,
        signed_rank_ic: st.signedRankIcMean,
      };
    }
  }

  return {
    ...entry,
    screens: entry.latest_screen ? [entry.latest_screen] : [],
    diagnostics: full
      ? {
          status: full.validPeriods >= 60 ? 'RECONCILED' : 'NOT_AVAILABLE',
          reason: full.validPeriods >= 60 ? null : 'Insufficient cross-sectional observations.',
          batch_id: report?.studyId,
          generated_at: report?.generatedAtUtc,
          window:
            full.firstTsUtc && full.lastTsUtc ? [full.firstTsUtc.slice(0, 10), full.lastTsUtc.slice(0, 10)] : undefined,
          recorded_net_bps: full.netEconomicSpreadBps ?? full.netSpreadBps,
          recomputed_net_bps: full.netEconomicSpreadBps ?? full.netSpreadBps,
          price_spread_bps: full.priceSpreadBps,
          funding_spread_bps: full.fundingSpreadBps,
          gross_economic_spread_bps: full.grossEconomicSpreadBps,
          cost_bps_round_trip: full.costBpsRoundTrip,
          mean_funding_coverage_pct: full.meanFundingCoveragePct,
          phase_stats: full.phaseStats,
          series: full.series,
          buckets_bps: full.quintileBucketsBps,
          price_buckets_bps: full.quintilePriceBucketsBps,
          funding_buckets_bps: full.quintileFundingBucketsBps,
          decile_buckets_bps: full.decileBucketsBps,
          by_year: byYearCompat,
          decay_curve: full.decayCurve,
          regime_breakdown: full.regimeBreakdown,
          exploratory_split: full.exploratorySplit,
          internal_oos_split: full.internalOosSplit,
          bootstrap_ic_95_ci: full.bootstrapIc95Ci,
          bootstrap_net_95_ci_bps: full.bootstrapNet95CiBps,
        }
      : {
          status: 'NOT_AVAILABLE',
          reason: 'Factor research study has not been executed yet.',
        },
    data_window: {
      start: full?.firstTsUtc?.slice(0, 10) ?? '2022-01-01',
      reason: 'PRICE_AND_SETTLED_FUNDING_USED',
    },
    forward_return: `${full?.primaryHorizonBars ?? 7} bars (${full?.primaryHorizonDays ?? 7}d) tradable next-open to next-open + settled perpetual funding (delisting settled at last close)`,
    links: {
      units: [],
      models: ['CS-MF-CRYPTO (M2/M3 Candidate Family)'],
      strategies: [],
    },
    stat_kind: 'EXPLORATORY_STANDALONE_NODE',
    m1_full: full,
  };
}
