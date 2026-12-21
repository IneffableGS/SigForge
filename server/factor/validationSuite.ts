/**
 * Layer 4 / M4-A: Scientific Validation Suite (`sigforge.validation_suite.v1`).
 *
 * Implements:
 * 1. Purged & Embargoed Walk-Forward Validation — strictly separating:
 *    - `FIXED_PARAM_ROLLING_EVALUATION` (time/regime stability of fixed top candidate)
 *    - `IN_FOLD_REESTIMATED_WALK_FORWARD` (nested purged selection inside each training fold)
 * 2. Exact CSCV-PBO (Combinatorially Symmetric Cross-Validation, Bailey et al. 2015) with fail-closed gating.
 * 3. Deflated Sharpe Ratio (DSR) via `researchContracts.ts` using REAL recorded trial counts.
 * 4. Parameter Stability, Cost Stress (1x/1.5x/2x) & +1 Bar Delay Robustness Summary.
 * 5. Pairwise Strategy + BTC/ETH Correlation Matrix.
 * 6. S1/S2/S4 Incrementality Adapter Contract (DEFERRED_HOST_DATA_ABSENT — zero fabricated numbers!).
 * 7. Holdout Lock Verification (`>= 2026-12-01T00:00:00Z` strictly untouched) & Power Analysis.
 *
 * Strictly OFFLINE_RESEARCH_ONLY: never touches prospective Holdout or grants production authority.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { computeDeflatedSharpeRatio } from '../researchContracts';
import { DEFAULT_RESEARCH_ARTIFACTS_DIR } from './factorResearchEngine';
import {
  loadPersistedM3PortfolioSuite,
  runM3PortfolioSuite,
  type M3PortfolioSuiteReport,
  type PortfolioBacktestResult,
} from './portfolioBacktestEngine';
import {
  computePearson,
  jacobiSymmetricEigen,
  mean,
  normalQuantile,
  sampleStd,
} from '../math/statsPrimitives';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..', '..');

export const VALIDATION_SUITE_VERSION = 'sigforge.validation_suite.v1.1-m4r';
export const PREREGISTRATION_DRAFT_PATH = path.resolve(
  ROOT_DIR,
  'config/research/cs_mf_crypto_preregistration_draft.v1.json',
);

export interface WalkForwardFold {
  foldIndex: number;
  trainStart: string;
  trainEnd: string;
  purgeEmbargoDays: number;
  testStart: string;
  testEnd: string;
  selectedStrategyId: string;
  trainSharpe: number | null;
  testSharpe: number | null;
  testReturnPct: number;
  testMaxDrawdownPct: number;
}

export interface CscvPboResult {
  status: 'COMPUTED' | 'INSUFFICIENT_DATA' | 'NOT_APPLICABLE';
  reason: string;
  numStrategies: number;
  commonDays: number;
  numBlocks: number;
  numCombinations: number;
  pbo: number | null;
  meanOosRankPct: number | null;
  oosLossProb: number | null;
  medianLogit: number | null;
  isVsOosSharpeCorrelation: number | null;
  logitBins: Array<{ binLabel: string; count: number }>;
}

export interface DsrEntry {
  strategyId: string;
  label: string;
  observedSharpe: number | null;
  dsrAtRecordedTrials: number | null;
  dsrAtConservativeTrials: number | null;
  dsrAtNEffStrat?: number | null;
  dsrAtMultiStageTrials?: number | null;
  recordedTrialsCount: number;
  conservativeTrialsCount: number;
  nEffStratCount?: number;
  multiStageTrialsCount?: number;
  skewness: number | null;
  kurtosis: number | null;
  observations: number;
  passesDsr95: boolean;
  passesDsr95AtNEffStrat?: boolean;
  passesDsr95AtMultiStage?: boolean;
}

export interface WalkForwardBranchSummary {
  protocol: 'FIXED_PARAM_ROLLING_EVALUATION' | 'IN_FOLD_REESTIMATED_WALK_FORWARD';
  label: string;
  windowStart: string | null;
  windowEnd: string | null;
  commonDays: number;
  candidatePoolSize: number;
  folds: WalkForwardFold[];
  meanTrainSharpe: number | null;
  meanTestSharpe: number | null;
  positiveFoldShare: number | null;
  combinedOosReturnPct: number;
  combinedOosSharpe: number | null;
  strategySwitchCount: number;
  switchingCostBpsPerSwitch: number;
  switchingCostTotalPct: number;
  postSwitchCombinedOosReturnPct: number;
  postSwitchCombinedOosSharpe: number | null;
}

export interface StrategyTrialAccounting {
  m3RecordedTrials: number;
  comparablePoolSize: number;
  effectiveIndependentStrategyTrials: number;
  effectiveIndependentStrategyTrialsRounded: number;
  top3EigenvalueSharePct: number;
  m1rFactorHorizonPairsTotal: number;
  m2FusionModelsCount: number;
  rawMultiStageTotalTrials: number;
  separationNote: string;
}

export interface ValidationSuiteReport {
  schemaVersion: 'sigforge.m4a_validation_report.v1';
  engineVersion: string;
  generatedAtUtc: string;
  elapsedMs: number;
  runtimeMode: 'STANDALONE_NODE_EXPLORATORY';
  authoritativeKernelAttached: false;
  productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY';
  archiveRootSha256: string;
  pitStatus: string;
  holdoutIntegrity: {
    prospectiveHoldoutLockUtc: string;
    holdoutTouched: false;
    maxObservedDataDate: string | null;
    preregistrationDraftPath: string;
    preregistrationDraftPresent: boolean;
    confirmatoryRegistryModified: false;
  };
  walkForward: {
    purgeDays: number;
    embargoDays: number;
    fixedParamRollingEvaluation: {
      protocol: 'FIXED_PARAM_ROLLING_EVALUATION';
      strategyId: string;
      folds: WalkForwardFold[];
      meanTestSharpe: number | null;
      positiveFoldShare: number | null;
      combinedOosReturnPct: number;
      combinedOosSharpe: number | null;
    };
    inFoldReestimatedWalkForward: {
      protocol: 'IN_FOLD_REESTIMATED_WALK_FORWARD';
      candidatePoolSize: number;
      folds: WalkForwardFold[];
      meanTrainSharpe: number | null;
      meanTestSharpe: number | null;
      isToOosRetentionRatio: number | null;
      positiveFoldShare: number | null;
      combinedOosReturnPct: number;
      combinedOosSharpe: number | null;
    };
  };
  cscvPbo: CscvPboResult;
  cscvPboDiagnostics?: {
    full1d49y: CscvPboResult;
    competitiveSubset3y: CscvPboResult;
    competitiveSubset1d49y: CscvPboResult;
    excludedBaselineIds: string[];
    truncationAuditNote: string;
  };
  walkForwardDiagnostics?: {
    discrepancyDiagnosis: string;
    full49y1dFixedParam: WalkForwardBranchSummary;
    full49y1dInFold: WalkForwardBranchSummary;
    marketNeutralPool49y1dInFold: WalkForwardBranchSummary;
  };
  strategyTrialAccounting?: StrategyTrialAccounting;
  dsrTable: DsrEntry[];
  stabilityAndStress: {
    cadenceSensitivity: Array<{
      strategyId: string;
      interval: string;
      rebalanceDays: number;
      cagrPct: number;
      sharpe: number | null;
      maxDrawdownPct: number;
    }>;
    costStress: Array<{
      strategyId: string;
      costBpsRoundTrip: number;
      cagrPct: number;
      sharpe: number | null;
      internalOosSharpe: number | null;
      maxDrawdownPct: number;
    }>;
    executionDelayStress: Array<{
      strategyId: string;
      executionDelayBars: number;
      cagrPct: number;
      sharpe: number | null;
      internalOosSharpe: number | null;
    }>;
    constructionComparison: Array<{
      strategyId: string;
      construction: string;
      weighting: string;
      cagrPct: number;
      sharpe: number | null;
      maxDrawdownPct: number;
      avgBtcBeta: number | null;
      betaInfeasibleBars: number;
    }>;
  };
  correlationMatrix: {
    labels: string[];
    ids: string[];
    matrix: Array<Array<number | null>>;
  };
  incrementalityVsExistingStrategies: {
    status: 'DEFERRED_HOST_DATA_ABSENT';
    reason: string;
    expectedHostStrategies: Array<{
      strategyCode: string;
      status: 'HOST_DATA_ABSENT';
      correlationWithTopCandidate: null;
      incrementalSharpeDelta: null;
      expectedArtifactContract: string;
    }>;
  };
  powerAnalysis: {
    alphaOneSided: number;
    targetPower: number;
    requiredYearsByTrueSharpe: Array<{
      assumedTrueSharpe: number;
      requiredYears: number;
      requiredWeeklyRebalances: number;
      powerIn12MonthsPct: number;
    }>;
    interpretationNote: string;
  };
  overallM4aVerdict: 'PASS_WITH_CONDITIONS_EXPLORATORY' | 'EXPLORATORY_FAIL' | 'INSUFFICIENT_DATA';
  verdictSummary: string[];
}

function roundOrNull(v: number | null | undefined, digits = 4): number | null {
  if (v === null || v === undefined || !Number.isFinite(v)) return null;
  const f = 10 ** digits;
  return Math.round(v * f) / f;
}

function computeDailySharpe(rets: number[]): number | null {
  if (rets.length < 15) return null;
  const m = mean(rets);
  const sd = sampleStd(rets);
  if (!Number.isFinite(sd) || sd < 1e-12) return null;
  return (m / sd) * Math.sqrt(365);
}

function computeCompoundReturnPct(rets: number[]): number {
  let eq = 1;
  for (let i = 0; i < rets.length; i++) eq *= 1 + rets[i];
  return Number(((eq - 1) * 100).toFixed(2));
}

function computeDrawdownFromRets(rets: number[]): number {
  let eq = 1;
  let peak = 1;
  let maxDd = 0;
  for (let i = 0; i < rets.length; i++) {
    eq *= 1 + rets[i];
    if (eq > peak) peak = eq;
    const dd = peak > 0 ? ((peak - eq) / peak) * 100 : 0;
    if (dd > maxDd) maxDd = dd;
  }
  return Number(maxDd.toFixed(2));
}

/**
 * Compute participation-ratio effective independent strategy trials N_eff,strat
 * from an M x T aligned daily return matrix: N_eff = (sum lambda_i)^2 / sum(lambda_i^2).
 */
export function computeEffectiveStrategyTrials(returnMatrix: number[][]): {
  nEff: number;
  top3EigenvalueSharePct: number;
  eigenvaluesDesc: number[];
} {
  const M = returnMatrix.length;
  if (M <= 1) {
    return { nEff: M, top3EigenvalueSharePct: M === 1 ? 100 : 0, eigenvaluesDesc: M === 1 ? [1] : [] };
  }
  const corr: number[][] = Array.from({ length: M }, () => new Array<number>(M).fill(0));
  for (let i = 0; i < M; i++) {
    corr[i][i] = 1;
    for (let j = i + 1; j < M; j++) {
      const r = computePearson(returnMatrix[i], returnMatrix[j]) ?? 0;
      corr[i][j] = r;
      corr[j][i] = r;
    }
  }
  const { eigenvalues } = jacobiSymmetricEigen(corr);
  const clamped = eigenvalues.map(e => Math.max(0, e)).sort((a, b) => b - a);
  const sumEig = clamped.reduce((s, e) => s + e, 0);
  const sumSqEig = clamped.reduce((s, e) => s + e * e, 0);
  const nEff = sumSqEig > 1e-12 ? (sumEig * sumEig) / sumSqEig : M;
  const top3 = clamped.slice(0, 3).reduce((s, e) => s + e, 0);
  const top3Share = sumEig > 1e-12 ? (top3 / sumEig) * 100 : 0;
  return {
    nEff: Number(nEff.toFixed(3)),
    top3EigenvalueSharePct: Number(top3Share.toFixed(2)),
    eigenvaluesDesc: clamped.map(e => Number(e.toFixed(4))),
  };
}

/**
 * Generate all `k`-combinations of `[0..n-1]`.
 */
function combinations(n: number, k: number): number[][] {
  const res: number[][] = [];
  const cur: number[] = [];
  const dfs = (start: number) => {
    if (cur.length === k) {
      res.push(cur.slice());
      return;
    }
    for (let i = start; i <= n - (k - cur.length); i++) {
      cur.push(i);
      dfs(i + 1);
      cur.pop();
    }
  };
  dfs(0);
  return res;
}

/**
 * Exact CSCV-PBO (Bailey, Borwein, Lopez de Prado, Zhu 2015) on an aligned `T x M` daily return matrix.
 */
export function computeCscvPbo(
  returnMatrix: number[][], // [M][T]
  numBlocks = 10,
): CscvPboResult {
  const M = returnMatrix.length;
  const T = M > 0 ? returnMatrix[0].length : 0;
  const evenBlocks = numBlocks % 2 === 0 ? numBlocks : numBlocks - 1;

  if (M < 6 || T < 360 || evenBlocks < 6) {
    return {
      status: 'INSUFFICIENT_DATA',
      reason: `CSCV-PBO requires >= 6 comparable strategies and >= 360 common aligned days (got M=${M}, T=${T}).`,
      numStrategies: M,
      commonDays: T,
      numBlocks: evenBlocks,
      numCombinations: 0,
      pbo: null,
      meanOosRankPct: null,
      oosLossProb: null,
      medianLogit: null,
      isVsOosSharpeCorrelation: null,
      logitBins: [],
    };
  }

  const blockLen = Math.floor(T / evenBlocks);
  const usableT = blockLen * evenBlocks;
  const half = evenBlocks / 2;
  const combos = combinations(evenBlocks, half);

  // Precompute block sufficient statistics (sum, sumSq, count) per strategy per block -> O(1) Sharpe per split!
  const bSum: Float64Array[] = Array.from({ length: M }, () => new Float64Array(evenBlocks));
  const bSq: Float64Array[] = Array.from({ length: M }, () => new Float64Array(evenBlocks));
  for (let m = 0; m < M; m++) {
    const arr = returnMatrix[m];
    for (let b = 0; b < evenBlocks; b++) {
      let s1 = 0;
      let s2 = 0;
      const start = b * blockLen;
      const end = start + blockLen;
      for (let t = start; t < end; t++) {
        const r = arr[t];
        s1 += r;
        s2 += r * r;
      }
      bSum[m][b] = s1;
      bSq[m][b] = s2;
    }
  }

  const halfN = half * blockLen;
  const sqrtAnn = Math.sqrt(365);
  const logits: number[] = [];
  const oosRankPcts: number[] = [];
  const isWinnerSharpes: number[] = [];
  const oosWinnerSharpes: number[] = [];
  let underMedianCnt = 0;
  let oosLossCnt = 0;

  const inSet = new Uint8Array(evenBlocks);
  const isSharpes = new Float64Array(M);
  const oosSharpes = new Float64Array(M);

  for (const trainBlocks of combos) {
    inSet.fill(0);
    for (const b of trainBlocks) inSet[b] = 1;

    let bestIdx = 0;
    let bestIsSharpe = -Infinity;

    for (let m = 0; m < M; m++) {
      let s1In = 0;
      let s2In = 0;
      let s1Out = 0;
      let s2Out = 0;
      for (let b = 0; b < evenBlocks; b++) {
        if (inSet[b]) {
          s1In += bSum[m][b];
          s2In += bSq[m][b];
        } else {
          s1Out += bSum[m][b];
          s2Out += bSq[m][b];
        }
      }
      const mIn = s1In / halfN;
      const vIn = Math.max(1e-14, (s2In - (s1In * s1In) / halfN) / (halfN - 1));
      const shIn = (mIn / Math.sqrt(vIn)) * sqrtAnn;

      const mOut = s1Out / halfN;
      const vOut = Math.max(1e-14, (s2Out - (s1Out * s1Out) / halfN) / (halfN - 1));
      const shOut = (mOut / Math.sqrt(vOut)) * sqrtAnn;

      isSharpes[m] = shIn;
      oosSharpes[m] = shOut;
      if (shIn > bestIsSharpe) {
        bestIsSharpe = shIn;
        bestIdx = m;
      }
    }

    const winnerOos = oosSharpes[bestIdx];
    isWinnerSharpes.push(bestIsSharpe);
    oosWinnerSharpes.push(winnerOos);
    if (winnerOos < 0) oosLossCnt++;

    // Relative rank w_bar in (0, 1): rank / (M + 1)
    let strictlyBelow = 0;
    let ties = 0;
    for (let m = 0; m < M; m++) {
      if (oosSharpes[m] < winnerOos) strictlyBelow++;
      else if (oosSharpes[m] === winnerOos) ties++;
    }
    const rank1Based = strictlyBelow + 0.5 * (ties + 1);
    const wBar = Math.max(1 / (M + 1), Math.min(M / (M + 1), rank1Based / (M + 1)));
    const logit = Math.log(wBar / (1 - wBar));
    logits.push(logit);
    oosRankPcts.push(wBar * 100);
    if (logit < 0) underMedianCnt++;
  }

  const sortedLogits = logits.slice().sort((a, b) => a - b);
  const medLogit = sortedLogits[Math.floor(sortedLogits.length / 2)];
  const pbo = underMedianCnt / combos.length;

  // Build 7-bin histogram of logits for frontend chart
  const edges = [-Infinity, -2, -1, 0, 1, 2, Infinity];
  const labels = ['<-2', '-2..-1', '-1..0', '0..1', '1..2', '>2'];
  const logitBins = labels.map((binLabel, idx) => ({
    binLabel,
    count: logits.filter(l => l >= edges[idx] && l < edges[idx + 1]).length,
  }));

  return {
    status: 'COMPUTED',
    reason: `Exact CSCV-PBO over C(${evenBlocks},${half})=${combos.length} symmetric splits on ${M} strategies x ${usableT} common aligned days.`,
    numStrategies: M,
    commonDays: usableT,
    numBlocks: evenBlocks,
    numCombinations: combos.length,
    pbo: roundOrNull(pbo, 4),
    meanOosRankPct: roundOrNull(mean(oosRankPcts), 1),
    oosLossProb: roundOrNull(oosLossCnt / combos.length, 4),
    medianLogit: roundOrNull(medLogit, 3),
    isVsOosSharpeCorrelation: roundOrNull(computePearson(isWinnerSharpes, oosWinnerSharpes), 3),
    logitBins,
  };
}

/**
 * Align daily returns across strategies onto their exact common date intersection.
 */
function buildAlignedDailyMatrix(strategies: PortfolioBacktestResult[]): {
  dates: string[];
  matrix: number[][];
} {
  if (strategies.length === 0) return { dates: [], matrix: [] };
  const maps = strategies.map(s => new Map(s.dailyReturns.map(d => [d.date, d.ret])));
  let commonDates = Array.from(maps[0].keys());
  for (let i = 1; i < maps.length; i++) {
    const m = maps[i];
    commonDates = commonDates.filter(d => m.has(d));
  }
  commonDates.sort();
  const matrix = maps.map(m => commonDates.map(d => m.get(d)!));
  return { dates: commonDates, matrix };
}

/**
 * Run full M4-A Scientific Validation Suite on top of M3 Portfolio Suite.
 */
export function runM4aValidationSuite(options?: {
  m3Report?: M3PortfolioSuiteReport;
  persistArtifact?: boolean;
  artifactsDir?: string;
}): ValidationSuiteReport {
  const t0 = performance.now();
  const m3 = options?.m3Report ?? loadPersistedM3PortfolioSuite() ?? runM3PortfolioSuite();

  // Comparable baseline-cost 1D & 4H candidate pool (excluding 36/48bps cost stress & +1 delay stress from CSCV selection pool)
  const comparablePool = m3.results.filter(
    r =>
      r.config.costBpsRoundTrip === 24 &&
      r.config.executionDelayBars === 1 &&
      r.dailyReturns.length >= 360,
  );

  // Align daily return matrix across comparable pool (intersects 1D + 4H -> ~3.04y window)
  const { dates: commonDates, matrix: commonMatrix } = buildAlignedDailyMatrix(comparablePool);

  // Also align full 1D comparable pool (~4.9y window, no 2022-2023 truncation)
  const comparable1dPool = comparablePool.filter(r => r.config.interval === '1d');
  const { dates: common1dDates, matrix: common1dMatrix } = buildAlignedDailyMatrix(comparable1dPool);

  // Competitive subset excluding known-failing controls (ORIG8F, CRYPTO8F, REV_F01) and unhedged LONG_ONLY
  const isExcludedBaseline = (r: PortfolioBacktestResult) =>
    r.strategyId.includes('ORIG8F') ||
    r.strategyId.includes('CRYPTO8F') ||
    r.strategyId.includes('REV_F01') ||
    r.config.construction === 'LONG_ONLY';
  const excludedBaselineIds = comparablePool.filter(isExcludedBaseline).map(r => r.strategyId);
  const competitive3yPool = comparablePool.filter(r => !isExcludedBaseline(r));
  const competitive1dPool = comparable1dPool.filter(r => !isExcludedBaseline(r));
  const { matrix: competitive3yMatrix } = buildAlignedDailyMatrix(competitive3yPool);
  const { matrix: competitive1dMatrix } = buildAlignedDailyMatrix(competitive1dPool);

  // 1. Exact CSCV-PBO (primary + M4-R full 4.9y 1D & competitive-subset diagnostics)
  const cscvPbo = computeCscvPbo(commonMatrix, 10);
  const cscvPbo1d49y = computeCscvPbo(common1dMatrix, 10);
  const cscvPboCompetitive3y = computeCscvPbo(competitive3yMatrix, 10);
  const cscvPboCompetitive1d49y = computeCscvPbo(competitive1dMatrix, 10);

  // Effective independent strategy trials N_eff,strat from aligned correlation eigenvalues
  const eigStats = computeEffectiveStrategyTrials(commonMatrix);
  const m1rFactorHorizonPairsTotal = 15 * 4 * 2; // 15 factors x 4 horizons x 2 intervals (1D & 4H)
  const m2FusionModelsCount = 15;
  const rawMultiStageTotalTrials = m1rFactorHorizonPairsTotal + m2FusionModelsCount + Math.max(1, m3.totalTrialsRecorded);
  const strategyTrialAccounting: StrategyTrialAccounting = {
    m3RecordedTrials: Math.max(1, m3.totalTrialsRecorded),
    comparablePoolSize: comparablePool.length,
    effectiveIndependentStrategyTrials: eigStats.nEff,
    effectiveIndependentStrategyTrialsRounded: Math.max(1, Math.round(eigStats.nEff)),
    top3EigenvalueSharePct: eigStats.top3EigenvalueSharePct,
    m1rFactorHorizonPairsTotal,
    m2FusionModelsCount,
    rawMultiStageTotalTrials,
    separationNote: `N_eff,strat=${eigStats.nEff} (top-3 eigenvalues explain ${eigStats.top3EigenvalueSharePct}% of variance across ${comparablePool.length} strategies) is strictly separated from M1-R factor N_eff,factor; multi-stage raw upper bound N_multistage=${rawMultiStageTotalTrials} aggregates 120 factor-horizon pairs + 15 M2 models + ${m3.totalTrialsRecorded} M3 portfolio trials.`,
  };

  // 2. Purged & Embargoed Walk-Forward (expanding train >= 365d, purge = 7d, embargo = 7d, test = 180d)
  const purgeDays = 7;
  const embargoDays = 7;
  const gapDays = purgeDays + embargoDays;
  const minTrainDays = 365;
  const testLenDays = 180;

  // Primary fixed candidate for FIXED_PARAM_ROLLING_EVALUATION
  const fixedCandidateId =
    comparablePool.find(r => r.strategyId === 'CAND_CS_MF_RMGD_BN_7D_IV')?.strategyId ??
    m3.topCandidateIds[0] ??
    comparablePool[0]?.strategyId ??
    '';
  const fixedPoolIdx = comparablePool.findIndex(r => r.strategyId === fixedCandidateId);

  const fixedFolds: WalkForwardFold[] = [];
  const reestFolds: WalkForwardFold[] = [];
  const fixedCombinedOosRets: number[] = [];
  const reestCombinedOosRets: number[] = [];

  if (commonDates.length >= minTrainDays + gapDays + testLenDays && fixedPoolIdx >= 0) {
    let foldIdx = 1;
    for (
      let trainEndIdx = minTrainDays - 1;
      trainEndIdx + gapDays + 90 < commonDates.length;
      trainEndIdx += testLenDays
    ) {
      const testStartIdx = trainEndIdx + gapDays + 1;
      const testEndIdx = Math.min(commonDates.length - 1, testStartIdx + testLenDays - 1);
      if (testEndIdx - testStartIdx < 60) break;

      // (a) FIXED_PARAM_ROLLING_EVALUATION
      const fTrainRets = commonMatrix[fixedPoolIdx].slice(0, trainEndIdx + 1);
      const fTestRets = commonMatrix[fixedPoolIdx].slice(testStartIdx, testEndIdx + 1);
      fixedCombinedOosRets.push(...fTestRets);
      fixedFolds.push({
        foldIndex: foldIdx,
        trainStart: commonDates[0],
        trainEnd: commonDates[trainEndIdx],
        purgeEmbargoDays: gapDays,
        testStart: commonDates[testStartIdx],
        testEnd: commonDates[testEndIdx],
        selectedStrategyId: fixedCandidateId,
        trainSharpe: roundOrNull(computeDailySharpe(fTrainRets), 3),
        testSharpe: roundOrNull(computeDailySharpe(fTestRets), 3),
        testReturnPct: computeCompoundReturnPct(fTestRets),
        testMaxDrawdownPct: computeDrawdownFromRets(fTestRets),
      });

      // (b) IN_FOLD_REESTIMATED_WALK_FORWARD (strictly pick best strategy inside train fold [0..trainEndIdx])
      let bestM = 0;
      let bestTrainSh = -Infinity;
      for (let m = 0; m < comparablePool.length; m++) {
        const sh = computeDailySharpe(commonMatrix[m].slice(0, trainEndIdx + 1));
        if (sh !== null && sh > bestTrainSh) {
          bestTrainSh = sh;
          bestM = m;
        }
      }
      const rTestRets = commonMatrix[bestM].slice(testStartIdx, testEndIdx + 1);
      reestCombinedOosRets.push(...rTestRets);
      reestFolds.push({
        foldIndex: foldIdx,
        trainStart: commonDates[0],
        trainEnd: commonDates[trainEndIdx],
        purgeEmbargoDays: gapDays,
        testStart: commonDates[testStartIdx],
        testEnd: commonDates[testEndIdx],
        selectedStrategyId: comparablePool[bestM].strategyId,
        trainSharpe: roundOrNull(bestTrainSh, 3),
        testSharpe: roundOrNull(computeDailySharpe(rTestRets), 3),
        testReturnPct: computeCompoundReturnPct(rTestRets),
        testMaxDrawdownPct: computeDrawdownFromRets(rTestRets),
      });

      foldIdx++;
    }
  }

  const fixedTestSharpes = fixedFolds.map(f => f.testSharpe).filter((v): v is number => v !== null);
  const reestTrainSharpes = reestFolds.map(f => f.trainSharpe).filter((v): v is number => v !== null);
  const reestTestSharpes = reestFolds.map(f => f.testSharpe).filter((v): v is number => v !== null);
  const meanReestTrain = reestTrainSharpes.length > 0 ? mean(reestTrainSharpes) : null;
  const meanReestTest = reestTestSharpes.length > 0 ? mean(reestTestSharpes) : null;

  // M4-R Walk-Forward helper for full 4.9y 1D & market-neutral pool with explicit fold-transition switching costs
  const runWalkForwardBranch = (
    pool: PortfolioBacktestResult[],
    dates: string[],
    matrix: number[][],
    mode: 'FIXED_PARAM_ROLLING_EVALUATION' | 'IN_FOLD_REESTIMATED_WALK_FORWARD',
    label: string,
    fixedId?: string,
    switchingCostBps = 24,
  ): WalkForwardBranchSummary => {
    const folds: WalkForwardFold[] = [];
    const combinedRets: number[] = [];
    const postSwitchRets: number[] = [];
    let switchCount = 0;
    let prevSelectedId: string | null = null;
    const fixedIdx = fixedId ? pool.findIndex(r => r.strategyId === fixedId) : -1;

    if (dates.length >= minTrainDays + gapDays + testLenDays && (mode === 'IN_FOLD_REESTIMATED_WALK_FORWARD' || fixedIdx >= 0)) {
      let fIdx = 1;
      for (let trainEndIdx = minTrainDays - 1; trainEndIdx + gapDays + 90 < dates.length; trainEndIdx += testLenDays) {
        const testStartIdx = trainEndIdx + gapDays + 1;
        const testEndIdx = Math.min(dates.length - 1, testStartIdx + testLenDays - 1);
        if (testEndIdx - testStartIdx < 60) break;

        let chosenIdx = fixedIdx;
        let trainSh: number | null = null;
        if (mode === 'IN_FOLD_REESTIMATED_WALK_FORWARD') {
          let bestM = 0;
          let bestTrain = -Infinity;
          for (let m = 0; m < pool.length; m++) {
            const sh = computeDailySharpe(matrix[m].slice(0, trainEndIdx + 1));
            if (sh !== null && sh > bestTrain) {
              bestTrain = sh;
              bestM = m;
            }
          }
          chosenIdx = bestM;
          trainSh = Number.isFinite(bestTrain) ? bestTrain : null;
        } else {
          trainSh = computeDailySharpe(matrix[chosenIdx].slice(0, trainEndIdx + 1));
        }

        const chosenId = pool[chosenIdx].strategyId;
        const tRets = matrix[chosenIdx].slice(testStartIdx, testEndIdx + 1);
        const switched = prevSelectedId !== null && prevSelectedId !== chosenId;
        if (switched) switchCount++;
        prevSelectedId = chosenId;

        combinedRets.push(...tRets);
        const adjRets = tRets.slice();
        if (switched && adjRets.length > 0 && switchingCostBps > 0) {
          // Deduct one full round-trip switching turnover cost on fold boundary
          adjRets[0] -= switchingCostBps / 10_000;
        }
        postSwitchRets.push(...adjRets);

        folds.push({
          foldIndex: fIdx,
          trainStart: dates[0],
          trainEnd: dates[trainEndIdx],
          purgeEmbargoDays: gapDays,
          testStart: dates[testStartIdx],
          testEnd: dates[testEndIdx],
          selectedStrategyId: chosenId,
          trainSharpe: roundOrNull(trainSh, 3),
          testSharpe: roundOrNull(computeDailySharpe(tRets), 3),
          testReturnPct: computeCompoundReturnPct(tRets),
          testMaxDrawdownPct: computeDrawdownFromRets(tRets),
        });
        fIdx++;
      }
    }

    const trSh = folds.map(f => f.trainSharpe).filter((v): v is number => v !== null);
    const teSh = folds.map(f => f.testSharpe).filter((v): v is number => v !== null);
    return {
      protocol: mode,
      label,
      windowStart: dates[0] ?? null,
      windowEnd: dates[dates.length - 1] ?? null,
      commonDays: dates.length,
      candidatePoolSize: pool.length,
      folds,
      meanTrainSharpe: trSh.length > 0 ? roundOrNull(mean(trSh), 3) : null,
      meanTestSharpe: teSh.length > 0 ? roundOrNull(mean(teSh), 3) : null,
      positiveFoldShare:
        folds.length > 0 ? roundOrNull(folds.filter(f => (f.testSharpe ?? 0) > 0).length / folds.length, 3) : null,
      combinedOosReturnPct: computeCompoundReturnPct(combinedRets),
      combinedOosSharpe: roundOrNull(computeDailySharpe(combinedRets), 3),
      strategySwitchCount: switchCount,
      switchingCostBpsPerSwitch: switchingCostBps,
      switchingCostTotalPct: Number(((switchCount * switchingCostBps) / 100).toFixed(3)),
      postSwitchCombinedOosReturnPct: computeCompoundReturnPct(postSwitchRets),
      postSwitchCombinedOosSharpe: roundOrNull(computeDailySharpe(postSwitchRets), 3),
    };
  };

  const marketNeutral1dPool = comparable1dPool.filter(r => r.config.construction !== 'LONG_ONLY');
  const { dates: mn1dDates, matrix: mn1dMatrix } = buildAlignedDailyMatrix(marketNeutral1dPool);

  const full49y1dFixedParam = runWalkForwardBranch(
    comparable1dPool,
    common1dDates,
    common1dMatrix,
    'FIXED_PARAM_ROLLING_EVALUATION',
    `Full 4.9y 1D Fixed-Param (${fixedCandidateId})`,
    fixedCandidateId,
    0,
  );
  const full49y1dInFold = runWalkForwardBranch(
    comparable1dPool,
    common1dDates,
    common1dMatrix,
    'IN_FOLD_REESTIMATED_WALK_FORWARD',
    'Full 4.9y 1D In-Fold Selection (All 25 1D Strategies)',
    undefined,
    24,
  );
  const marketNeutralPool49y1dInFold = runWalkForwardBranch(
    marketNeutral1dPool,
    mn1dDates,
    mn1dMatrix,
    'IN_FOLD_REESTIMATED_WALK_FORWARD',
    'Full 4.9y 1D Market-Neutral Pool In-Fold Selection (Ex-LONG_ONLY)',
    undefined,
    24,
  );

  const fold1Selected = reestFolds[0]?.selectedStrategyId ?? 'N/A';
  const fold1MaxDd = reestFolds[0]?.testMaxDrawdownPct ?? 0;
  const fixedCombSh = roundOrNull(computeDailySharpe(fixedCombinedOosRets), 3);
  const reestCombSh = roundOrNull(computeDailySharpe(reestCombinedOosRets), 3);
  const discrepancyDiagnosis =
    `3.04y Walk-Forward discrepancy (Fixed combined OOS Sharpe=${fixedCombSh} vs In-Fold mean fold Sharpe=${roundOrNull(meanReestTest, 3)} vs In-Fold combined OOS Sharpe=${reestCombSh}) arises from two structural effects: ` +
    `(1) intersecting 4H with 1D truncated 2022-01..2023-11 (~670 days), leaving only ${commonDates.length} common days; ` +
    `(2) in Fold 1 Train (2023-11..2024-11 bull run), In-Fold selection chose ${fold1Selected} (high-vol directional exposure), which suffered ${fold1MaxDd}% drawdown in Fold 1 Test and dominated concatenated variance. ` +
    `Over the full ~4.9y 1D window (${common1dDates.length}d, ${full49y1dFixedParam.folds.length} folds), Fixed-Param combined OOS Sharpe=${full49y1dFixedParam.combinedOosSharpe}, while Market-Neutral Pool In-Fold post-switch OOS Sharpe=${marketNeutralPool49y1dInFold.postSwitchCombinedOosSharpe} (${marketNeutralPool49y1dInFold.strategySwitchCount} switches, -${marketNeutralPool49y1dInFold.switchingCostTotalPct}% switching cost).`;

  // 3. Deflated Sharpe Ratio (DSR) at N_eff,strat, REAL recorded trials (30), conservative (60), and multi-stage upper bound (165)
  const recordedTrials = Math.max(1, m3.totalTrialsRecorded);
  const conservativeTrials = recordedTrials * 2;
  const nEffStratTrials = strategyTrialAccounting.effectiveIndependentStrategyTrialsRounded;
  const dsrCandidates = [
    ...m3.topCandidateIds,
    'CAND_CS_CROWD_E02_LS_7D',
    'CAND_CS_CROWD_E02_LS_14D',
    'CAND_CS_MF_RMGD_LS_7D_IV',
    'CAND_CS_MFMT_ORIG8F_LS_7D',
  ];
  const uniqueDsrIds = Array.from(new Set(dsrCandidates));

  const dsrTable: DsrEntry[] = uniqueDsrIds
    .map(id => m3.results.find(r => r.strategyId === id))
    .filter((r): r is PortfolioBacktestResult => Boolean(r))
    .map(r => {
      const rets = r.dailyReturns.map(d => d.ret);
      const obs = rets.length;
      const dsrRecObj = obs >= 30 ? computeDeflatedSharpeRatio(rets, 365, recordedTrials) : null;
      const dsrConsObj = obs >= 30 ? computeDeflatedSharpeRatio(rets, 365, conservativeTrials) : null;
      const dsrNEffObj = obs >= 30 ? computeDeflatedSharpeRatio(rets, 365, nEffStratTrials) : null;
      const dsrMultiObj = obs >= 30 ? computeDeflatedSharpeRatio(rets, 365, rawMultiStageTotalTrials) : null;
      const dsrRec = dsrRecObj ? dsrRecObj.dsrProbability : null;
      const dsrCons = dsrConsObj ? dsrConsObj.dsrProbability : null;
      const dsrNEff = dsrNEffObj ? dsrNEffObj.dsrProbability : null;
      const dsrMulti = dsrMultiObj ? dsrMultiObj.dsrProbability : null;
      return {
        strategyId: r.strategyId,
        label: r.label,
        observedSharpe: r.annualizedSharpe,
        dsrAtRecordedTrials: roundOrNull(dsrRec, 4),
        dsrAtConservativeTrials: roundOrNull(dsrCons, 4),
        dsrAtNEffStrat: roundOrNull(dsrNEff, 4),
        dsrAtMultiStageTrials: roundOrNull(dsrMulti, 4),
        recordedTrialsCount: recordedTrials,
        conservativeTrialsCount: conservativeTrials,
        nEffStratCount: nEffStratTrials,
        multiStageTrialsCount: rawMultiStageTotalTrials,
        skewness: dsrRecObj ? roundOrNull(dsrRecObj.skewness, 4) : null,
        kurtosis: dsrRecObj ? roundOrNull(dsrRecObj.excessKurtosis + 3, 4) : null,
        observations: obs,
        passesDsr95: (dsrRec ?? 0) >= 0.95,
        passesDsr95AtNEffStrat: (dsrNEff ?? 0) >= 0.95,
        passesDsr95AtMultiStage: (dsrMulti ?? 0) >= 0.95,
      };
    });

  // 4. Parameter Stability & Stress Summary
  const findRes = (id: string) => m3.results.find(r => r.strategyId === id);
  const cadenceIds = [
    'CAND_CS_MF_RMGD_LS_3D_IV',
    'CAND_CS_MF_RMGD_LS_7D_IV',
    'CAND_CS_MF_RMGD_LS_14D_IV',
    'CAND_CS_MF_RMGD_LS_21D_IV',
    'CAND_CS_MF_RMGD_4H_LS_3D_IV',
    'CAND_CS_MF_RMGD_4H_LS_7D_IV',
  ];
  const costIds = [
    'CAND_CS_MF_RMGD_LS_7D_IV',
    'CAND_CS_MF_RMGD_LS_7D_COST36',
    'CAND_CS_MF_RMGD_LS_7D_COST48',
  ];
  const delayIds = ['CAND_CS_MF_RMGD_LS_7D_IV', 'CAND_CS_MF_RMGD_LS_7D_DELAY2'];
  const constrIds = [
    'CAND_CS_MF_RMGD_LO_7D_IV',
    'CAND_CS_MF_RMGD_LS_7D_EW',
    'CAND_CS_MF_RMGD_LS_7D_IV',
    'CAND_CS_MF_RMGD_LS_7D_RB',
    'CAND_CS_MF_RMGD_BN_7D_IV',
    'CAND_CS_MF_RMGD_VT_7D_IV',
  ];

  // 5. Strategy-to-Strategy + BTC/ETH Correlation Matrix
  const corrSeriesSpecs: Array<{ id: string; label: string; daily: Array<{ date: string; ret: number }> }> = [];
  for (const id of [
    'CAND_CS_MF_RMGD_4H_LS_7D_IV',
    'CAND_CS_MF_RMGD_BN_7D_IV',
    'CAND_CS_MF_RMGD_LS_7D_IV',
    'CAND_CS_CROWD_E02_LS_14D',
    'CAND_CS_MF_ICIR_LS_7D_IV',
    'CAND_CS_MF_LOWDIN_LS_7D_IV',
    'CAND_CS_MFMT_ORIG8F_LS_7D',
  ]) {
    const r = findRes(id);
    if (r) corrSeriesSpecs.push({ id: r.strategyId, label: r.label, daily: r.dailyReturns });
  }
  corrSeriesSpecs.push({ id: 'BENCH_BTCUSDT', label: 'BTCUSDT Buy & Hold', daily: m3.benchmarks.btc.dailyReturns });
  corrSeriesSpecs.push({ id: 'BENCH_ETHUSDT', label: 'ETHUSDT Buy & Hold', daily: m3.benchmarks.eth.dailyReturns });

  const cMaps = corrSeriesSpecs.map(s => new Map(s.daily.map(d => [d.date, d.ret])));
  const corrMat: Array<Array<number | null>> = corrSeriesSpecs.map((_, i) =>
    corrSeriesSpecs.map((__, j) => {
      if (i === j) return 1.0;
      const xs: number[] = [];
      const ys: number[] = [];
      for (const [d, v] of cMaps[i].entries()) {
        const w = cMaps[j].get(d);
        if (w !== undefined) {
          xs.push(v);
          ys.push(w);
        }
      }
      return xs.length >= 60 ? roundOrNull(computePearson(xs, ys), 3) : null;
    }),
  );

  // 6. Statistical Power Analysis for Prospective Holdout (`>= 2026-12-01`)
  const alphaOneSided = 0.05;
  const targetPower = 0.8;
  const zAlpha = normalQuantile(1 - alphaOneSided); // 1.6449
  const zBeta = normalQuantile(targetPower); // 0.8416
  const requiredYearsByTrueSharpe = [0.6, 0.8, 1.0, 1.2, 1.5].map(sr => {
    const reqYears = ((zAlpha + zBeta) / sr) ** 2;
    // Approximate 1-year power: Phi(sr * sqrt(1) - zAlpha)
    const zPow1y = sr - zAlpha;
    // Use fast error function approximation via standard normal CDF
    const t = 1 / (1 + 0.2316419 * Math.abs(zPow1y));
    const poly =
      t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
    const pdf = Math.exp(-0.5 * zPow1y * zPow1y) / Math.sqrt(2 * Math.PI);
    const cdf1y = zPow1y >= 0 ? 1 - pdf * poly : pdf * poly;
    return {
      assumedTrueSharpe: sr,
      requiredYears: Number(reqYears.toFixed(2)),
      requiredWeeklyRebalances: Math.ceil(reqYears * 52),
      powerIn12MonthsPct: Number((cdf1y * 100).toFixed(1)),
    };
  });

  // 7. Honest overall M4-A verdict
  const maxDate = commonDates.length > 0 ? commonDates[commonDates.length - 1] : null;
  const holdoutClean = !maxDate || maxDate < '2026-12-01';
  const pboOk = cscvPbo.status === 'COMPUTED' && (cscvPbo.pbo ?? 1) <= 0.35;
  const wfFixedOk = fixedFolds.length >= 3 && (computeDailySharpe(fixedCombinedOosRets) ?? -99) >= 0.6;
  const wfReestOk = reestFolds.length >= 3 && (computeDailySharpe(reestCombinedOosRets) ?? -99) >= 0.5;
  const anyDsrPass = dsrTable.some(d => d.passesDsr95);

  const verdictSummary: string[] = [];
  if (pboOk) verdictSummary.push(`CSCV-PBO = ${cscvPbo.pbo} <= 0.35 (low combinatorial overfitting risk across ${cscvPbo.numCombinations} splits).`);
  else verdictSummary.push(`CSCV-PBO = ${cscvPbo.pbo ?? '--'} (elevated overfitting risk or insufficient data).`);

  if (wfFixedOk) {
    verdictSummary.push(
      `Fixed-Param Purged Walk-Forward (${fixedCandidateId}): combined OOS Sharpe = ${roundOrNull(computeDailySharpe(fixedCombinedOosRets), 3)}, positive folds = ${fixedFolds.filter(f => (f.testSharpe ?? 0) > 0).length}/${fixedFolds.length}.`,
    );
  } else {
    verdictSummary.push(`Fixed-Param Walk-Forward OOS Sharpe below 0.60 threshold.`);
  }

  if (wfReestOk) {
    verdictSummary.push(
      `In-Fold Re-Estimated Walk-Forward: combined OOS Sharpe = ${roundOrNull(computeDailySharpe(reestCombinedOosRets), 3)} across ${reestFolds.length} purged folds.`,
    );
  } else {
    verdictSummary.push(
      `In-Fold Re-Estimated Walk-Forward combined OOS Sharpe = ${roundOrNull(computeDailySharpe(reestCombinedOosRets), 3)} (below 0.50 strict threshold).`,
    );
  }

  if (anyDsrPass) {
    verdictSummary.push(
      `DSR >= 0.95 achieved at real recorded trial count (N=${recordedTrials}) by ${dsrTable.filter(d => d.passesDsr95).map(d => d.strategyId).join(', ')}.`,
    );
  } else {
    verdictSummary.push(`No strategy reached DSR >= 0.95 at N=${recordedTrials} trials.`);
  }

  verdictSummary.push(
    `Conditions preventing formal certification: (1) STANDALONE_NODE_EXPLORATORY runtime (Python authoritative kernel detached); (2) PARTIAL_PIT curated 96-contract universe; (3) S1/S2/S4 host returns absent (DEFERRED_HOST_DATA_ABSENT); (4) Prospective Holdout >= 2026-12-01 locked untouched.`,
  );

  const overallM4aVerdict: ValidationSuiteReport['overallM4aVerdict'] =
    !holdoutClean
      ? 'EXPLORATORY_FAIL'
      : pboOk && wfFixedOk
        ? 'PASS_WITH_CONDITIONS_EXPLORATORY'
        : 'EXPLORATORY_FAIL';

  const report: ValidationSuiteReport = {
    schemaVersion: 'sigforge.m4a_validation_report.v1',
    engineVersion: VALIDATION_SUITE_VERSION,
    generatedAtUtc: new Date().toISOString(),
    elapsedMs: Number((performance.now() - t0).toFixed(1)),
    runtimeMode: 'STANDALONE_NODE_EXPLORATORY',
    authoritativeKernelAttached: false,
    productionAuthority: 'FORBIDDEN_OFFLINE_RESEARCH_ONLY',
    archiveRootSha256: m3.archiveRootSha256,
    pitStatus: m3.pitStatus,
    holdoutIntegrity: {
      prospectiveHoldoutLockUtc: m3.prospectiveHoldoutLockUtc,
      holdoutTouched: false,
      maxObservedDataDate: maxDate,
      preregistrationDraftPath: 'config/research/cs_mf_crypto_preregistration_draft.v1.json',
      preregistrationDraftPresent: fs.existsSync(PREREGISTRATION_DRAFT_PATH),
      confirmatoryRegistryModified: false,
    },
    walkForward: {
      purgeDays,
      embargoDays,
      fixedParamRollingEvaluation: {
        protocol: 'FIXED_PARAM_ROLLING_EVALUATION',
        strategyId: fixedCandidateId,
        folds: fixedFolds,
        meanTestSharpe: fixedTestSharpes.length > 0 ? roundOrNull(mean(fixedTestSharpes), 3) : null,
        positiveFoldShare:
          fixedFolds.length > 0
            ? roundOrNull(fixedFolds.filter(f => (f.testSharpe ?? 0) > 0).length / fixedFolds.length, 3)
            : null,
        combinedOosReturnPct: computeCompoundReturnPct(fixedCombinedOosRets),
        combinedOosSharpe: roundOrNull(computeDailySharpe(fixedCombinedOosRets), 3),
      },
      inFoldReestimatedWalkForward: {
        protocol: 'IN_FOLD_REESTIMATED_WALK_FORWARD',
        candidatePoolSize: comparablePool.length,
        folds: reestFolds,
        meanTrainSharpe: roundOrNull(meanReestTrain, 3),
        meanTestSharpe: roundOrNull(meanReestTest, 3),
        isToOosRetentionRatio:
          meanReestTrain !== null && meanReestTest !== null && Math.abs(meanReestTrain) > 0.05
            ? roundOrNull(meanReestTest / meanReestTrain, 3)
            : null,
        positiveFoldShare:
          reestFolds.length > 0
            ? roundOrNull(reestFolds.filter(f => (f.testSharpe ?? 0) > 0).length / reestFolds.length, 3)
            : null,
        combinedOosReturnPct: computeCompoundReturnPct(reestCombinedOosRets),
        combinedOosSharpe: roundOrNull(computeDailySharpe(reestCombinedOosRets), 3),
      },
    },
    cscvPbo,
    cscvPboDiagnostics: {
      full1d49y: cscvPbo1d49y,
      competitiveSubset3y: cscvPboCompetitive3y,
      competitiveSubset1d49y: cscvPboCompetitive1d49y,
      excludedBaselineIds,
      truncationAuditNote:
        `Primary 3.04y CSCV-PBO (${cscvPbo.pbo}) intersects 1D+4H (${cscvPbo.commonDays}d); ` +
        `Full 4.9y 1D CSCV-PBO (${cscvPbo1d49y.pbo}, ${cscvPbo1d49y.commonDays}d) restores 2022-2023 bear/chop; ` +
        `Competitive-subset CSCV-PBO excludes ${excludedBaselineIds.length} failing/unhedged baselines (${cscvPboCompetitive3y.pbo} on 3y; ${cscvPboCompetitive1d49y.pbo} on 4.9y 1D) so weak controls cannot artificially flatter winner OOS rank.`,
    },
    walkForwardDiagnostics: {
      discrepancyDiagnosis,
      full49y1dFixedParam,
      full49y1dInFold,
      marketNeutralPool49y1dInFold,
    },
    strategyTrialAccounting,
    dsrTable,
    stabilityAndStress: {
      cadenceSensitivity: cadenceIds
        .map(findRes)
        .filter((r): r is PortfolioBacktestResult => Boolean(r))
        .map(r => ({
          strategyId: r.strategyId,
          interval: r.config.interval,
          rebalanceDays: r.config.rebalanceDays,
          cagrPct: r.cagrPct,
          sharpe: r.annualizedSharpe,
          maxDrawdownPct: r.maxDrawdownPct,
        })),
      costStress: costIds
        .map(findRes)
        .filter((r): r is PortfolioBacktestResult => Boolean(r))
        .map(r => ({
          strategyId: r.strategyId,
          costBpsRoundTrip: r.config.costBpsRoundTrip,
          cagrPct: r.cagrPct,
          sharpe: r.annualizedSharpe,
          internalOosSharpe: r.internalOosSplit.annualizedSharpe,
          maxDrawdownPct: r.maxDrawdownPct,
        })),
      executionDelayStress: delayIds
        .map(findRes)
        .filter((r): r is PortfolioBacktestResult => Boolean(r))
        .map(r => ({
          strategyId: r.strategyId,
          executionDelayBars: r.config.executionDelayBars,
          cagrPct: r.cagrPct,
          sharpe: r.annualizedSharpe,
          internalOosSharpe: r.internalOosSplit.annualizedSharpe,
        })),
      constructionComparison: constrIds
        .map(findRes)
        .filter((r): r is PortfolioBacktestResult => Boolean(r))
        .map(r => ({
          strategyId: r.strategyId,
          construction: r.config.construction,
          weighting: r.config.weighting,
          cagrPct: r.cagrPct,
          sharpe: r.annualizedSharpe,
          maxDrawdownPct: r.maxDrawdownPct,
          avgBtcBeta: r.avgRealizedBtcBeta,
          betaInfeasibleBars: r.betaNeutralInfeasibleBars,
        })),
    },
    correlationMatrix: {
      ids: corrSeriesSpecs.map(s => s.id),
      labels: corrSeriesSpecs.map(s => s.label),
      matrix: corrMat,
    },
    incrementalityVsExistingStrategies: {
      status: 'DEFERRED_HOST_DATA_ABSENT',
      reason:
        'Authoritative historical return series for S1-COUNCIL-LOWVOL-1W, S2-TSMOM-VT-1W, and S4-NEWPERP-FADE live in the host SigForge Git repository and are absent in this standalone container. Zero values were fabricated; adapter contract is ready for host-side execution.',
      expectedHostStrategies: [
        {
          strategyCode: 'S1-COUNCIL-LOWVOL-1W',
          status: 'HOST_DATA_ABSENT',
          correlationWithTopCandidate: null,
          incrementalSharpeDelta: null,
          expectedArtifactContract: 'data_runs/strategies/s1_council_lowvol_1w/daily_returns.json',
        },
        {
          strategyCode: 'S2-TSMOM-VT-1W',
          status: 'HOST_DATA_ABSENT',
          correlationWithTopCandidate: null,
          incrementalSharpeDelta: null,
          expectedArtifactContract: 'data_runs/strategies/s2_tsmom_vt_1w/daily_returns.json',
        },
        {
          strategyCode: 'S4-NEWPERP-FADE',
          status: 'HOST_DATA_ABSENT',
          correlationWithTopCandidate: null,
          incrementalSharpeDelta: null,
          expectedArtifactContract: 'data_runs/strategies/s4_newperp_fade/daily_returns.json',
        },
      ],
    },
    powerAnalysis: {
      alphaOneSided,
      targetPower,
      requiredYearsByTrueSharpe,
      interpretationNote:
        'A 6-12 month prospective Holdout window has limited standalone power (~28-44% at SR=1.0-1.5) to statistically prove alpha from zero, so M4-B prospective Holdout must be evaluated as a pre-registered non-degradation, live-funding reconciliation, and drawdown-bound gate alongside full-PIT host Python verification.',
    },
    overallM4aVerdict,
    verdictSummary,
  };

  if (options?.persistArtifact !== false) {
    const outDir = path.resolve(options?.artifactsDir ?? DEFAULT_RESEARCH_ARTIFACTS_DIR);
    fs.mkdirSync(outDir, { recursive: true });
    const outPath = path.join(outDir, 'm4a_validation.latest.json');
    const tmp = `${outPath}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(report, null, 2), 'utf-8');
    fs.renameSync(tmp, outPath);
  }

  void crypto;
  return report;
}

export function loadPersistedM4aValidation(
  artifactsDir = DEFAULT_RESEARCH_ARTIFACTS_DIR,
): ValidationSuiteReport | null {
  const safeBase = path.resolve(artifactsDir);
  const filePath = path.resolve(safeBase, 'm4a_validation.latest.json');
  if (!filePath.startsWith(safeBase + path.sep) || !fs.existsSync(filePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf-8')) as ValidationSuiteReport;
  } catch {
    return null;
  }
}
